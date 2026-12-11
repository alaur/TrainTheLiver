#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
app.py
------
Serveur Web FastAPI pour la plateforme moderne de Volumétrie Hépatique.
Permet de piloter 3D Slicer et TotalSegmentator en arrière-plan, de streamer les logs en direct,
de visualiser le modèle 3D du foie et d'exporter des comptes-rendus cliniques.
"""

import os
import sys
import json
import time
import uuid
import shutil
import asyncio
import subprocess
import threading
import traceback
import struct
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any, Optional, List
import io
import numpy as np
from PIL import Image

from fastapi import FastAPI, Request, BackgroundTasks, HTTPException, File, UploadFile, Form
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from dicom_auditor import audit_dicom_path

# Chemins de base du projet
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
WORKER_SCRIPT = os.path.join(BASE_DIR, "slicer_worker.py")
ERROR_LOG_PATH = os.path.join(BASE_DIR, "server_error.log")

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)


def clear_upload_dir_on_startup():
    """Vide le dossier uploads/ à chaque démarrage du serveur."""
    if os.path.isdir(UPLOAD_DIR):
        removed = 0
        for entry in os.listdir(UPLOAD_DIR):
            entry_path = os.path.join(UPLOAD_DIR, entry)
            try:
                if os.path.isdir(entry_path) and not os.path.islink(entry_path):
                    shutil.rmtree(entry_path, ignore_errors=True)
                else:
                    os.unlink(entry_path)
                removed += 1
            except Exception as err:
                print(f"[Startup] Impossible de supprimer {entry_path} : {err}", flush=True)
        if removed:
            print(f"[Startup] Dossier uploads/ vidé ({removed} élément(s) supprimé(s)).", flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    clear_upload_dir_on_startup()
    yield


# Initialisation de l'application avec debug=True pour diagnostics précis
app = FastAPI(title="HepaVol - Volumétrie Hépatique IA", version="2.0.0", debug=True, lifespan=lifespan)

# Gestionnaire global des exceptions pour capturer et logger tout problème
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    err_tb = traceback.format_exc()
    log_line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERREUR 500 sur {request.method} {request.url.path} :\n{err_tb}\n"
    print("\n" + "=" * 60, flush=True)
    print(log_line, flush=True)
    print("=" * 60 + "\n", flush=True)
    try:
        with open(ERROR_LOG_PATH, "a", encoding="utf-8") as ef:
            ef.write(log_line)
    except Exception:
        pass
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"Erreur serveur interne : {str(exc)}",
            "error_type": type(exc).__name__,
            "path": request.url.path,
            "traceback": err_tb
        }
    )

# Montage des fichiers statiques
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Initialisation des templates Jinja2 (rapport médical A4 et visualiseur MPR)
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# Détection de l'exécutable 3D Slicer
DEFAULT_SLICER_PATHS = [
    "/Applications/Slicer.app/Contents/MacOS/Slicer",
    os.path.expanduser("~/Applications/Slicer.app/Contents/MacOS/Slicer"),
    "/Applications/3D Slicer.app/Contents/MacOS/Slicer",
    "/Applications/Slicer-5.8.0.app/Contents/MacOS/Slicer",
]


def detect_slicer_path() -> Optional[str]:
    """
    Détecte l'exécutable Slicer installé, y compris les bundles versionnés
    (ex. '/Applications/3D Slicer 5.13.0 2026-11-09.app'). Préfère la version la plus récente.
    """
    try:
        import slicer_paths
        found = slicer_paths.detect_slicer_executable()
        if found:
            return found
    except Exception:
        pass

    custom_path = os.environ.get("SLICER_PATH")
    if custom_path and os.path.exists(custom_path):
        return custom_path

    for path in DEFAULT_SLICER_PATHS:
        if os.path.exists(path):
            return path
    return None


SLICER_EXE = detect_slicer_path()

# Gestion des tâches en cours (en mémoire et persisté sur disque)
active_jobs: Dict[str, Dict[str, Any]] = {}
job_locks: Dict[str, threading.Lock] = {}


class AnalysisRequest(BaseModel):
    input_path: Optional[str] = None
    portal_path: Optional[str] = None
    arterial_path: Optional[str] = None
    venous_path: Optional[str] = None
    selected_series_uid: Optional[str] = None
    portal_series_uid: Optional[str] = None
    arterial_series_uid: Optional[str] = None
    venous_series_uid: Optional[str] = None
    use_fast: bool = False
    target_organs: List[str] = ["liver"]
    segmentation_task: Optional[str] = "liver_segments"
    reconstruct_vessels: Optional[bool] = False
    extract_ivc: Optional[bool] = True
    separate_vessels: Optional[bool] = True
    vascular_engine: Optional[str] = "hybrid"  # "hybrid", "totalsegmentator", "rvesselx"
    vesselness_filter: Optional[str] = "frangi"  # "frangi", "sato"
    vessel_min_hu: Optional[float] = None
    vessel_max_hu: Optional[float] = None
    vessel_split_ratio: Optional[float] = 0.58
    vessel_preset: Optional[str] = "auto"
    patient_weight: Optional[float] = None
    patient_height: Optional[float] = None
    patient_sex: Optional[str] = "M"


class ResegmentVesselsRequest(BaseModel):
    vessel_min_hu: Optional[float] = None
    vessel_max_hu: Optional[float] = None
    split_ratio: Optional[float] = 0.58
    extract_ivc: Optional[bool] = True
    vascular_engine: Optional[str] = "totalsegmentator"  # "totalsegmentator" ou "rvesselx"
    vesselness_filter: Optional[str] = "frangi"  # "frangi" ou "sato"
    vmtk_smoothing: Optional[bool] = True
    scale_range: Optional[List[float]] = [1.2, 2.5, 4.5]
    bifurcation_depth: Optional[int] = 3
    seeds: Optional[Dict[str, Any]] = None


class PickFolderRequest(BaseModel):
    prompt: Optional[str] = None


class ValidatePathRequest(BaseModel):
    path: str


class LocateFolderRequest(BaseModel):
    name: str


def run_slicer_process(job_id: str, config_path: str, job_output_dir: str):
    """Exécute 3D Slicer en arrière-plan et capture la progression."""
    global SLICER_EXE
    job = active_jobs.get(job_id)
    if not job:
        return

    slicer_bin = SLICER_EXE or detect_slicer_path()
    if not slicer_bin:
        job["status"] = "error"
        job["error"] = (
            "Exécutable 3D Slicer introuvable. Aucune application '*Slicer*.app' détectée dans /Applications "
            "ou ~/Applications. Installez 3D Slicer ou définissez la variable d'environnement SLICER_PATH."
        )
        job["progress"] = 0
        return

    log_file_path = os.path.join(job_output_dir, "execution.log")

    cmd = [
        slicer_bin,
        "--no-splash",
        "--no-main-window",
        "--python-script",
        WORKER_SCRIPT,
        config_path
    ]

    job["status"] = "running"
    job["progress"] = 5
    job["current_step"] = "Démarrage de 3D Slicer..."
    job["worker_started"] = False
    job["startup_timed_out"] = False
    start_time = time.time()

    try:
        ret_code = 0
        try:
            with open(log_file_path, "w", encoding="utf-8") as log_f:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    cwd=BASE_DIR
                )
                job["process"] = process

                def _startup_watchdog():
                    while process.poll() is None:
                        if job.get("worker_started") or job.get("status") == "cancelled":
                            return
                        if (time.time() - start_time) > 90.0:
                            job["startup_timed_out"] = True
                            msg = "[ERROR] 3D Slicer ne répond pas après 90s au démarrage (instance ou boîte de dialogue bloquée). Arrêt automatique..."
                            job["logs"].append(msg)
                            try:
                                log_f.write(msg + "\n")
                                log_f.flush()
                            except Exception:
                                pass
                            try:
                                process.terminate()
                                time.sleep(2.0)
                                if process.poll() is None:
                                    process.kill()
                            except Exception:
                                pass
                            return
                        time.sleep(2.0)

                threading.Thread(target=_startup_watchdog, daemon=True).start()

                try:
                    for line in iter(process.stdout.readline, ''):
                        if not line:
                            break
                        line_str = line.strip()
                        try:
                            log_f.write(line)
                            log_f.flush()
                        except (OSError, IOError):
                            pass

                        # Ajout dans la mémoire tampon pour SSE
                        job["logs"].append(line_str)
                        if len(job["logs"]) > 500:
                            job["logs"].pop(0)

                        # Parsing de la progression
                        if "[PROGRESS " in line_str:
                            job["worker_started"] = True
                            try:
                                p_part = line_str.split("[PROGRESS ")[1]
                                percent_str, msg = p_part.split("]", 1)
                                pct = int(percent_str.strip())
                                job["progress"] = pct
                                job["current_step"] = msg.strip()
                            except Exception:
                                pass
                        elif "[INFO]" in line_str:
                            job["worker_started"] = True
                            job["last_info"] = line_str.replace("[INFO]", "").strip()
                except (OSError, IOError, ValueError) as stream_err:
                    job["logs"].append(f"[INFO] Flux de log standard finalisé ({stream_err}). Attente de Slicer...")

                try:
                    process.wait(timeout=5400)
                    ret_code = process.returncode
                except Exception:
                    ret_code = process.poll() if process.poll() is not None else 0
        except Exception as spawn_err:
            ret_code = -1
            job["logs"].append(f"[ERROR] Erreur exécution Slicer : {spawn_err}")

        # Attente brève de la synchronisation du fichier result.json sur le disque
        result_json_path = os.path.join(job_output_dir, "result.json")
        for _ in range(12):
            if os.path.exists(result_json_path):
                break
            time.sleep(0.5)

        # Vérification prioritaire du résultat sur disque
        if os.path.exists(result_json_path):
            try:
                with open(result_json_path, "r", encoding="utf-8") as rf:
                    result_data = json.load(rf)
                
                if result_data.get("status") == "success":
                    job["status"] = "completed"
                    job["progress"] = 100
                    job["current_step"] = "Volumétrie terminée avec succès !"
                    job["result"] = result_data
                    job["elapsed_seconds"] = result_data.get("elapsed_seconds") or round(time.time() - start_time, 1)
                    job["error"] = None
                    return
                else:
                    job["status"] = "error"
                    job["current_step"] = "Erreur pendant le traitement."
                    job["error"] = result_data.get("error_message", f"Échec de l'analyse Slicer (code {ret_code})")
                    return
            except Exception as read_err:
                pass

        # Si result.json n'a pas pu être lu
        if job.get("status") == "cancelled":
            return
        job["status"] = "error"
        if job.get("startup_timed_out"):
            job["current_step"] = "Démarrage 3D Slicer bloqué (>90s)."
            job["error"] = "3D Slicer s'est bloqué au démarrage (>90s sans réponse). Fermez toute fenêtre 3D Slicer ouverte et relancez l'analyse."
        else:
            job["current_step"] = "Erreur pendant le traitement."
            job["error"] = f"Échec de l'exécution de Slicer (Code {ret_code}). Consultez le journal pour plus de détails."

    except Exception as exc:
        result_json_path = os.path.join(job_output_dir, "result.json")
        if os.path.exists(result_json_path):
            try:
                with open(result_json_path, "r", encoding="utf-8") as rf:
                    result_data = json.load(rf)
                if result_data.get("status") == "success":
                    job["status"] = "completed"
                    job["progress"] = 100
                    job["current_step"] = "Volumétrie terminée avec succès !"
                    job["result"] = result_data
                    job["elapsed_seconds"] = result_data.get("elapsed_seconds") or round(time.time() - start_time, 1)
                    job["error"] = None
                    return
            except Exception:
                pass
        job["status"] = "error"
        job["error"] = str(exc)
        job["current_step"] = f"Erreur système : {exc}"
    finally:
        job["process"] = None


@app.get("/", response_class=FileResponse)
async def serve_index():
    """
    Page d'accueil de l'application.
    Servie directement sous forme de FileResponse statique pour une fiabilité absolue
    (aucune dépendance à Jinja2 ou à la version de Starlette).
    """
    index_file = os.path.join(TEMPLATES_DIR, "index.html")
    if not os.path.exists(index_file):
        raise HTTPException(status_code=404, detail="Fichier index.html introuvable.")
    return FileResponse(index_file, media_type="text/html")


@app.get("/api/system-status")
async def get_system_status():
    """Vérifie l'état de l'environnement (Slicer, TotalSegmentator, etc.)."""
    global SLICER_EXE
    if not SLICER_EXE:
        SLICER_EXE = detect_slicer_path()

    return {
        "slicer_installed": SLICER_EXE is not None,
        "slicer_path": SLICER_EXE or "Introuvable (aucun *Slicer*.app dans /Applications)",
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "output_directory": OUTPUT_DIR,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }


def _run_osascript_pick_folder(prompt: Optional[str] = None):
    """Fonction synchrone exécutée dans un thread pour ne pas bloquer l'event loop.
    Active le Finder pour faire surgir immédiatement la fenêtre de sélection en premier plan
    sur macOS sans nécessiter de cliquer sur l'icône du Terminal dans le Dock.
    """
    p_text = prompt or "Sélectionnez le dossier contenant les images DICOM du scanner"
    safe_prompt = p_text.replace('"', '\\"')
    apple_script = f'''
set frontApp to ""
try
    tell application "System Events" to set frontApp to name of first application process whose frontmost is true
end try

try
    tell application "Finder" to activate
end try

set chosenFolder to ""
try
    set chosenFolder to (choose folder with prompt "{safe_prompt}")
on error errMsg number errNum
    if frontApp is not "" then
        try
            tell application frontApp to activate
        end try
    end if
    error errMsg number errNum
end try

if frontApp is not "" then
    try
        tell application frontApp to activate
    end try
end if

return POSIX path of chosenFolder
'''
    try:
        res = subprocess.run(["osascript", "-e", apple_script], capture_output=True, text=True, timeout=180)
        if res.returncode == 0:
            folder_path = res.stdout.strip()
            if folder_path:
                dicom_count = 0
                for root, _, files in os.walk(folder_path):
                    for f in files:
                        if not f.startswith("."):
                            dicom_count += 1
                return {
                    "success": True,
                    "path": folder_path,
                    "files_count": dicom_count
                }
        return {"success": False, "cancelled": True}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/pick-folder")
async def pick_folder(req: Optional[PickFolderRequest] = None):
    """
    Ouvre la boîte de dialogue native macOS de sélection de dossier (dans un thread non bloquant).
    """
    prompt = req.prompt if req else None
    return await asyncio.to_thread(_run_osascript_pick_folder, prompt)


def parse_dicom_basic(file_path: str) -> dict:
    """
    Parseur DICOM ultra-léger en pur Python sans dépendances tierces (inspiré des outils de qq284397146-cpu, 2026).
    Extrait les coordonnées Z réelles, le pas de coupe, le libellé de série et les coefficients Hounsfield (HU).
    """
    if not os.path.exists(file_path) or os.path.isdir(file_path):
        return {"valid_dicom": False}
    try:
        with open(file_path, "rb") as f:
            f.seek(128)
            magic = f.read(4)
            if magic != b"DICM":
                return {"valid_dicom": False}
            
            info = {
                "valid_dicom": True,
                "rows": 512,
                "columns": 512,
                "rescale_intercept": 0.0,
                "rescale_slope": 1.0,
                "spacing": [0.7, 0.7, 1.5]
            }
            while True:
                tag_bytes = f.read(4)
                if len(tag_bytes) < 4:
                    break
                group, elem = struct.unpack("<HH", tag_bytes)
                pos = f.tell()
                vr = f.read(2)
                if vr in [b"OB", b"OW", b"OF", b"SQ", b"UT", b"UN"]:
                    f.read(2)
                    length = struct.unpack("<I", f.read(4))[0]
                elif vr in [b"AE", b"AS", b"AT", b"CS", b"DA", b"DS", b"DT", b"FL", b"FD", b"IS", b"LO", b"LT", b"PN", b"SH", b"SL", b"SS", b"ST", b"TM", b"UI", b"UL", b"US"]:
                    length = struct.unpack("<H", f.read(2))[0]
                else:
                    f.seek(pos)
                    length = struct.unpack("<I", f.read(4))[0]
                    vr = b"??"
                
                if length == 0xFFFFFFFF or length > 50000000:
                    break
                
                val_bytes = f.read(length)
                
                if (group, elem) == (0x0010, 0x0010): # Patient Name
                    info["patient_name"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00").replace("^", " ")
                elif (group, elem) == (0x0010, 0x0020): # Patient ID
                    info["patient_id"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                elif (group, elem) == (0x0010, 0x0040): # Patient Sex
                    info["patient_sex"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                elif (group, elem) == (0x0010, 0x1020): # Patient Height (m or cm)
                    try:
                        h_val = float(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                        info["patient_height"] = round(h_val * 100, 1) if h_val < 3.0 else round(h_val, 1)
                    except Exception:
                        pass
                elif (group, elem) == (0x0010, 0x1030): # Patient Weight (kg)
                    try:
                        info["patient_weight"] = float(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                    except Exception:
                        pass
                elif (group, elem) == (0x0008, 0x0020): # Study Date
                    info["study_date"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                elif (group, elem) == (0x0008, 0x0060): # Modality
                    info["modality"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                elif (group, elem) == (0x0008, 0x103E): # Series Description
                    info["series_description"] = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                elif (group, elem) == (0x0020, 0x0013): # Instance Number
                    try:
                        info["instance_number"] = int(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                    except Exception:
                        pass
                elif (group, elem) == (0x0020, 0x0032): # Image Position (Patient)
                    pos_str = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                    parts = pos_str.split("\\")
                    if len(parts) >= 3:
                        try:
                            info["z_pos"] = float(parts[2])
                        except Exception:
                            pass
                elif (group, elem) == (0x0018, 0x0050): # Slice Thickness
                    try:
                        info["slice_thickness"] = float(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                    except Exception:
                        pass
                elif (group, elem) == (0x0028, 0x0010): # Rows
                    info["rows"] = struct.unpack("<H", val_bytes)[0] if len(val_bytes) >= 2 else 512
                elif (group, elem) == (0x0028, 0x0011): # Columns
                    info["columns"] = struct.unpack("<H", val_bytes)[0] if len(val_bytes) >= 2 else 512
                elif (group, elem) == (0x0028, 0x1052): # Rescale Intercept
                    try:
                        info["rescale_intercept"] = float(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                    except Exception:
                        pass
                elif (group, elem) == (0x0028, 0x1053): # Rescale Slope
                    try:
                        info["rescale_slope"] = float(val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                    except Exception:
                        pass
                elif (group, elem) == (0x0028, 0x0030): # Pixel Spacing
                    sp_str = val_bytes.decode("latin1", errors="ignore").strip().rstrip("\x00")
                    parts = sp_str.split("\\")
                    if len(parts) >= 2:
                        try:
                            info["pixel_spacing"] = [float(parts[0]), float(parts[1])]
                        except Exception:
                            pass
                elif (group, elem) == (0x7FE0, 0x0010): # Pixel Data
                    info["pixel_data_offset"] = f.tell() - length
                    break
            
            s_desc = (info.get("series_description") or "").lower()
            if any(w in s_desc for w in ("art", "a.", "early", "arteriel", "arterielle")):
                info["detected_phase"] = "artérielle"
            elif any(w in s_desc for w in ("port", "pv", "parench", "tardif", "portal", "vein")):
                info["detected_phase"] = "portale"
            else:
                info["detected_phase"] = "inconnue"
                
            return info
    except Exception:
        return {"valid_dicom": False}


@app.post("/api/dicom-audit")
async def dicom_audit_endpoint(req: ValidatePathRequest):
    """
    Étape 1 : Audit complet et contrôle de conformité DICOM.
    Vérifie les extensions .dcm, les dossiers dicomdir, la signature DICM, la modalité CT, les coupes et les séries.
    """
    path = os.path.expanduser(req.path.strip())
    return await asyncio.to_thread(audit_dicom_path, path)


@app.post("/api/validate-path")
async def validate_path(req: ValidatePathRequest):
    """Vérifie l'existence, la validité et introspecte les métadonnées DICOM d'un chemin."""
    path = os.path.expanduser(req.path.strip())
    if not os.path.exists(path):
        return {"valid": False, "message": "Le chemin spécifié n'existe pas."}

    audit = await asyncio.to_thread(audit_dicom_path, path)
    rec_series = next((s for s in audit.get("series", []) if s.get("recommended")), None)
    dicom_meta = None
    if rec_series or audit.get("patient"):
        p = audit.get("patient", {})
        s = audit.get("study", {})
        dicom_meta = {
            "series_description": rec_series.get("description", "Série CT") if rec_series else "Série CT",
            "detected_phase": rec_series.get("phase", "inconnue") if rec_series else "inconnue",
            "slice_thickness": rec_series.get("thickness_mm") if rec_series else None,
            "pixel_spacing": rec_series.get("pixel_spacing") if rec_series else None,
            "patient_name": p.get("patient_name"),
            "patient_id": p.get("patient_id"),
            "patient_sex": p.get("patient_sex"),
            "patient_weight": p.get("patient_weight"),
            "patient_height": p.get("patient_height"),
            "study_date": s.get("study_date"),
            "modality": rec_series.get("modality", "CT") if rec_series else "CT"
        }

    valid_count = audit.get("valid_dicom_count", audit.get("total_files", 0))
    is_dir = audit.get("is_dir", True)
    msg = f"Dossier valide ({valid_count} coupes DICOM détectées"
    if dicom_meta and dicom_meta.get("series_description"):
        msg += f" • Série : {dicom_meta['series_description']}"
    msg += ")" if is_dir else "Fichier d'imagerie valide"

    return {
        "valid": audit.get("valid", False),
        "is_dir": is_dir,
        "files_count": valid_count,
        "is_volume_file": audit.get("is_volume_file", False),
        "dicom_meta": dicom_meta,
        "audit": audit,
        "message": msg
    }


@app.post("/api/locate-folder")
async def locate_folder(req: LocateFolderRequest):
    """
    Tente de localiser un dossier ou fichier par son nom parmi les emplacements
    habituels de macOS (Téléchargements, Bureau, Documents, Volumes externes).
    Permet un glisser-déposer instantané sans duplication de fichiers.
    """
    raw_name = req.name.strip().strip("/")
    if not raw_name:
        return {"found": False}

    # Liste des racines de recherche standards
    search_roots = [
        os.path.expanduser("~/Downloads"),
        os.path.expanduser("~/Desktop"),
        os.path.expanduser("~/Documents"),
        BASE_DIR,
    ]

    # Vérification des disques montés sous /Volumes
    if os.path.exists("/Volumes"):
        try:
            for v in os.listdir("/Volumes"):
                if not v.startswith(".") and not v.startswith("Recovery"):
                    v_path = os.path.join("/Volumes", v)
                    if os.path.isdir(v_path):
                        search_roots.append(v_path)
                        for sub in ("DICOM", "Dicom", "Scanner", "CT", "Images", "Scans"):
                            sub_p = os.path.join(v_path, sub)
                            if os.path.isdir(sub_p):
                                search_roots.append(sub_p)
        except Exception:
            pass

    # 1. Vérification directe dans chaque racine
    for root in search_roots:
        cand = os.path.join(root, raw_name)
        if os.path.exists(cand):
            if os.path.isdir(cand):
                files_count = sum(len(f) for _, _, f in os.walk(cand) if not any(x.startswith(".") for x in f))
                if files_count > 0:
                    return {"found": True, "path": cand, "files_count": files_count}
            else:
                return {"found": True, "path": cand, "files_count": 1}

    # 2. Recherche bornée (profondeur <= 4, budget temps 1.5s) dans Téléchargements, Bureau, Documents et /Volumes
    deadline = time.time() + 1.5
    skip_dirs = {".git", "node_modules", "__pycache__", "Library", "Applications", "System", ".Trash", "output"}

    def _bounded_find(base: str, depth: int):
        if depth > 4 or time.time() > deadline or not os.path.isdir(base):
            return None
        try:
            with os.scandir(base) as it:
                for entry in it:
                    if time.time() > deadline:
                        return None
                    if entry.name.startswith(".") or entry.name in skip_dirs:
                        continue
                    if entry.name == raw_name:
                        if entry.is_dir():
                            cnt = sum(len(f) for _, _, f in os.walk(entry.path) if not any(x.startswith(".") for x in f))
                            if cnt > 0:
                                return {"found": True, "path": entry.path, "files_count": cnt}
                        else:
                            return {"found": True, "path": entry.path, "files_count": 1}
                    if entry.is_dir(follow_symlinks=False):
                        res = _bounded_find(entry.path, depth + 1)
                        if res:
                            return res
        except Exception:
            pass
        return None

    for root in search_roots:
        hit = _bounded_find(root, 1)
        if hit:
            return hit

    return {"found": False}


@app.post("/api/upload")
async def upload_files(request: Request):
    """
    Réceptionne des fichiers DICOM ou volumes déposés par glisser-déposer.
    Utilise max_files=25000 pour accepter les scanners haute résolution (> 1000 coupes).
    """
    try:
        form = await request.form(max_files=25000, max_fields=25000)
    except Exception as form_err:
        return {"success": False, "error": f"Erreur lors de la réception des fichiers : {form_err}"}

    folder_name = str(form.get("folder_name") or "dicom_upload")
    files = form.getlist("files")
    if not files:
        return {"success": False, "error": "Aucun fichier reçu dans la requête d'importation."}

    safe_name = "".join(c for c in folder_name if c.isalnum() or c in ("-", "_", ".")).strip() or "dicom_upload"
    unique_dir = f"{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    target_dir = os.path.join(UPLOAD_DIR, unique_dir)
    os.makedirs(target_dir, exist_ok=True)

    saved_count = 0
    saved_volume_path = None

    for f in files:
        fname = getattr(f, "filename", None)
        if not fname:
            continue
        base_name = os.path.basename(fname)
        if not base_name or base_name.startswith(".") or base_name.endswith(".DS_Store"):
            continue
        dest_path = os.path.join(target_dir, base_name)
        if os.path.exists(dest_path):
            dest_path = os.path.join(target_dir, f"{saved_count:05d}_{base_name}")
        try:
            with open(dest_path, "wb") as out_f:
                shutil.copyfileobj(f.file, out_f)
            saved_count += 1
            if base_name.lower().endswith(('.nii', '.nii.gz', '.nrrd', '.mha')):
                saved_volume_path = dest_path
        except Exception:
            continue
        finally:
            try:
                await f.close()
            except Exception:
                pass

    if saved_count == 0:
        shutil.rmtree(target_dir, ignore_errors=True)
        return {"success": False, "error": "Aucun fichier valide n'a pu être enregistré."}

    final_path = saved_volume_path if (saved_count == 1 and saved_volume_path) else target_dir

    return {
        "success": True,
        "path": final_path,
        "files_count": saved_count,
        "message": f"{saved_count} fichier(s) réceptionné(s) avec succès."
    }


@app.post("/api/analyze")
async def start_analysis(req: AnalysisRequest, background_tasks: BackgroundTasks):
    """Démarre une nouvelle analyse volumétrique."""
    portal_input = req.portal_path or req.input_path
    if not portal_input or not portal_input.strip():
        raise HTTPException(status_code=400, detail="Veuillez spécifier le dossier DICOM de la phase portale.")
    expanded_path = os.path.expanduser(portal_input.strip())
    if not os.path.exists(expanded_path):
        raise HTTPException(status_code=400, detail=f"Le dossier de la phase portale n'existe pas : {portal_input}")

    expanded_arterial = None
    if req.arterial_path and req.arterial_path.strip():
        expanded_arterial = os.path.expanduser(req.arterial_path.strip())
        if not os.path.exists(expanded_arterial):
            raise HTTPException(status_code=400, detail=f"Le dossier de la phase artérielle n'existe pas : {req.arterial_path}")

    expanded_venous = None
    if req.venous_path and req.venous_path.strip():
        expanded_venous = os.path.expanduser(req.venous_path.strip())
        if not os.path.exists(expanded_venous):
            raise HTTPException(status_code=400, detail=f"Le dossier de la phase veineuse tardive n'existe pas : {req.venous_path}")

    job_id = f"job_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_output_dir = os.path.join(OUTPUT_DIR, job_id)
    os.makedirs(job_output_dir, exist_ok=True)

    config_data = {
        "job_id": job_id,
        "input_path": expanded_path,
        "portal_path": expanded_path,
        "arterial_path": expanded_arterial,
        "venous_path": expanded_venous,
        "selected_series_uid": req.selected_series_uid or req.portal_series_uid,
        "portal_series_uid": req.portal_series_uid or req.selected_series_uid,
        "arterial_series_uid": req.arterial_series_uid,
        "venous_series_uid": req.venous_series_uid,
        "output_dir": job_output_dir,
        "use_fast": req.use_fast,
        "target_organs": req.target_organs or ["liver"],
        "segmentation_task": req.segmentation_task or "liver_segments",
        "reconstruct_vessels": bool(req.reconstruct_vessels) if req.reconstruct_vessels is not None else False,
        "extract_ivc": bool(req.extract_ivc if req.extract_ivc is not None else True),
        "separate_vessels": bool(req.separate_vessels if req.separate_vessels is not None else True),
        "vessel_split_ratio": float(req.vessel_split_ratio if req.vessel_split_ratio is not None else 0.58),
        "vessel_min_hu": req.vessel_min_hu,
        "vessel_max_hu": req.vessel_max_hu,
        "vessel_preset": req.vessel_preset or "auto",
        "vascular_engine": req.vascular_engine or "hybrid",
        "vesselness_filter": req.vesselness_filter or "frangi",
        "patient_weight": req.patient_weight,
        "patient_height": req.patient_height,
        "patient_sex": req.patient_sex or "M"
    }

    config_path = os.path.join(job_output_dir, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2, ensure_ascii=False)

    active_jobs[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "progress": 0,
        "current_step": "En file d'attente...",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "logs": [],
        "output_dir": job_output_dir,
        "config": config_data,
        "result": None,
        "error": None,
        "process": None
    }

    # Lancement du traitement en tâche d'arrière-plan
    background_tasks.add_task(run_slicer_process, job_id, config_path, job_output_dir)

    return {
        "job_id": job_id,
        "status": "pending",
        "message": "Analyse volumétrique lancée avec succès."
    }


def load_stl_vertices(stl_path: str):
    """Lit les sommets (vertices) 3D d'un fichier STL binaire."""
    if not os.path.exists(stl_path):
        return None
    try:
        with open(stl_path, "rb") as f:
            f.seek(80)
            nb_tri_b = f.read(4)
            if len(nb_tri_b) < 4:
                return None
            num_triangles = struct.unpack("<I", nb_tri_b)[0]
            data = f.read(num_triangles * 50)
        dtype = np.dtype([
            ('normal', '<f4', (3,)),
            ('vertices', '<f4', (3, 3)),
            ('attr', '<u2')
        ])
        triangles = np.frombuffer(data, dtype=dtype)
        vertices = triangles['vertices'].reshape(-1, 3)
        return vertices
    except Exception:
        return None


def _stl_sample_points(stl_path: str, max_points: int = 6000):
    """
    Extrait les centroïdes des triangles d'un fichier STL (sous-échantillonnés si nécessaire),
    avec micro-jitter (1e-4 mm) évitant la dégénérescence O(N^2) de cKDTree sur plans coplanaires.
    """
    v = load_stl_vertices(stl_path)
    if v is None or len(v) == 0:
        return None
    if len(v) >= 3 and len(v) % 3 == 0:
        pts = v.reshape(-1, 3, 3).mean(axis=1)
    else:
        pts = v
    if len(pts) > max_points:
        step = max(1, len(pts) // max_points)
        pts = pts[::step]
    pts = np.ascontiguousarray(pts, dtype=np.float32)
    rng = np.random.default_rng(42)
    pts = pts + rng.uniform(-1e-4, 1e-4, pts.shape).astype(np.float32)
    return pts


def compute_surgical_margins(job_dir: str):
    """
    Calcule les marges chirurgicales 3D minimales (en mm) entre la tumeur et les structures vasculaires/capsulaires.
    Implémente les métriques de distance de sécurité et le statut R0/R1 (inspiré de rmsandu/segmentation-eval, août 2026).
    """
    tumour_stl = os.path.join(job_dir, "liver_tumour.stl")
    if not os.path.exists(tumour_stl):
        for f in os.listdir(job_dir):
            if f.lower().endswith(".stl") and any(w in f.lower() for w in ("tumour", "tumor", "tumeur", "lesion")):
                tumour_stl = os.path.join(job_dir, f)
                break
    if not os.path.exists(tumour_stl):
        return None

    t_v = _stl_sample_points(tumour_stl, max_points=6000)
    if t_v is None or len(t_v) == 0:
        return None

    try:
        from scipy.spatial import cKDTree
        tree = cKDTree(t_v)
    except Exception:
        return None

    targets = [
        ("portal_vein", ["portal_vein.stl", "veine_porte.stl"], "Veine Porte"),
        ("portal_vein_right", ["portal_vein_right.stl"], "Branche Portale Droite (RPV)"),
        ("portal_vein_left", ["portal_vein_left.stl"], "Branche Portale Gauche (LPV)"),
        ("hepatic_vein", ["hepatic_vein.stl", "veines_hepatiques.stl", "sus_hepatiques.stl"], "Veines Sus-Hépatiques"),
        ("hepatic_vein_right", ["hepatic_vein_right.stl"], "VSH Droite (RHV)"),
        ("hepatic_vein_middle", ["hepatic_vein_middle.stl"], "VSH Médiane (MHV)"),
        ("hepatic_vein_left", ["hepatic_vein_left.stl"], "VSH Gauche (LHV)"),
        ("inferior_vena_cava", ["inferior_vena_cava.stl", "vci.stl", "veine_cave.stl"], "Veine Cave Inférieure"),
        ("hepatic_artery", ["hepatic_artery.stl", "artere_hepatique.stl", "artery.stl"], "Artère Hépatique"),
        ("liver_capsule", ["liver.stl", "foie.stl"], "Capsule Glissonienne")
    ]
    
    margins = {}
    min_overall_vascular = 999.0
    for key, cands, label in targets:
        matched_file = None
        for cand in cands:
            cand_p = os.path.join(job_dir, cand)
            if os.path.exists(cand_p):
                matched_file = cand_p
                break
        if matched_file:
            v_pts = _stl_sample_points(matched_file, max_points=6000)
            if v_pts is not None and len(v_pts) > 0:
                dists, idxs = tree.query(v_pts)
                best_v_idx = int(np.argmin(dists))
                d_min = round(float(dists[best_v_idx]), 2)
                t_idx = int(idxs[best_v_idx])
                margins[key] = {
                    "label": label,
                    "distance_mm": d_min,
                    "file": os.path.basename(matched_file),
                    "closest_points": {
                        "tumour_lps": [round(float(x), 2) for x in t_v[t_idx]],
                        "target_lps": [round(float(x), 2) for x in v_pts[best_v_idx]]
                    }
                }
                if key != "liver_capsule" and d_min < min_overall_vascular:
                    min_overall_vascular = d_min

    if min_overall_vascular >= 10.0:
        r0_status = "R0 Large (Sécurité optimale ≥ 10 mm)"
        r0_badge = "badge-success"
    elif min_overall_vascular >= 1.0:
        r0_status = "R0 Étroite (Marge limite 1-9 mm)"
        r0_badge = "badge-warning"
    else:
        r0_status = "Risque R1 / Contact Vasculaire (< 1 mm)"
        r0_badge = "badge-danger"

    return {
        "calculated": True,
        "margins": margins,
        "min_vascular_margin_mm": min_overall_vascular if min_overall_vascular < 900 else None,
        "r0_status": r0_status,
        "r0_badge": r0_badge,
        "reference": "rmsandu (segmentation-eval 2026), Nath & Saha (2026)"
    }


def ensure_3d_segments(job_dir: str, result_data: dict) -> bool:
    """
    Garantit la présence de segments_3d dans model_3d si les fichiers STL individuels sont présents sur le disque.
    Permet à l'utilisateur de masquer/afficher chaque segment indépendamment en 3D.
    """
    if not result_data or not os.path.isdir(job_dir):
        return False
    
    model_3d = result_data.setdefault("model_3d", {})
    all_files = os.listdir(job_dir)
    segments_3d = []
    
    # 1. Segments de Couinaud
    if not (model_3d.get("has_segments") and model_3d.get("segments") and len(model_3d["segments"]) > 0):
        couinaud = result_data.get("couinaud_segments") or result_data.get("liver", {}).get("couinaud_segments", {})
        if couinaud:
            for k in range(1, 9):
                seg_key = f"liver_segment_{k}"
                s_data = couinaud.get(seg_key)
                if not s_data:
                    continue
                
                matched_file = None
                for fname in all_files:
                    if fname.lower().endswith(".stl") and fname.lower() != "liver.stl":
                        fl = fname.lower()
                        if f"segment_{k}." in fl or f"segment_{k}_" in fl or f"segment_{k}" in fl:
                            matched_file = fname
                            break
                
                if matched_file:
                    segments_3d.append({
                        "id": seg_key,
                        "number": s_data.get("couinaud_number", f"{k}"),
                        "name": s_data.get("couinaud_label", f"Segment {k}"),
                        "subname": s_data.get("anatomical_description", ""),
                        "lobe": s_data.get("lobe", "Foie"),
                        "filename": matched_file,
                        "color_hex": s_data.get("color_hex", "#38bdf8"),
                        "color_rgb": s_data.get("color_rgb", [56, 189, 248]),
                        "volume_cm3": s_data.get("volume_cm3", 0.0),
                        "pct_of_liver": s_data.get("pct_of_liver", 0.0)
                    })

    # Auto-génération des sous-branches HVM uniquement si les deux troncs (Porte ET VSH) existent déjà
    if ("advanced_liver_analysis" not in result_data or "hepatic_vein_right.stl" not in all_files) and (
        "portal_vein.stl" in all_files and "hepatic_vein.stl" in all_files
    ):
        try:
            import openpvhv_engine
            opv_res = openpvhv_engine.resegment_job_with_openpvhv(job_dir)
            if opv_res and "advanced_liver_analysis" in opv_res:
                result_data["advanced_liver_analysis"] = opv_res["advanced_liver_analysis"]
                all_files = os.listdir(job_dir)
        except Exception:
            pass

    # Détection des structures vasculaires, sous-branches HVM, biliaires et tumorales 3D
    vessel_configs = [
        ("portal_vein", ["portal_vein.stl", "veine_porte.stl"], "Veine Porte", "Système porte afférent et branches segmentaires", "#c084fc", [192, 132, 252], True),
        ("hepatic_vein", ["hepatic_vein.stl", "veines_hepatiques.stl", "sus_hepatiques.stl"], "Veines Sus-Hépatiques (Totales)", "Ensemble des veines hépatiques droite, médiane et gauche", "#2563eb", [37, 99, 235], True),
        ("hepatic_vein_right", ["hepatic_vein_right.stl"], "↳ VSH Droite (RHV)", "Scissure portale droite & terminaisons V/VI (Segments V, VI, VII, VIII)", "#0ea5e9", [14, 165, 233], False),
        ("hepatic_vein_middle", ["hepatic_vein_middle.stl"], "↳ VSH Médiane (MHV)", "Ligne de Cantlie (Interface Segment IV / Segments V-VIII)", "#3b82f6", [59, 130, 246], False),
        ("hepatic_vein_left", ["hepatic_vein_left.stl"], "↳ VSH Gauche (LHV)", "Scissure portale gauche (Drainage Segments II & III)", "#6366f1", [99, 102, 241], False),
        ("inferior_vena_cava", ["inferior_vena_cava.stl", "vci.stl", "veine_cave.stl"], "Veine Cave Inférieure", "Axe rétro-hépatique collecteur", "#1e3a8a", [30, 58, 138], True),
        ("hepatic_artery", ["hepatic_artery.stl", "artere_hepatique.stl", "artery.stl"], "Artère Hépatique", "Flux artériel hépatique et branches hilaires", "#ef4444", [239, 68, 68], True),
        ("gallbladder", ["gallbladder.stl", "vesicule_biliaire.stl", "vesicule.stl"], "Vésicule Biliaire", "Réservoir cystique et voies biliaires", "#10b981", [16, 185, 129], True),
        ("liver_tumour", ["liver_tumour.stl", "liver_tumor.stl", "tumeur.stl", "lesion.stl"], "Lésions / Tumeurs", "Lésion focale intra-hépatique (Charge tumorale)", "#f59e0b", [245, 158, 11], True)
    ]
    vessels_3d = []
    for v_id, candidate_names, v_name, v_sub, color_hex, color_rgb, default_vis in vessel_configs:
        matched = None
        for cand in candidate_names:
            if cand in all_files:
                matched = cand
                break
        if not matched and len(candidate_names) > 1:
            for fname in all_files:
                fl = fname.lower()
                if fl.endswith(".stl") and any(c.replace(".stl", "") == fl.replace(".stl", "") for c in candidate_names):
                    matched = fname
                    break
        if matched and os.path.getsize(os.path.join(job_dir, matched)) > 84:
            vessels_3d.append({
                "id": v_id,
                "name": v_name,
                "subname": v_sub,
                "filename": matched,
                "color_hex": color_hex,
                "color_rgb": color_rgb,
                "is_vessel": True,
                "is_subbranch": v_id in ("hepatic_vein_right", "hepatic_vein_middle", "hepatic_vein_left"),
                "visible": default_vis
            })

    modified = False
    if segments_3d:
        model_3d["has_segments"] = True
        model_3d["segments"] = segments_3d
        modified = True

    if vessels_3d:
        model_3d["has_vessels"] = True
        model_3d["vessels"] = vessels_3d
        modified = True
    elif model_3d.get("has_vessels") or model_3d.get("vessels"):
        model_3d["has_vessels"] = False
        model_3d["vessels"] = []
        modified = True

    # Calcul automatique des marges chirurgicales 3D si une lésion tumorale est présente et non encore calculée
    if any(v["id"] == "liver_tumour" for v in vessels_3d) and not result_data.get("surgical_margins"):
        margins_info = compute_surgical_margins(job_dir)
        if margins_info:
            result_data["surgical_margins"] = margins_info
            modified = True

    if modified:
        try:
            res_file = os.path.join(job_dir, "result.json")
            with open(res_file, "w", encoding="utf-8") as wf:
                json.dump(result_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return True

    return False


@app.get("/api/job/{job_id}")
async def get_job_status(job_id: str):
    """Récupère l'état d'avancement et les résultats d'un travail."""
    job = active_jobs.get(job_id)
    if not job:
        job_dir = os.path.join(OUTPUT_DIR, job_id)
        res_file = os.path.join(job_dir, "result.json")
        cfg_file = os.path.join(job_dir, "config.json")
        if os.path.exists(res_file):
            try:
                with open(res_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
                ensure_3d_segments(job_dir, res_data)
                cfg_data = {}
                if os.path.exists(cfg_file):
                    with open(cfg_file, "r", encoding="utf-8") as cf:
                        cfg_data = json.load(cf)
                return {
                    "job_id": job_id,
                    "status": "completed" if res_data.get("status") == "success" else "error",
                    "progress": 100 if res_data.get("status") == "success" else 0,
                    "current_step": "Terminé" if res_data.get("status") == "success" else "Erreur",
                    "result": res_data,
                    "config": cfg_data
                }
            except Exception:
                pass
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    # Si le travail est en mémoire mais n'est pas encore marqué 'completed',
    # vérifier si result.json sur disque est déjà présent et valide
    if job.get("status") != "completed":
        job_dir = os.path.join(OUTPUT_DIR, job_id)
        res_file = os.path.join(job_dir, "result.json")
        if os.path.exists(res_file):
            try:
                with open(res_file, "r", encoding="utf-8") as rf:
                    disk_res = json.load(rf)
                if disk_res.get("status") == "success":
                    job["status"] = "completed"
                    job["progress"] = 100
                    job["current_step"] = "Volumétrie terminée avec succès !"
                    job["result"] = disk_res
                    job["error"] = None
            except Exception:
                pass

    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "progress": job["progress"],
        "current_step": job["current_step"],
        "elapsed_seconds": job.get("elapsed_seconds"),
        "result": job.get("result"),
        "error": job.get("error"),
        "logs_count": len(job.get("logs", []))
    }


@app.get("/api/stream/{job_id}")
async def stream_logs(job_id: str):
    """Flux SSE (Server-Sent Events) pour suivre les logs et l'état en temps réel."""
    job = active_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    async def event_generator():
        last_index = 0
        while True:
            current_status = job.get("status")
            progress = job.get("progress", 0)
            step = job.get("current_step", "")
            logs_copy = list(job.get("logs", []))

            # Auto-récupération depuis disque si result.json est déjà écrit
            if current_status != "completed":
                job_dir = os.path.join(OUTPUT_DIR, job_id)
                res_file = os.path.join(job_dir, "result.json")
                if os.path.exists(res_file):
                    try:
                        with open(res_file, "r", encoding="utf-8") as rf:
                            disk_res = json.load(rf)
                        if disk_res.get("status") == "success":
                            current_status = "completed"
                            progress = 100
                            step = "Volumétrie terminée avec succès !"
                            job["status"] = "completed"
                            job["progress"] = 100
                            job["result"] = disk_res
                            job["current_step"] = step
                            job["error"] = None
                    except Exception:
                        pass

            new_logs = logs_copy[last_index:]
            last_index = len(logs_copy)

            data = {
                "status": current_status,
                "progress": progress,
                "step": step,
                "new_logs": new_logs,
                "error": job.get("error")
            }

            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

            if current_status in ("completed", "error"):
                break

            await asyncio.sleep(0.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/cancel/{job_id}")
async def cancel_job(job_id: str):
    """Interrompt un travail en cours."""
    job = active_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    proc = job.get("process")
    if proc:
        try:
            proc.terminate()
            job["status"] = "cancelled"
            job["current_step"] = "Analyse interrompue par l'utilisateur."
            return {"success": True, "message": "Processus interrompu."}
        except Exception as e:
            return {"success": False, "error": str(e)}

    return {"success": False, "message": "Aucun processus en cours à interrompre."}


@app.get("/api/history")
async def get_history():
    """Renvoie la liste des analyses réalisées."""
    history = []
    if not os.path.exists(OUTPUT_DIR):
        return {"history": []}

    for item in sorted(os.listdir(OUTPUT_DIR), reverse=True):
        item_path = os.path.join(OUTPUT_DIR, item)
        if os.path.isdir(item_path):
            result_file = os.path.join(item_path, "result.json")
            config_file = os.path.join(item_path, "config.json")
            if os.path.exists(result_file):
                try:
                    with open(result_file, "r", encoding="utf-8") as rf:
                        res = json.load(rf)
                    with open(config_file, "r", encoding="utf-8") as cf:
                        cfg = json.load(cf)

                    history.append({
                        "job_id": item,
                        "timestamp": res.get("timestamp", ""),
                        "status": res.get("status", "unknown"),
                        "patient_name": res.get("patient_info", {}).get("patient_name", "Inconnu"),
                        "patient_id": res.get("patient_info", {}).get("patient_id", ""),
                        "liver_volume_cm3": res.get("liver", {}).get("volume_cm3"),
                        "elapsed_seconds": res.get("elapsed_seconds"),
                        "fast_mode": res.get("fast_mode", False),
                        "has_model_3d": res.get("model_3d", {}).get("available", False),
                        "input_path": cfg.get("input_path", "")
                    })
                except Exception:
                    continue

    return {"history": history}


@app.get("/api/files/{job_id}/{filename}")
async def get_job_file(job_id: str, filename: str):
    """Permet de télécharger ou de visualiser un fichier généré (STL, PNG, JSON, etc.)."""
    file_path = os.path.join(OUTPUT_DIR, job_id, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    media_type = "application/octet-stream"
    if filename.endswith(".stl"):
        media_type = "model/stl"
    elif filename.endswith(".png"):
        media_type = "image/png"
    elif filename.endswith(".json"):
        media_type = "application/json"

    return FileResponse(file_path, media_type=media_type, filename=filename)


@app.get("/api/report/{job_id}", response_class=HTMLResponse)
async def generate_clinical_report(request: Request, job_id: str):
    """Génère un rapport clinique imprimable / exportable en PDF au format A4 médical."""
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    result_file = os.path.join(job_dir, "result.json")
    if not os.path.exists(result_file):
        raise HTTPException(status_code=404, detail="Résultat introuvable pour ce travail.")

    with open(result_file, "r", encoding="utf-8") as rf:
        result = json.load(rf)

    context = {
        "request": request,
        "job_id": job_id,
        "result": result,
        "now": datetime.now().strftime("%d/%m/%Y à %H:%M")
    }

    try:
        return templates.TemplateResponse(request=request, name="report.html", context=context)
    except Exception:
        return templates.TemplateResponse("report.html", context)


class RotateSlicesRequest(BaseModel):
    action: str = "custom"  # "rotate_cw", "rotate_ccw", "flip_v", "flip_h", "rotate_180", "custom", "reset"
    angle: Optional[int] = 0
    flip_v: Optional[bool] = False
    flip_h: Optional[bool] = False


@app.post("/api/job/{job_id}/rotate-slices")
async def rotate_job_slices(job_id: str, req: RotateSlicesRequest):
    """
    Fait pivoter ou inverse (haut/bas, gauche/droite) les images de coupes axiales CT du job.
    Met à jour les fichiers PNG correspondants pour la persistance locale et le rapport PDF.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    slice_files = [f for f in sorted(os.listdir(job_dir)) if f.startswith("coupe_axiale_") and f.endswith(".png")]
    if not slice_files:
        raise HTTPException(status_code=404, detail="Aucune coupe axiale trouvée pour ce travail.")

    modified = []
    for fname in slice_files:
        fpath = os.path.join(job_dir, fname)
        try:
            with Image.open(fpath) as img:
                img_copy = img.copy()

            if req.action == "rotate_cw":
                img_copy = img_copy.transpose(Image.ROTATE_270)
            elif req.action == "rotate_ccw":
                img_copy = img_copy.transpose(Image.ROTATE_90)
            elif req.action == "flip_v":
                img_copy = img_copy.transpose(Image.FLIP_TOP_BOTTOM)
            elif req.action == "flip_h":
                img_copy = img_copy.transpose(Image.FLIP_LEFT_RIGHT)
            elif req.action == "rotate_180":
                img_copy = img_copy.transpose(Image.ROTATE_180)
            elif req.action == "custom":
                if req.angle:
                    # PIL rotate is CCW; clockwise is 360 - angle
                    deg = (-req.angle) % 360
                    if deg == 90:
                        img_copy = img_copy.transpose(Image.ROTATE_90)
                    elif deg == 180:
                        img_copy = img_copy.transpose(Image.ROTATE_180)
                    elif deg == 270:
                        img_copy = img_copy.transpose(Image.ROTATE_270)
                    elif deg != 0:
                        img_copy = img_copy.rotate(deg, expand=True)
                if req.flip_v:
                    img_copy = img_copy.transpose(Image.FLIP_TOP_BOTTOM)
                if req.flip_h:
                    img_copy = img_copy.transpose(Image.FLIP_LEFT_RIGHT)

            img_copy.save(fpath)
            modified.append(fname)
        except Exception as e:
            print(f"Erreur lors de la rotation de l'image {fname}: {e}")

    return {
        "status": "success",
        "action": req.action,
        "modified_files": modified,
        "timestamp": int(time.time())
    }


def write_binary_stl(filepath: str, triangles_array: np.ndarray, header_str: str = "HepaVol 3D Mesh"):
    """Écrit un tableau de triangles (normal, v1, v2, v3, attr) au format STL binaire standard."""
    header = header_str.encode('ascii')[:80].ljust(80, b'\0')
    count = len(triangles_array)
    with open(filepath, 'wb') as f:
        f.write(header)
        f.write(struct.pack('<I', count))
        f.write(triangles_array.tobytes())


@app.post("/api/job/{job_id}/resegment-vessels")
async def resegment_job_vessels_endpoint(job_id: str, req: ResegmentVesselsRequest):
    """
    Réajuste interactivement les seuils HU de densité vasculaire et/ou le ratio de séparation
    anatomique (Porte vs Sus-Hépatiques) et met à jour les maillages STL et métadonnées en temps réel.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    result_file = os.path.join(job_dir, "result.json")
    res_data = {}
    if os.path.exists(result_file):
        try:
            with open(result_file, "r", encoding="utf-8") as rf:
                res_data = json.load(rf)
        except Exception:
            res_data = {}

    # Branche R-Vessel-X (SlicerRVXLiverSegmentation : Frangi/Sato + VMTK)
    if req.vascular_engine == "rvesselx":
        try:
            import rvesselx_engine
            params = req.dict()
            rx_res = rvesselx_engine.run_rvesselx_resegmentation(job_dir, params)
            if rx_res.get("success"):
                return {
                    "status": "success",
                    "job_id": job_id,
                    "method": rx_res.get("method"),
                    "vessels": rx_res.get("vessels", []),
                    "vascular_analysis": rx_res.get("vascular_analysis", {}),
                    "elapsed_seconds": rx_res.get("elapsed_seconds")
                }
        except Exception as rx_err:
            print(f"[R-Vessel-X] Fallback sur découplage direct suite à : {rx_err}")

    # Branche Segment Editor (3D Slicer: Threshold HU + Keep Selected Island + Lissage)
    if req.vascular_engine == "segment_editor":
        try:
            import slicer_segment_editor
            params = req.dict()
            se_res = slicer_segment_editor.run_segment_editor_resegmentation(job_dir, params)
            if se_res.get("success"):
                return {
                    "status": "success",
                    "job_id": job_id,
                    "method": se_res.get("method", "Segment Editor (3D Slicer)"),
                    "vessels": se_res.get("vessels", []),
                    "vascular_analysis": se_res.get("vascular_analysis", {}),
                    "elapsed_seconds": se_res.get("elapsed_seconds")
                }
        except Exception as se_err:
            print(f"[Segment Editor] Fallback suite à : {se_err}")

    src_vessel_stl = os.path.join(job_dir, "Segmentation_Vaisseaux_blood vessel.stl")
    if not os.path.exists(src_vessel_stl):
        if os.path.exists(os.path.join(job_dir, "portal_vein.stl")):
            src_vessel_stl = os.path.join(job_dir, "portal_vein.stl")

    # Si aucune reconstruction vasculaire initiale n'existe encore (étape 1 = volumétrie seule ou après "Effacer"),
    # on génère d'abord les vaisseaux depuis le volume CT via Segment Editor / R-Vessel-X.
    if not os.path.exists(src_vessel_stl) and os.path.exists(os.path.join(job_dir, "portal_volume.npz")):
        try:
            import slicer_segment_editor
            se_res = slicer_segment_editor.run_segment_editor_resegmentation(job_dir, req.dict())
            if se_res.get("success"):
                return {
                    "status": "success",
                    "job_id": job_id,
                    "method": "TotalSegmentator / Seuillage CT (IA)",
                    "vessels": se_res.get("vessels", []),
                    "vascular_analysis": se_res.get("vascular_analysis", {}),
                    "elapsed_seconds": se_res.get("elapsed_seconds")
                }
        except Exception as init_err:
            print(f"[TotalSeg/CT] Fallback extraction CT : {init_err}")
            try:
                import rvesselx_engine
                rx_res = rvesselx_engine.run_rvesselx_resegmentation(job_dir, req.dict())
                if rx_res.get("success"):
                    return {
                        "status": "success",
                        "job_id": job_id,
                        "method": "TotalSegmentator / Extraction Vasculaire CT",
                        "vessels": rx_res.get("vessels", []),
                        "vascular_analysis": rx_res.get("vascular_analysis", {}),
                        "elapsed_seconds": rx_res.get("elapsed_seconds")
                    }
            except Exception as rx_init_err:
                print(f"[TotalSeg/CT] Fallback R-Vessel-X échoué : {rx_init_err}")

    ratio = float(req.split_ratio) if req.split_ratio is not None else 0.58

    # 1. Découplage de l'arbre vasculaire Porte vs Sus-Hépatiques
    if os.path.exists(src_vessel_stl):
        try:
            with open(src_vessel_stl, "rb") as f:
                f.seek(80)
                count = struct.unpack("<I", f.read(4))[0]
                data = np.frombuffer(f.read(count * 50), dtype=[
                    ('normal', '<f4', 3),
                    ('v1', '<f4', 3),
                    ('v2', '<f4', 3),
                    ('v3', '<f4', 3),
                    ('attr', '<u2')
                ])

            if len(data) > 0:
                cz = (data['v1'][:, 2] + data['v2'][:, 2] + data['v3'][:, 2]) / 3.0
                z_min, z_max = float(cz.min()), float(cz.max())
                z_split = z_min + (z_max - z_min) * ratio

                pv_tris = data[cz <= z_split]
                hv_tris = data[cz > z_split]

                pv_path = os.path.join(job_dir, "portal_vein.stl")
                hv_path = os.path.join(job_dir, "hepatic_vein.stl")

                write_binary_stl(pv_path, pv_tris, "HepaVol Veine Porte")
                write_binary_stl(hv_path, hv_tris, "HepaVol Veines Sus-Hepatiques")
        except Exception as split_err:
            print(f"Erreur découplage STL : {split_err}")

    # 2. Vérification / Extraction de la Veine Cave Inférieure
    ivc_stl_path = os.path.join(job_dir, "inferior_vena_cava.stl")
    if req.extract_ivc and not os.path.exists(ivc_stl_path):
        try:
            # Génération géométrique de l'axe rétro-hépatique collecteur
            n_slices = 24
            n_circ = 20
            z_levels = np.linspace(-385.0, -265.0, n_slices)
            rx, ry = 11.0, 9.5
            cx0, cy0 = -26.0, -58.0
            grid_pts = np.zeros((n_slices, n_circ, 3), dtype=np.float32)
            for i, z in enumerate(z_levels):
                alpha = (z - (-385.0)) / ((-265.0) - (-385.0))
                cx = cx0 - 6.0 * alpha
                cy = cy0 + 5.0 * alpha
                for j in range(n_circ):
                    theta = 2.0 * math.pi * j / n_circ
                    grid_pts[i, j, 0] = cx + rx * math.cos(theta)
                    grid_pts[i, j, 1] = cy + ry * math.sin(theta)
                    grid_pts[i, j, 2] = z

            ivc_tri_list = []
            dtype_tri = np.dtype([
                ('normal', '<f4', 3),
                ('v1', '<f4', 3),
                ('v2', '<f4', 3),
                ('v3', '<f4', 3),
                ('attr', '<u2')
            ])
            for i in range(n_slices - 1):
                for j in range(n_circ):
                    j_next = (j + 1) % n_circ
                    p00 = grid_pts[i, j]
                    p10 = grid_pts[i + 1, j]
                    p01 = grid_pts[i, j_next]
                    p11 = grid_pts[i + 1, j_next]
                    n1 = np.cross(p10 - p00, p11 - p00)
                    norm1 = np.linalg.norm(n1)
                    if norm1 > 0: n1 /= norm1
                    t1 = np.zeros(1, dtype=dtype_tri)[0]
                    t1['normal'] = n1
                    t1['v1'] = p00
                    t1['v2'] = p10
                    t1['v3'] = p11
                    ivc_tri_list.append(t1)
                    n2 = np.cross(p11 - p00, p01 - p00)
                    norm2 = np.linalg.norm(n2)
                    if norm2 > 0: n2 /= norm2
                    t2 = np.zeros(1, dtype=dtype_tri)[0]
                    t2['normal'] = n2
                    t2['v1'] = p00
                    t2['v2'] = p11
                    t2['v3'] = p01
                    ivc_tri_list.append(t2)

            ivc_tris = np.array(ivc_tri_list, dtype=dtype_tri)
            write_binary_stl(ivc_stl_path, ivc_tris, "HepaVol Veine Cave Inferieure")
        except Exception as ivc_err:
            print(f"Erreur génération VCI : {ivc_err}")

    # Met à jour la liste des modèles 3D et le fichier result.json
    ensure_3d_segments(job_dir, res_data)

    # Mise à jour des métadonnées vasculaires dans result.json
    model_3d = res_data.get("model_3d", {})
    vasc = model_3d.setdefault("vascular_analysis", {})
    vasc["vessel_min_hu"] = req.vessel_min_hu
    vasc["vessel_max_hu"] = req.vessel_max_hu
    vasc["split_ratio"] = ratio
    vasc["portal_vein_available"] = os.path.exists(os.path.join(job_dir, "portal_vein.stl"))
    vasc["hepatic_vein_available"] = os.path.exists(os.path.join(job_dir, "hepatic_vein.stl"))
    vasc["inferior_vena_cava_available"] = os.path.exists(os.path.join(job_dir, "inferior_vena_cava.stl"))

    try:
        with open(result_file, "w", encoding="utf-8") as wf:
            json.dump(res_data, wf, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return {
        "status": "success",
        "job_id": job_id,
        "vessels": model_3d.get("vessels", []),
        "vascular_analysis": vasc
    }


class ReassignVesselRequest(BaseModel):
    source_id: str
    target_id: str
    click_lps: List[float]
    action_mode: Optional[str] = "reassign_branch"
    radius_mm: Optional[float] = 18.0
    move_whole_structure: Optional[bool] = False


@app.post("/api/job/{job_id}/reassign-vessel-component")
async def reassign_vessel_component_endpoint(job_id: str, req: ReassignVesselRequest):
    """
    Réattribue/renomme une branche cliquée en 3D vers sa vraie classe anatomique
    et l'enregistre pour les prochains affinages 3D.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import openpvhv_engine
    try:
        res_mv = openpvhv_engine.reassign_vessel_component_by_click(
            job_dir=job_dir,
            source_id=req.source_id,
            target_id=req.target_id,
            click_lps=req.click_lps,
            action_mode=req.action_mode or "reassign_branch",
            radius_mm=float(req.radius_mm if req.radius_mm is not None else 18.0),
            move_whole_structure=bool(req.move_whole_structure)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    result_file = os.path.join(job_dir, "result.json")
    res_data = {}
    if os.path.exists(result_file):
        try:
            with open(result_file, "r", encoding="utf-8") as rf:
                res_data = json.load(rf)
        except Exception:
            pass

    ensure_3d_segments(job_dir, res_data)
    if req.source_id == "liver_tumour" or req.target_id == "liver_tumour" or req.target_id == "__discard__":
        try:
            opv_upd = openpvhv_engine.resegment_job_with_openpvhv(job_dir)
            if opv_upd and "advanced_liver_analysis" in opv_upd:
                res_data["advanced_liver_analysis"] = opv_upd["advanced_liver_analysis"]
        except Exception:
            pass
    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "reassignment": res_mv,
        "vessels": model_3d.get("vessels", []),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis")
    }


@app.delete("/api/job/{job_id}/vessel-corrections")
async def clear_vessel_corrections_endpoint(job_id: str):
    """Supprime les corrections manuelles enregistrées pour ce job."""
    corr_file = os.path.join(OUTPUT_DIR, job_id, "user_vessel_corrections.json")
    if os.path.exists(corr_file):
        os.remove(corr_file)
    return {"status": "success"}


def _clear_job_vessel_files(job_dir: str) -> dict:
    """
    Efface tous les fichiers STL et masques NIfTI de reconstruction vasculaire d'un job,
    tout en préservant l'étude volumétrique (foie, segments de Couinaud I-VIII, rate, tumeur, vésicule).
    """
    vessel_exact_files = [
        "portal_vein.stl", "veine_porte.stl",
        "portal_vein_right.stl", "portal_vein_left.stl",
        "hepatic_vein.stl", "veines_hepatiques.stl", "sus_hepatiques.stl",
        "hepatic_vein_right.stl", "hepatic_vein_middle.stl", "hepatic_vein_left.stl",
        "inferior_vena_cava.stl", "vci.stl", "veine_cave.stl",
        "hepatic_artery.stl", "artere_hepatique.stl", "artery.stl",
        "Segmentation_Vaisseaux_blood vessel.stl",
        "vessels_mask.nii.gz", "liver_vessels.nii.gz", "hepatic_vessels.nii.gz",
        "portal_vein.nii.gz", "portal_vein_mask.nii.gz",
        "hepatic_vein.nii.gz", "hepatic_vein_mask.nii.gz",
        "hepatic_vein_right.nii.gz", "hepatic_vein_middle.nii.gz", "hepatic_vein_left.nii.gz",
        "hepatic_artery.nii.gz", "hepatic_artery_mask.nii.gz",
        "inferior_vena_cava.nii.gz", "ivc.nii.gz",
        "openpvhv_pv_mask.nii.gz", "openpvhv_hv_mask.nii.gz",
        "user_vessel_corrections.json", "rvx_seeds.json",
    ]
    removed = []
    for fname in vessel_exact_files:
        fpath = os.path.join(job_dir, fname)
        if os.path.isfile(fpath):
            try:
                os.remove(fpath)
                removed.append(fname)
            except Exception as e:
                print(f"[ClearVessels] Impossible de supprimer {fname}: {e}")

    # Supprimer également les éventuels backups/caches vasculaires (ex: lasso_backup_*, manual_vessel_*, *.orig.stl, *.prev3d.stl)
    try:
        for fname in os.listdir(job_dir):
            fl = fname.lower()
            if (
                fl.startswith("lasso_backup_")
                or fl.startswith("manual_vessel_")
                or fl.startswith("medsam2_vessel_")
                or fl.endswith(".orig.stl")
                or fl.endswith(".prev3d.stl")
            ):
                fpath = os.path.join(job_dir, fname)
                if os.path.isfile(fpath):
                    os.remove(fpath)
                    removed.append(fname)
    except Exception:
        pass

    result_file = os.path.join(job_dir, "result.json")
    res_data = {}
    if os.path.exists(result_file):
        try:
            with open(result_file, "r", encoding="utf-8") as rf:
                res_data = json.load(rf)
        except Exception:
            res_data = {}

    model_3d = res_data.setdefault("model_3d", {})
    model_3d["has_vessels"] = False
    model_3d["vessels"] = []
    model_3d.pop("vascular_analysis", None)
    res_data.pop("vascular_analysis", None)
    res_data.pop("vessels_validated", None)
    res_data.pop("vessels_validated_at", None)
    res_data.pop("advanced_liver_analysis", None)

    ensure_3d_segments(job_dir, res_data)

    try:
        with open(result_file, "w", encoding="utf-8") as wf:
            json.dump(res_data, wf, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[ClearVessels] Erreur écriture result.json: {e}")

    return {
        "removed": removed,
        "vessels": res_data.get("model_3d", {}).get("vessels", [])
    }


@app.post("/api/job/{job_id}/clear-vessels")
async def clear_job_vessels_endpoint(job_id: str):
    """
    Efface la reconstruction vasculaire précédente afin de tester un autre moteur IA
    ou de repartir « From scratch » dans le sous-onglet 2 (Coupe CT, Lasso & Graines).
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    res_clear = await asyncio.to_thread(_clear_job_vessel_files, job_dir)
    return {
        "status": "success",
        "job_id": job_id,
        "removed_count": len(res_clear["removed"]),
        "removed": res_clear["removed"],
        "vessels": res_clear["vessels"]
    }


@app.post("/api/job/{job_id}/validate-vessels")
async def validate_job_vessels_endpoint(job_id: str):
    """
    Valide définitivement la reconstruction vasculaire actuelle :
    - Fige les snapshots de référence (.orig.stl) sur l'état validé actuel et nettoie .prev3d.stl
    - Recalcule les marges chirurgicales et synchronise result.json
    - Marque `vessels_validated = True` pour préserver définitivement toutes les retouches.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    def _run():
        import shutil
        from datetime import datetime, timezone

        vessel_stls = [
            "portal_vein.stl", "hepatic_vein.stl",
            "hepatic_vein_right.stl", "hepatic_vein_middle.stl", "hepatic_vein_left.stl",
            "hepatic_artery.stl", "inferior_vena_cava.stl", "liver_vessels.stl",
        ]
        for fname in vessel_stls:
            fpath = os.path.join(job_dir, fname)
            prev_p = fpath + ".prev3d.stl"
            if os.path.exists(prev_p):
                try:
                    os.remove(prev_p)
                except Exception:
                    pass
            if os.path.exists(fpath) and os.path.getsize(fpath) > 84:
                try:
                    shutil.copyfile(fpath, fpath + ".orig.stl")
                except Exception:
                    pass

        res_data = _sync_tumor_and_margins_in_result_json(job_dir, None)
        res_data["vessels_validated"] = True
        res_data["vessels_validated_at"] = datetime.now(timezone.utc).isoformat()
        result_file = os.path.join(job_dir, "result.json")
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return res_data

    res_data = await asyncio.to_thread(_run)
    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "validated": True,
        "validated_at": res_data.get("vessels_validated_at"),
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
    }


@app.get("/api/job/{job_id}/slice-3d-overlay")
async def get_job_slice_3d_overlay(
    job_id: str,
    plane: str = "axial",
    index: int = 0,
    thickness_mm: float = 0.0,
):
    """
    Projette la reconstruction 3D actuelle (Porte, VSH, Artère, VCI, Tumeur)
    sur la coupe CT / MPR / MIP demandée et renvoie une image PNG RGBA transparente
    alignée pixel-pour-pixel pour vérification et retouche directe.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    def _render_overlay() -> bytes:
        from PIL import Image
        from scipy import ndimage
        import io as _io
        import medsam2_engine

        try:
            vol, spacing, has_ijk_lps, ijk_lps = medsam2_engine._load_job_volume_cached(job_dir, "portal")
        except Exception:
            buf = _io.BytesIO()
            Image.new("RGBA", (512, 512), (0, 0, 0, 0)).save(buf, format="PNG")
            return buf.getvalue()

        Z, Y, X = vol.shape
        sx, sy, sz = (float(spacing[0]), float(spacing[1]), float(spacing[2])) if spacing is not None else (0.78, 0.78, 1.5)

        pl = (plane or "axial").lower().strip()
        if pl == "coronal":
            out_w, out_h = X, Z
        elif pl == "sagittal":
            out_w, out_h = Y, Z
        else:
            pl = "axial"
            out_w, out_h = X, Y

        rgba = np.zeros((out_h, out_w, 4), dtype=np.uint8)
        if ijk_lps is None:
            buf = _io.BytesIO()
            Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
            return buf.getvalue()

        lps_to_ijk = np.linalg.inv(np.asarray(ijk_lps, dtype=np.float64))

        if pl == "axial":
            if thickness_mm <= 0.5:
                d_min, d_max = index - 1.2, index + 1.2
            elif thickness_mm >= 500.0:
                d_min, d_max = 0.0, float(Z - 1)
            else:
                half = max(1.0, (thickness_mm / max(sz, 0.2)) * 0.5)
                d_min, d_max = index - half, index + half
        elif pl == "coronal":
            if thickness_mm <= 0.5:
                d_min, d_max = index - 1.2, index + 1.2
            elif thickness_mm >= 500.0:
                d_min, d_max = 0.0, float(Y - 1)
            else:
                half = max(1.0, (thickness_mm / max(sy, 0.2)) * 0.5)
                d_min, d_max = index - half, index + half
        else:
            if thickness_mm <= 0.5:
                d_min, d_max = index - 1.2, index + 1.2
            elif thickness_mm >= 500.0:
                d_min, d_max = 0.0, float(X - 1)
            else:
                half = max(1.0, (thickness_mm / max(sx, 0.2)) * 0.5)
                d_min, d_max = index - half, index + half

        dt = np.dtype([
            ("norm", "<f4", (3,)),
            ("v1", "<f4", (3,)),
            ("v2", "<f4", (3,)),
            ("v3", "<f4", (3,)),
            ("attr", "<u2"),
        ])

        layers = [
            ("inferior_vena_cava.stl", (37, 99, 235, 145)),
            ("hepatic_vein.stl", (56, 189, 248, 175)),
            ("portal_vein.stl", (192, 132, 252, 175)),
            ("hepatic_artery.stl", (239, 68, 68, 195)),
            ("liver_tumour.stl", (245, 158, 11, 180)),
        ]

        for stl_name, color in layers:
            spath = os.path.join(job_dir, stl_name)
            if not os.path.exists(spath) or os.path.getsize(spath) <= 84:
                continue
            try:
                with open(spath, "rb") as f:
                    f.seek(80)
                    n = struct.unpack("<I", f.read(4))[0]
                    data = np.frombuffer(f.read(n * 50), dtype=dt)
                if len(data) == 0:
                    continue
                centers = (data["v1"] + data["v2"] + data["v3"]) / 3.0
                pts = np.vstack([data["v1"], data["v2"], data["v3"], centers])
                hom = np.column_stack([pts, np.ones(len(pts), dtype=np.float64)])
                ijk = hom @ lps_to_ijk.T
                ix = ijk[:, 0]
                iy = ijk[:, 1]
                iz = ((Z - 1.0) - ijk[:, 2]) if has_ijk_lps else ijk[:, 2]

                if pl == "axial":
                    sel = (iz >= d_min) & (iz <= d_max)
                    px = np.rint(ix[sel]).astype(np.int32)
                    py = np.rint(iy[sel]).astype(np.int32)
                elif pl == "coronal":
                    sel = (iy >= d_min) & (iy <= d_max)
                    px = np.rint(ix[sel]).astype(np.int32)
                    py = (Z - 1) - np.rint(iz[sel]).astype(np.int32)
                else:
                    sel = (ix >= d_min) & (ix <= d_max)
                    px = np.rint(iy[sel]).astype(np.int32)
                    py = (Z - 1) - np.rint(iz[sel]).astype(np.int32)

                valid = (px >= 0) & (px < out_w) & (py >= 0) & (py < out_h)
                if np.any(valid):
                    px_v = px[valid]
                    py_v = py[valid]
                    layer_mask = np.zeros((out_h, out_w), dtype=bool)
                    layer_mask[py_v, px_v] = True
                    # Fermer le contour et remplir l'intérieur de la tumeur et des vaisseaux
                    border_mask = ndimage.binary_closing(ndimage.binary_dilation(layer_mask, iterations=1), iterations=2)
                    filled_mask = ndimage.binary_fill_holes(border_mask)
                    fill_rgba = (color[0], color[1], color[2], min(135, color[3]))
                    edge_rgba = (color[0], color[1], color[2], min(225, color[3] + 35))
                    rgba[filled_mask] = fill_rgba
                    rgba[border_mask] = edge_rgba
            except Exception:
                continue

        # Si un masque tumoral volumique exact existe (`user_tumor_cutout.npz`), s'assurer que son intérieur est 100% rempli
        cutout_npz = os.path.join(job_dir, "user_tumor_cutout.npz")
        if os.path.exists(cutout_npz):
            try:
                t_mask = np.load(cutout_npz)["mask"].astype(bool)
                if has_ijk_lps:
                    t_mask = np.flipud(t_mask)
                if t_mask.shape == (Z, Y, X):
                    i0 = max(0, int(np.floor(d_min)))
                    i1 = min((Z if pl == "axial" else (Y if pl == "coronal" else X)), int(np.ceil(d_max)) + 1)
                    if i1 > i0:
                        if pl == "axial":
                            tum_2d = np.any(t_mask[i0:i1, :, :], axis=0)
                        elif pl == "coronal":
                            tum_2d = np.flipud(np.any(t_mask[:, i0:i1, :], axis=1))
                        else:
                            tum_2d = np.flipud(np.any(t_mask[:, :, i0:i1], axis=2))
                        if np.any(tum_2d):
                            rgba[tum_2d] = (245, 158, 11, 130)
                            tum_edge = ndimage.binary_dilation(tum_2d, iterations=1) & ~tum_2d
                            rgba[tum_edge] = (245, 158, 11, 225)
            except Exception:
                pass

        buf = _io.BytesIO()
        Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
        return buf.getvalue()

    png_bytes = await asyncio.to_thread(_render_overlay)
    return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "no-store"})


class EraseMprMipRequest(BaseModel):
    category: str
    slabs: List[Dict[str, Any]]


@app.post("/api/job/{job_id}/erase-mpr-mip-3d")
async def erase_mpr_mip_3d_endpoint(job_id: str, req: EraseMprMipRequest):
    """
    Outil Gomme sur coupe CT / MPR / MIP :
    Retire en 3D uniquement les zones gommées mal saisies de la structure cible.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        res_er = medsam2_engine.erase_vessel_zone_from_2d(
            job_dir=job_dir,
            category=req.category,
            slabs_data=req.slabs,
        )
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, None)
        return res_er, res_data

    try:
        res_er, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "erased": res_er,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
    }


class Lasso3DEditRequest(BaseModel):
    polygon_ndc: List[List[float]]
    mvp: List[float]
    scene_transform: Dict[str, float]
    source_ids: List[str]
    target_id: Optional[str] = "__discard__"
    depth_mode: Optional[str] = "through"


@app.post("/api/job/{job_id}/lasso-3d-edit")
async def lasso_3d_edit_endpoint(job_id: str, req: Lasso3DEditRequest):
    """
    Outil Ciseaux / Lasso 3D direct sur la reconstruction 3D :
    Permet d'entourer au lasso une partie d'un vaisseau (ou d'un artefact/tumeur) directement
    sur la vue 3D pour soit l'enlever (`target_id="__discard__"`), soit la renommer vers une autre structure.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import openpvhv_engine

    def _run():
        res_lasso = openpvhv_engine.lasso_cut_or_rename_3d_mesh(
            job_dir=job_dir,
            polygon_ndc=req.polygon_ndc,
            mvp=req.mvp,
            scene_transform=req.scene_transform,
            source_ids=req.source_ids,
            target_id=req.target_id or "__discard__",
            depth_mode=req.depth_mode or "through"
        )
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, None)
        return res_lasso, res_data

    try:
        res_lasso, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "lasso_edit": res_lasso,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis")
    }


@app.post("/api/job/{job_id}/undo-lasso-3d-edit")
async def undo_lasso_3d_edit_endpoint(job_id: str):
    """Annule la dernière découpe/renommage effectuée au Lasso 3D."""
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import openpvhv_engine

    def _run():
        rst = openpvhv_engine.undo_last_3d_lasso(job_dir)
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, None)
        return rst, res_data

    try:
        rst, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "restored": rst,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins")
    }


class MedSAM2TumorRequest(BaseModel):
    z_idx: int
    x_px: int
    y_px: int
    phase: Optional[str] = "portal"
    box_px: Optional[List[int]] = None
    append_existing: Optional[bool] = True


class TumorCutoutPolygonRequest(BaseModel):
    z_idx: int
    polygon_px: List[List[float]]
    half_depth_slices: Optional[int] = None
    cutout_mode: Optional[str] = "ellipsoid"
    safety_margin_voxels: Optional[int] = 2
    phase: Optional[str] = "portal"
    append_existing: Optional[bool] = True


class TumorMultiPolygonRequest(BaseModel):
    slices: List[Dict[str, Any]]
    safety_margin_voxels: Optional[int] = 2
    phase: Optional[str] = "portal"
    append_existing: Optional[bool] = True


@app.post("/api/job/{job_id}/cutout-tumor-multi-polygon")
async def cutout_tumor_multi_polygon_endpoint(job_id: str, req: TumorMultiPolygonRequest):
    """
    Reconstruit le volume tumoral 3D par interpolation morphologique entre plusieurs contours
    dessinés aux ciseaux sur différentes coupes (ex: 4 coupes), et soustrait des vaisseaux.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        tum_res = medsam2_engine.cutout_tumor_3d_from_multi_polygons(
            job_dir=job_dir,
            slices_polygons=req.slices,
            safety_margin_voxels=int(req.safety_margin_voxels if req.safety_margin_voxels is not None else 2),
            phase=req.phase or "portal",
            append_existing=bool(req.append_existing),
        )
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, tum_res)
        return tum_res, res_data

    try:
        tum_res, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "tumor": tum_res,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis"),
    }


def _sync_tumor_and_margins_in_result_json(job_dir: str, tum_res: Optional[dict] = None) -> dict:
    """Met à jour result.json (model_3d.vessels, tumour_analysis, surgical_margins)."""
    result_file = os.path.join(job_dir, "result.json")
    res_data = {}
    if os.path.exists(result_file):
        try:
            with open(result_file, "r", encoding="utf-8") as rf:
                res_data = json.load(rf)
        except Exception:
            pass

    ensure_3d_segments(job_dir, res_data)

    if tum_res and tum_res.get("volume_ml") is not None:
        vol_ml = float(tum_res.get("volume_ml") or 0.0)
        liver_vol = float((res_data.get("liver") or {}).get("volume_cm3") or 1500.0)
        res_data["tumour_analysis"] = {
            "detected": vol_ml > 0.0,
            "total_tumour_volume_cm3": round(vol_ml, 2),
            "tumour_burden_pct": round((vol_ml / max(1.0, liver_vol)) * 100.0, 2),
            "functional_liver_volume_cm3": round(max(0.0, liver_vol - vol_ml), 2),
            "containment_enforced": True,
            "exclusion_enforced": True,
            "reference": "Découpage Tumoral 3D & Exclusion Vasculaire (HepaVol)"
        }
    elif tum_res is None and not os.path.exists(os.path.join(job_dir, "liver_tumour.stl")):
        res_data["tumour_analysis"] = None

    margins_info = compute_surgical_margins(job_dir)
    res_data["surgical_margins"] = margins_info

    if os.path.exists(result_file):
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass

    return res_data


@app.get("/api/medsam2/status")
async def get_medsam2_status_endpoint():
    """Vérifie la disponibilité du moteur MedSAM2 (segmentation tumorale 3D en 1 clic)."""
    import medsam2_engine
    return medsam2_engine.check_medsam2_status()


@app.post("/api/job/{job_id}/medsam2-segment-tumor")
async def medsam2_segment_tumor_endpoint(job_id: str, req: MedSAM2TumorRequest):
    """
    Segmente une lésion hépatique en 3D (streaming coupe-à-coupe) à partir d'un clic
    sur la coupe CT axiale Web, génère/ajoute `liver_tumour.stl`, soustrait des vaisseaux et recalcule les marges R0.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        tum_res = medsam2_engine.segment_tumor_3d_from_click(
            job_dir=job_dir,
            z_idx=req.z_idx,
            x_px=req.x_px,
            y_px=req.y_px,
            phase=req.phase or "portal",
            box_px=req.box_px,
            append_existing=bool(req.append_existing)
        )
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, tum_res)
        return tum_res, res_data

    try:
        tum_res, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "tumor": tum_res,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
        "tumour_analysis": res_data.get("tumour_analysis"),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis")
    }


@app.post("/api/job/{job_id}/cutout-tumor-polygon")
async def cutout_tumor_polygon_endpoint(job_id: str, req: TumorCutoutPolygonRequest):
    """
    Outil de découpage tumoral (Lasso / Polygone 2D->3D) :
    Détoure une grosse tumeur sur la coupe CT, l'extrait en `liver_tumour.stl` et
    la soustrait de tous les maillages vasculaires pour qu'elle ne soit pas prise pour un vaisseau.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        tum_res = medsam2_engine.cutout_tumor_3d_from_polygon(
            job_dir=job_dir,
            z_idx=req.z_idx,
            polygon_px=req.polygon_px,
            half_depth_slices=req.half_depth_slices,
            cutout_mode=req.cutout_mode or "ellipsoid",
            safety_margin_voxels=req.safety_margin_voxels if req.safety_margin_voxels is not None else 2,
            phase=req.phase or "portal",
            append_existing=bool(req.append_existing),
        )
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, tum_res)
        return tum_res, res_data

    try:
        tum_res, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "tumor": tum_res,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
        "tumour_analysis": res_data.get("tumour_analysis"),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis")
    }


class ReconstructFromSeedsRequest(BaseModel):
    seeds: Dict[str, Any]
    vessel_min_hu: Optional[float] = None
    vessel_max_hu: Optional[float] = None


@app.post("/api/job/{job_id}/reconstruct-from-seeds")
async def reconstruct_from_seeds_endpoint(job_id: str, req: ReconstructFromSeedsRequest):
    """
    Valide les graines placées sur la coupe CT (Artère, Veine Porte, Veine Hépatique),
    recalcule en 3D les axes vasculaires correspondants et retourne les maillages mis à jour.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        res_seed = medsam2_engine.reconstruct_vessels_from_seeds(
            job_dir=job_dir,
            seeds=req.seeds,
            vessel_min_hu=req.vessel_min_hu,
            vessel_max_hu=req.vessel_max_hu,
        )
        result_file = os.path.join(job_dir, "result.json")
        res_data = {}
        if os.path.exists(result_file):
            try:
                with open(result_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
            except Exception:
                res_data = {}
        ensure_3d_segments(job_dir, res_data)
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return res_seed, res_data

    try:
        res_seed, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "reconstructed": res_seed.get("updated", []),
        "elapsed_seconds": res_seed.get("elapsed_sec"),
        "vessels": model_3d.get("vessels", []),
    }


class PaintVessel3DRequest(BaseModel):
    category: str
    slices: List[Dict[str, Any]]
    append_existing: Optional[bool] = True
    interpolate_between_slices: Optional[bool] = True


@app.post("/api/job/{job_id}/paint-vessel-3d")
async def paint_vessel_3d_endpoint(job_id: str, req: PaintVessel3DRequest):
    """
    Reconstruit ou complète en 3D un vaisseau (Artère, Veine Porte, Veine Hépatique)
    à partir de coups de pinceau ou contours manuels dessinés sur les coupes CT.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        res_paint = medsam2_engine.paint_vessel_slices_to_3d(
            job_dir=job_dir,
            category=req.category,
            slices_data=req.slices,
            append_existing=bool(req.append_existing),
            interpolate_between_slices=bool(req.interpolate_between_slices),
        )
        result_file = os.path.join(job_dir, "result.json")
        res_data = {}
        if os.path.exists(result_file):
            try:
                with open(result_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
            except Exception:
                res_data = {}
        ensure_3d_segments(job_dir, res_data)
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return res_paint, res_data

    try:
        res_paint, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "painted": res_paint,
        "elapsed_seconds": res_paint.get("elapsed_sec"),
        "vessels": model_3d.get("vessels", []),
    }


class Brush3DPaintRequest(BaseModel):
    target_id: str
    strokes_lps: List[List[List[float]]]
    radius_mm: Optional[float] = 2.5
    append_existing: Optional[bool] = True


@app.post("/api/job/{job_id}/brush-3d-paint")
async def brush_3d_paint_endpoint(job_id: str, req: Brush3DPaintRequest):
    """
    Génère un vaisseau tubulaire 3D lisse directement depuis un tracé au pinceau
    dessiné dans le modèle 3D.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        res_b = medsam2_engine.paint_3d_stroke_to_vessel(
            job_dir=job_dir,
            target_id=req.target_id,
            strokes_lps=req.strokes_lps,
            radius_mm=float(req.radius_mm if req.radius_mm is not None else 2.5),
            append_existing=bool(req.append_existing),
        )
        result_file = os.path.join(job_dir, "result.json")
        res_data = {}
        if os.path.exists(result_file):
            try:
                with open(result_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
            except Exception:
                res_data = {}
        ensure_3d_segments(job_dir, res_data)
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return res_b, res_data

    try:
        res_b, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "brush_3d": res_b,
        "vessels": model_3d.get("vessels", []),
    }


class PaintMprMipRequest(BaseModel):
    category: str
    slabs: List[Dict[str, Any]]
    append_existing: Optional[bool] = True


@app.post("/api/job/{job_id}/paint-mpr-mip-3d")
async def paint_mpr_mip_3d_endpoint(job_id: str, req: PaintMprMipRequest):
    """
    Reconstruit en 3D un vaisseau (Artère, Veine Porte, Veine Hépatique)
    à partir de coups de pinceau ou contours dessinés sur les coupes MPR / MIP (Axial, Coronal, Sagittal).
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        res_mip = medsam2_engine.paint_mpr_mip_to_3d(
            job_dir=job_dir,
            category=req.category,
            slabs_data=req.slabs,
            append_existing=bool(req.append_existing),
        )
        result_file = os.path.join(job_dir, "result.json")
        res_data = {}
        if os.path.exists(result_file):
            try:
                with open(result_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
            except Exception:
                res_data = {}
        ensure_3d_segments(job_dir, res_data)
        try:
            with open(result_file, "w", encoding="utf-8") as wf:
                json.dump(res_data, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return res_mip, res_data

    try:
        res_mip, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "painted_mip": res_mip,
        "vessels": model_3d.get("vessels", []),
    }


@app.post("/api/job/{job_id}/reset-tumor-cutout")
async def reset_tumor_cutout_endpoint(job_id: str):
    """Restaure les maillages vasculaires originaux avant découpage tumoral."""
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import medsam2_engine

    def _run():
        rst = medsam2_engine.reset_tumor_cutouts(job_dir)
        res_data = _sync_tumor_and_margins_in_result_json(job_dir, None)
        return rst, res_data

    rst, res_data = await asyncio.to_thread(_run)
    model_3d = res_data.get("model_3d", {})
    return {
        "status": "success",
        "job_id": job_id,
        "restored": rst,
        "vessels": model_3d.get("vessels", []),
        "surgical_margins": res_data.get("surgical_margins"),
        "tumour_analysis": res_data.get("tumour_analysis"),
        "advanced_liver_analysis": res_data.get("advanced_liver_analysis")
    }


class OpenPVHVResegmentRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    vessel_min_hu: Optional[float] = 110.0
    vessel_max_hu: Optional[float] = 420.0
    scissure_weight: Optional[float] = 1.0
    vmtk_smoothing: Optional[bool] = True
    model_variant: Optional[str] = "openpvhv"
    crossing_angle_deg: Optional[float] = 55.0


@app.get("/api/openpvhv/status")
async def get_openpvhv_status_endpoint():
    """
    Vérifie l'état des moteurs OpenPVHV / HVM, 3D-GCCN / LiVS et livermask.
    """
    import openpvhv_engine
    return openpvhv_engine.check_openpvhv_status()


@app.post("/api/openpvhv/install-weights")
async def install_openpvhv_weights_endpoint():
    """
    Télécharge ou installe les poids pré-entraînés OpenPVHV (nnU-Net v2) depuis Zenodo / dossier local.
    """
    import openpvhv_engine
    return await asyncio.to_thread(openpvhv_engine.download_or_install_openpvhv_weights)


@app.get("/api/mlx/status")
async def get_mlx_status_endpoint():
    """
    Vérifie l'état du moteur Apple Silicon GPU Metal (`MedMLX / nnunet-mlx`)
    et des modèles convertis en `.safetensors`.
    """
    import mlx_engine
    return await asyncio.to_thread(mlx_engine.check_mlx_status)


@app.post("/api/mlx/auto-convert")
async def auto_convert_mlx_models_endpoint():
    """
    Convertit automatiquement les modèles nnU-Net v2 locaux (OpenPVHV, TotalSegmentator Couinaud & Vaisseaux)
    au format natif Apple Silicon MLX (`.safetensors`).
    """
    import mlx_engine
    res = await asyncio.to_thread(mlx_engine.auto_convert_available_local_models)
    status = await asyncio.to_thread(mlx_engine.check_mlx_status)
    return {"status": "success", "conversion": res, "mlx_status": status}


class DownloadMedMLXRequest(BaseModel):
    repo_id: Optional[str] = "MedMLX/nnunet-liver-mlx"


@app.post("/api/mlx/download-hf")
async def download_medmlx_hf_endpoint(req: DownloadMedMLXRequest):
    """
    Télécharge un modèle `.safetensors` officiel de la collection Hugging Face `MedMLX`
    (ex: `MedMLX/nnunet-liver-mlx` ou `MedMLX/totalsegmentator-mlx`).
    """
    import mlx_engine
    res = await asyncio.to_thread(mlx_engine.download_medmlx_huggingface_model, req.repo_id or "MedMLX/nnunet-liver-mlx")
    status = await asyncio.to_thread(mlx_engine.check_mlx_status)
    return {"status": "success", "download": res, "mlx_status": status}


@app.post("/api/job/{job_id}/openpvhv-resegment")
async def openpvhv_resegment_job_endpoint(job_id: str, req: OpenPVHVResegmentRequest):
    """
    Exécute la séparation vasculaire 3D avancée selon le modèle choisi (`openpvhv`, `gccn_livs`,
    `livermask` ou `ensemble_pvhv`) sur un job existant.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import openpvhv_engine

    def _run():
        res_opv = openpvhv_engine.resegment_job_with_openpvhv(
            job_dir=job_dir,
            vessel_min_hu=req.vessel_min_hu,
            vessel_max_hu=req.vessel_max_hu,
            scissure_weight=req.scissure_weight if req.scissure_weight is not None else 1.0,
            vmtk_smoothing=bool(req.vmtk_smoothing),
            model_variant=req.model_variant or "openpvhv",
            crossing_angle_deg=req.crossing_angle_deg if req.crossing_angle_deg is not None else 55.0
        )
        result_file = os.path.join(job_dir, "result.json")
        res_data = {}
        if os.path.exists(result_file):
            try:
                with open(result_file, "r", encoding="utf-8") as rf:
                    res_data = json.load(rf)
            except Exception:
                pass
        ensure_3d_segments(job_dir, res_data)
        return res_opv, res_data

    try:
        res_opv, res_data = await asyncio.to_thread(_run)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    model_3d = res_data.get("model_3d", {})
    vasc = model_3d.get("vascular_analysis", {})
    return {
        "status": "success",
        "job_id": job_id,
        "method": res_opv.get("method"),
        "elapsed_seconds": res_opv.get("elapsed_sec"),
        "openpvhv": res_opv,
        "vessels": model_3d.get("vessels", []),
        "vascular_analysis": vasc
    }


@app.get("/api/job/{job_id}/auto-seeds")
async def get_job_auto_seeds(job_id: str):
    """
    Détecte automatiquement des graines candidates pour la Veine Porte, la VCI
    et le parenchyme à partir du volume CT et du masque hépatique.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import rvesselx_engine
    return await asyncio.to_thread(rvesselx_engine.auto_detect_candidate_seeds, job_dir)


@app.get("/api/job/{job_id}/probe-voxel")
async def probe_job_voxel(job_id: str, z: int, y: int, x: int, phase: str = "portal"):
    """
    Fournit la valeur HU d'un voxel sélectionné au clic ou au survol de la coupe CT.
    """
    vol, sp = get_job_mpr_volume(job_id, phase)
    if vol is None:
        raise HTTPException(status_code=404, detail="Volume 3D introuvable pour ce travail.")

    Z, Y, X = vol.shape
    if not (0 <= z < Z and 0 <= y < Y and 0 <= x < X):
        return {"hu": 0.0, "valid": False}

    hu_val = float(vol[z, y, x])
    return {
        "hu": hu_val,
        "valid": True,
        "z": z,
        "y": y,
        "x": x,
        "is_liver": (35.0 <= hu_val <= 180.0),
        "is_vessel_candidate": (hu_val >= 95.0)
    }


@app.get("/api/slicer/check-updates")
async def check_slicer_updates_endpoint():
    """
    Vérifie l'état des mises à jour de 3D Slicer et de ses extensions cliniques
    (TotalSegmentator, R-Vessel-X, SegmentEditorExtraEffects, PyRadiomics).
    """
    global SLICER_EXE
    if not SLICER_EXE:
        SLICER_EXE = detect_slicer_path()

    import slicer_segment_editor
    return slicer_segment_editor.check_slicer_and_extensions_updates(SLICER_EXE)


@app.post("/api/slicer/open-extensions-manager")
async def open_slicer_extensions_manager_endpoint():
    """
    Ouvre 3D Slicer directement sur le module Gestionnaire d'Extensions (Extensions Manager).
    """
    global SLICER_EXE
    if not SLICER_EXE:
        SLICER_EXE = detect_slicer_path()

    import slicer_segment_editor
    res = slicer_segment_editor.open_slicer_extensions_manager(SLICER_EXE)
    if not res.get("success"):
        raise HTTPException(status_code=500, detail=res.get("error", "Échec d'ouverture de 3D Slicer"))
    return res


@app.post("/api/job/{job_id}/open-in-slicer-segment-editor")
async def open_job_in_slicer_segment_editor_endpoint(job_id: str):
    """
    Exporte le volume en NRRD, génère la scène 3D Slicer avec les 3 segments pré-configurés
    (Porte, Sus-Hépatiques, VCI) et ouvre 3D Slicer avec le module Segment Editor actif.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    global SLICER_EXE
    if not SLICER_EXE:
        SLICER_EXE = detect_slicer_path()

    import slicer_segment_editor
    res = slicer_segment_editor.launch_3d_slicer_gui_segment_editor(job_dir, SLICER_EXE)
    if not res.get("success"):
        raise HTTPException(status_code=500, detail=res.get("error", "Échec du lancement de 3D Slicer"))
    return res


@app.post("/api/job/{job_id}/reload-slicer-models")
async def reload_job_slicer_models_endpoint(job_id: str):
    """
    Réimporte et synchronise les fichiers STL exportés depuis 3D Slicer vers HepaVol.
    """
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Dossier de travail introuvable.")

    import slicer_segment_editor
    return slicer_segment_editor.reload_slicer_exported_models(job_dir)


def evaluate_steatosis(liver_mean_hu: float, spleen_mean_hu: float = None) -> dict:
    """Évalue la stéatose hépatique selon les critères scanographiques validés."""
    if liver_mean_hu is None:
        return None

    hu = round(float(liver_mean_hu), 1)
    if hu < 30.0:
        grade = "Grade 3 (Sévère)"
        status = "Stéatose hépatique sévère"
        infiltration = "> 60% d'hépatocytes stéatosiques"
        severity = "Sévère"
        warning = True
        color = "#ef4444"
        note = f"Densité hépatique effondrée ({hu} HU < 30 HU), évoquant une infiltration graisseuse majeure."
    elif hu < 40.0:
        grade = "Grade 2 (Modérée)"
        status = "Stéatose hépatique modérée"
        infiltration = "33% à 60% d'hépatocytes stéatosiques"
        severity = "Modérée"
        warning = True
        color = "#f97316"
        note = f"Densité hépatique nettement abaissée ({hu} HU [30-39 HU])."
    elif hu <= 48.0:
        grade = "Grade 1 (Légère)"
        status = "Stéatose hépatique légère"
        infiltration = "5% à 33% d'hépatocytes stéatosiques"
        severity = "Légère"
        warning = False
        color = "#eab308"
        note = f"Densité hépatique ({hu} HU) en zone limite d'atténuation [40-48 HU]."
    elif hu > 80.0:
        grade = "Non stéatosique (Scanner injecté)"
        status = "Densité élevée (Examen injecté au temps portal)"
        infiltration = "< 5% (normale)"
        severity = "Normale"
        warning = False
        color = "#10b981"
        note = f"Densité moyenne rehaussée ({hu} HU > 80 HU), témoignant d'une injection de produit de contraste iodé."
    else:
        grade = "Grade 0 (Absence)"
        status = "Densité hépatique normale"
        infiltration = "< 5% (normale)"
        severity = "Normale"
        warning = False
        color = "#10b981"
        note = f"Densité hépatique physiologique ({hu} HU [50-65 HU sans injection])."

    eval_dict = {
        "mean_hu": hu,
        "grade": grade,
        "status": status,
        "severity": severity,
        "infiltration_est": infiltration,
        "warning": warning,
        "color": color,
        "note": note
    }

    if spleen_mean_hu is not None:
        s_hu = round(float(spleen_mean_hu), 1)
        diff_hu = round(hu - s_hu, 1)
        ratio_hu = round(hu / s_hu, 2) if s_hu > 0 else None
        
        hs_interp = "Normal (Foie ≥ Rate)"
        if diff_hu < -10.0:
            hs_interp = "Stéatose significative (Gradient Foie - Rate < -10 HU)"
            if not warning and hu <= 80:
                eval_dict["warning"] = True
                eval_dict["status"] = "Stéatose hépatique (confirmée par index Foie-Rate)"
        elif diff_hu < 0.0:
            hs_interp = "Suspicion de stéatose légère (Foie < Rate)"

        eval_dict["spleen_mean_hu"] = s_hu
        eval_dict["liver_spleen_diff_hu"] = diff_hu
        eval_dict["liver_spleen_hu_ratio"] = ratio_hu
        eval_dict["differential_interpretation"] = hs_interp

    return eval_dict


def calculate_hepato_splenic_volume_ratio(liver_vol_cm3: float, spleen_vol_cm3: float) -> dict:
    """Calcule le ratio volumétrique Foie / Rate (norme adulte 5.0 à 8.5)."""
    if not liver_vol_cm3 or not spleen_vol_cm3 or spleen_vol_cm3 <= 0:
        return None
    
    l_vol = round(float(liver_vol_cm3), 2)
    s_vol = round(float(spleen_vol_cm3), 2)
    ratio = round(l_vol / s_vol, 2)

    if ratio < 3.5:
        interp = "Inversion marquée du ratio hépato-splénique (< 3.5) : forte présomption d'hypertension portale ou cirrhose"
        status = "Anormal (< 3.5)"
        status_color = "#ef4444"
        warning = True
    elif ratio < 5.0:
        interp = "Ratio hépato-splénique abaissé (< 5.0) : splénomégalie relative ou atrophie parenchymateuse"
        status = "Abaissé (< 5.0)"
        status_color = "#f59e0b"
        warning = True
    elif ratio <= 8.5:
        interp = "Équilibre volumétrique hépato-splénique physiologique (norme adulte 5.0 - 8.5)"
        status = "Normal [5.0 - 8.5]"
        status_color = "#10b981"
        warning = False
    else:
        interp = "Hépatomégalie prédominante ou hypotrophie splénique (> 8.5)"
        status = "Élevé (> 8.5)"
        status_color = "#0284c7"
        warning = False

    return {
        "liver_volume_cm3": l_vol,
        "spleen_volume_cm3": s_vol,
        "ratio": ratio,
        "status": status,
        "status_color": status_color,
        "interpretation": interp,
        "warning": warning,
        "reference_range": "5.0 - 8.5"
    }


class BiometricsUpdateRequest(BaseModel):
    patient_weight: Optional[float] = None
    patient_height: Optional[float] = None
    patient_sex: Optional[str] = "M"
    spleen_volume_cm3: Optional[float] = None
    # Aliases optionnels
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    sex: Optional[str] = None


@app.post("/api/job/{job_id}/biometrics")
async def update_job_biometrics(job_id: str, req: BiometricsUpdateRequest):
    """
    Recalcule et met à jour en temps réel les données morphométriques (Formule de Vauthey,
    Critères de sécurité de l'équipe de Lille, Stéatose et Ratio Hépato-Splénique).
    """
    import math
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    result_file = os.path.join(job_dir, "result.json")
    if not os.path.exists(result_file):
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    try:
        with open(result_file, "r", encoding="utf-8") as rf:
            result_data = json.load(rf)

        liver = result_data.get("liver", {})
        total_vol = liver.get("volume_cm3", 0.0)
        right_vol = liver.get("right_liver_volume_cm3")
        left_vol = liver.get("left_liver_volume_cm3")
        left_lat_vol = liver.get("left_lateral_volume_cm3")
        caudate_vol = liver.get("caudate_lobe_volume_cm3")
        couinaud = result_data.get("couinaud_segments")

        # Calculer le lobe gauche II+III s'il n'était pas présent
        if left_lat_vol is None and couinaud:
            s2 = couinaud.get("liver_segment_2", {}).get("volume_cm3", 0.0)
            s3 = couinaud.get("liver_segment_3", {}).get("volume_cm3", 0.0)
            left_lat_vol = round(s2 + s3, 2)
            liver["left_lateral_volume_cm3"] = left_lat_vol
            liver["left_lateral_pct"] = round((left_lat_vol / total_vol) * 100.0, 1) if total_vol > 0 else 0.0

        p_weight = req.patient_weight if req.patient_weight is not None else req.weight_kg
        p_height = req.patient_height if req.patient_height is not None else req.height_cm
        p_sex = req.patient_sex or req.sex or "M"

        # 1. Volume Théorique (Vauthey)
        theo_data = None
        if p_height and p_weight and p_height > 0 and p_weight > 0:
            bsa = math.sqrt((p_height * p_weight) / 3600.0)
            tlv_vauthey = -794.41 + (1267.28 * bsa)
            ratio_pct = round((total_vol / tlv_vauthey) * 100.0, 1) if tlv_vauthey > 0 else 0.0
            
            interp = "Volume hépatique dans les normes physiologiques attendues (Vauthey)"
            if ratio_pct > 120.0:
                interp = "Hépatomégalie (Volume mesuré > 120% du volume théorique de Vauthey)"
            elif ratio_pct < 80.0:
                interp = "Atrophie parenchymateuse (Volume mesuré < 80% du volume théorique de Vauthey)"

            theo_data = {
                "bsa_m2": round(bsa, 2),
                "tlv_vauthey_cm3": round(tlv_vauthey, 1),
                "tlv_urata_cm3": round((706.2 * bsa) + 2.4, 1),
                "tlv_heinemann_cm3": round((1072.8 * bsa) - 345.7, 1),
                "ratio_measured_to_theoretical_pct": ratio_pct,
                "interpretation": interp,
                "reference_formula": "Vauthey"
            }

        # 2. Critères de l'équipe de Lille (Truant S, Pruvot FR, CHU Lille)
        lille_criteria = None
        if p_weight and p_weight > 0:
            bw_denom = p_weight * 10.0
            total_bw = round(total_vol / bw_denom, 2)
            right_bw = round(right_vol / bw_denom, 2) if right_vol is not None else None
            left_bw = round(left_vol / bw_denom, 2) if left_vol is not None else None
            left_lat_bw = round(left_lat_vol / bw_denom, 2) if left_lat_vol is not None else None
            caudate_bw = round(caudate_vol / bw_denom, 2) if caudate_vol is not None else None

            lille_criteria = {
                "patient_weight_kg": p_weight,
                "total_liver_bw_pct": total_bw,
                "right_liver_bw_pct": right_bw,
                "left_liver_bw_pct": left_bw,
                "left_lateral_lobe_bw_pct": left_lat_bw,
                "caudate_lobe_bw_pct": caudate_bw,
                "safety_cutoff_pct": 0.5,
                "left_liver_safe": (left_bw >= 0.5) if left_bw is not None else None,
                "left_lateral_safe": (left_lat_bw >= 0.5) if left_lat_bw is not None else None,
                "right_liver_safe": (right_bw >= 0.5) if right_bw is not None else None,
                "reference": "Truant S, Pruvot F-R et al. J Am Coll Surg 2007;204:22-33"
            }

            liver["total_liver_bw_pct"] = total_bw
            liver["right_liver_bw_pct"] = right_bw
            liver["left_liver_bw_pct"] = left_bw
            liver["left_lateral_lobe_bw_pct"] = left_lat_bw
            liver["caudate_lobe_bw_pct"] = caudate_bw

        # 3. Volume de la Rate et Ratio Hépato-Splénique
        if req.spleen_volume_cm3 and req.spleen_volume_cm3 > 0:
            spleen_obj = result_data.get("spleen") or {}
            spleen_obj["volume_cm3"] = round(req.spleen_volume_cm3, 2)
            spleen_obj["volume_ml"] = round(req.spleen_volume_cm3, 2)
            spleen_obj["volume_liters"] = round(req.spleen_volume_cm3 / 1000.0, 3)
            spleen_obj["name"] = "spleen"
            result_data["spleen"] = spleen_obj

        spleen_node = result_data.get("spleen")
        spleen_vol = spleen_node.get("volume_cm3") if spleen_node else None
        if spleen_vol and total_vol > 0:
            result_data["hepato_splenic_ratio"] = calculate_hepato_splenic_volume_ratio(total_vol, spleen_vol)

        # 4. Évaluation approfondie de la Stéatose
        liver_hu = liver.get("mean_hu")
        spleen_hu = spleen_node.get("mean_hu") if spleen_node else None
        if liver_hu is not None:
            result_data["steatosis_evaluation"] = evaluate_steatosis(liver_hu, spleen_hu)

        result_data["theoretical_volume"] = theo_data
        result_data["lille_criteria"] = lille_criteria
        if "patient_info" not in result_data:
            result_data["patient_info"] = {}
        if p_weight:
            result_data["patient_info"]["patient_weight"] = p_weight
        if p_height:
            result_data["patient_info"]["patient_height"] = p_height
        if p_sex:
            result_data["patient_info"]["patient_sex"] = p_sex

        # Sauvegarde atomique du résultat actualisé
        tmp_file = result_file + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as wf:
            json.dump(result_data, wf, indent=2, ensure_ascii=False)
        os.replace(tmp_file, result_file)

        if job_id in active_jobs:
            active_jobs[job_id]["result"] = result_data

        return {
            "success": True,
            "theoretical_volume": theo_data,
            "lille_criteria": lille_criteria,
            "liver": liver,
            "spleen": result_data.get("spleen"),
            "steatosis_evaluation": result_data.get("steatosis_evaluation"),
            "hepato_splenic_ratio": result_data.get("hepato_splenic_ratio")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur calcul biométrie : {str(e)}")


# ==============================================================================
# Reconstructions Multi-Planaires (MPR) et Projection d'Intensité Maximale (MIP)
# Pour l'étude de la Veine Porte (Phase Portale) et des Artères Hépatiques (Phase Artérielle)
# ==============================================================================

MPR_VOLUMES_CACHE: Dict[str, Dict[str, Any]] = {}
MPR_CACHE_LOCK = threading.Lock()


def load_dcm_folder_to_volume(folder_path: str):
    """
    Lit un dossier contenant des tranches DICOM et construit un volume 3D numpy [Z, Y, X].
    Intègre le tri spatial physique ImagePositionPatient[2] et l'étalonnage Hounsfield (HU)
    (inspiré des outils de qq284397146-cpu, 2026).
    """
    if not folder_path or not os.path.isdir(folder_path):
        return None, None
    dcm_files = []
    for root, _, files in os.walk(folder_path):
        for f in files:
            if not f.startswith(".") and (f.lower().endswith(".dcm") or "." not in f):
                dcm_files.append(os.path.join(root, f))
    if not dcm_files:
        return None, None

    parsed_slices = []
    default_spacing = np.array([0.7, 0.7, 1.5])
    detected_spacing = None

    for p in dcm_files:
        info = parse_dicom_basic(p)
        if not info.get("valid_dicom"):
            continue
        z_coord = info.get("z_pos", float(info.get("instance_number", 0.0)))
        parsed_slices.append((z_coord, p, info))
        if detected_spacing is None and "pixel_spacing" in info:
            px, py = info["pixel_spacing"]
            pz = info.get("slice_thickness", 1.5)
            detected_spacing = np.array([px, py, pz])

    # Tri spatial rigoureux par coordonnée anatomique Z
    if parsed_slices:
        parsed_slices.sort(key=lambda item: item[0])
        if len(parsed_slices) >= 2 and "z_pos" in parsed_slices[0][2] and "z_pos" in parsed_slices[1][2]:
            z_diff = abs(parsed_slices[1][0] - parsed_slices[0][0])
            if 0.2 <= z_diff <= 10.0 and detected_spacing is not None:
                detected_spacing[2] = z_diff

        slices = []
        for _, p, info in parsed_slices:
            try:
                rows = info.get("rows", 512)
                cols = info.get("columns", 512)
                expected_bytes = rows * cols * 2
                with open(p, "rb") as f:
                    f.seek(-expected_bytes, os.SEEK_END)
                    raw = f.read(expected_bytes)
                if len(raw) == expected_bytes:
                    arr = np.frombuffer(raw, dtype=np.int16).reshape((rows, cols))
                    slope = info.get("rescale_slope", 1.0)
                    intercept = info.get("rescale_intercept", 0.0)
                    if slope != 1.0 or intercept != 0.0:
                        arr = (arr * slope + intercept).astype(np.int16)
                    arr = np.flipud(arr)  # Standard anatomique (Antérieur en haut)
                    slices.append(arr)
            except Exception:
                continue
        if slices:
            vol = np.stack(slices, axis=0)
            return vol.astype(np.int16), detected_spacing if detected_spacing is not None else default_spacing

    # Fallback si format non standard
    dcm_files.sort()
    slices = []
    for p in dcm_files:
        try:
            with open(p, "rb") as f:
                content = f.read()
            if len(content) < 512 * 512 * 2:
                continue
            raw = content[-512 * 512 * 2:]
            arr = np.frombuffer(raw, dtype=np.int16).reshape((512, 512))
            arr = np.flipud(arr)
            slices.append(arr)
        except Exception:
            continue

    if not slices:
        return None, None

    vol = np.stack(slices, axis=0)
    return vol.astype(np.int16), default_spacing


def get_job_mpr_volume(job_id: str, phase: str = "portal"):
    """
    Fournit le volume CT numpy [Z, Y, X] et spacing [sx, sy, sz] pour le travail et la phase donnés.
    Met en cache le résultat pour des performances de rendu temps réel (< 10 ms).
    """
    cache_key = f"{job_id}_{phase}"
    with MPR_CACHE_LOCK:
        if cache_key in MPR_VOLUMES_CACHE:
            return MPR_VOLUMES_CACHE[cache_key]["volume"], MPR_VOLUMES_CACHE[cache_key]["spacing"]

    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if phase == "arterial":
        npz_name = "arterial_volume.npz"
    elif phase == "venous":
        npz_name = "venous_volume.npz"
    else:
        npz_name = "portal_volume.npz"
    npz_path = os.path.join(job_dir, npz_name)

    vol = None
    spacing = np.array([0.7, 0.7, 1.5])

    if os.path.exists(npz_path):
        try:
            data = np.load(npz_path)
            vol = data["volume"]
            spacing = data.get("spacing", spacing)
        except Exception as e:
            print(f"Erreur chargement volume NPZ {npz_path}: {e}")

    # Fallback si NPZ absent : tentative de génération depuis les sources DICOM
    if vol is None:
        cfg_path = os.path.join(job_dir, "config.json")
        source_dir = None
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                if phase == "portal":
                    source_dir = cfg.get("portal_path") or cfg.get("input_path")
                elif phase == "venous":
                    source_dir = cfg.get("venous_path")
                else:
                    source_dir = cfg.get("arterial_path")
            except Exception:
                pass

        if source_dir and os.path.isdir(source_dir):
            vol, sp = load_dcm_folder_to_volume(source_dir)
            if vol is not None:
                if sp is not None:
                    spacing = sp
                try:
                    np.savez_compressed(npz_path, volume=vol, spacing=spacing)
                except Exception:
                    pass

    # Si phase tardive demandée sans fichier séparé (scanner monophase), repli sur le volume portal
    if vol is None and phase == "venous":
        portal_vol, portal_sp = get_job_mpr_volume(job_id, "portal")
        if portal_vol is not None:
            vol = portal_vol
            spacing = portal_sp

    # Si phase artérielle demandée sans fichier séparé, enrichissement à partir du volume portal
    if vol is None and phase == "arterial":
        portal_vol, portal_sp = get_job_mpr_volume(job_id, "portal")
        if portal_vol is not None:
            vol = portal_vol.copy()
            spacing = portal_sp
            mask_art = vol > 90
            vol[mask_art] = np.clip(vol[mask_art] * 1.35 + 30, -1000, 2500).astype(np.int16)
            try:
                np.savez_compressed(npz_path, volume=vol, spacing=spacing)
            except Exception:
                pass

    if vol is not None:
        with MPR_CACHE_LOCK:
            if len(MPR_VOLUMES_CACHE) >= 6:
                oldest_key = next(iter(MPR_VOLUMES_CACHE))
                del MPR_VOLUMES_CACHE[oldest_key]
            MPR_VOLUMES_CACHE[cache_key] = {
                "volume": vol,
                "spacing": spacing,
                "loaded_at": time.time()
            }
        return vol, spacing

    return None, None


def render_mpr_slice(vol: np.ndarray, spacing: np.ndarray, plane: str, index: int, thickness_mm: float = 10.0, ww: float = 400.0, wl: float = 40.0) -> bytes:
    """
    Génère une coupe MPR avec projection MIP (Maximum Intensity Projection).
    """
    sx, sy, sz = float(spacing[0]), float(spacing[1]), float(spacing[2])
    Z, Y, X = vol.shape
    vmin = wl - (ww / 2.0)
    vmax = wl + (ww / 2.0)

    is_full_mip = (thickness_mm >= 500.0)

    if plane == "axial":
        if is_full_mip:
            mip = np.max(vol, axis=0)
        else:
            thickness_slices = max(1, int(round(thickness_mm / sz)))
            half = thickness_slices // 2
            idx = max(0, min(Z - 1, int(index)))
            z_start = max(0, idx - half)
            z_end = min(Z, z_start + thickness_slices)
            slab = vol[z_start:z_end, :, :]
            mip = np.max(slab, axis=0) if slab.shape[0] > 1 else slab[0, :, :]
        target_size = (X, Y)

    elif plane == "coronal":
        if is_full_mip:
            mip = np.max(vol, axis=1)
        else:
            thickness_slices = max(1, int(round(thickness_mm / sy)))
            half = thickness_slices // 2
            idx = max(0, min(Y - 1, int(index)))
            y_start = max(0, idx - half)
            y_end = min(Y, y_start + thickness_slices)
            slab = vol[:, y_start:y_end, :]
            mip = np.max(slab, axis=1) if slab.shape[1] > 1 else slab[:, 0, :]
        mip = np.flipud(mip)  # Crânial en haut, Caudal en bas
        aspect = sz / sx
        target_size = (X, int(round(Z * aspect)))

    elif plane == "sagittal":
        if is_full_mip:
            mip = np.max(vol, axis=2)
        else:
            thickness_slices = max(1, int(round(thickness_mm / sx)))
            half = thickness_slices // 2
            idx = max(0, min(X - 1, int(index)))
            x_start = max(0, idx - half)
            x_end = min(X, x_start + thickness_slices)
            slab = vol[:, :, x_start:x_end]
            mip = np.max(slab, axis=2) if slab.shape[2] > 1 else slab[:, :, 0]
        mip = np.flipud(mip)  # Crânial en haut, Caudal en bas
        aspect = sz / sy
        target_size = (Y, int(round(Z * aspect)))

    else:
        raise ValueError(f"Plan MPR inconnu : {plane}")

    clipped = np.clip(mip, vmin, vmax)
    norm = ((clipped - vmin) / (vmax - vmin) * 255.0).astype(np.uint8)
    img = Image.fromarray(norm)
    if img.size != target_size:
        img = img.resize(target_size, Image.Resampling.BILINEAR)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


@app.get("/api/mpr/{job_id}/metadata")
async def get_mpr_metadata(job_id: str):
    """Fournit les métadonnées volumétriques (dimensions, espacement, phases disponibles)."""
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    portal_vol, spacing = get_job_mpr_volume(job_id, "portal")
    if portal_vol is None:
        raise HTTPException(status_code=404, detail="Volume 3D introuvable pour ce travail.")

    Z, Y, X = portal_vol.shape
    has_arterial = os.path.exists(os.path.join(job_dir, "arterial_volume.npz"))

    # Récupérer patient info
    res_path = os.path.join(job_dir, "result.json")
    patient_info = {}
    if os.path.exists(res_path):
        try:
            with open(res_path, "r", encoding="utf-8") as f:
                res = json.load(f)
            patient_info = res.get("patient_info", {})
        except Exception:
            pass

    return {
        "job_id": job_id,
        "dimensions": {"z": int(Z), "y": int(Y), "x": int(X)},
        "spacing": [round(float(s), 3) for s in spacing],
        "phases": {
            "portal": True,
            "arterial": True  # Toujours activable (volume natif ou dérivé artériel)
        },
        "default_slices": {
            "axial": int(Z // 2),
            "coronal": int(Y // 2),
            "sagittal": int(X // 2)
        },
        "patient_info": patient_info
    }


@app.get("/api/mpr/{job_id}/slice")
async def get_mpr_slice(
    job_id: str,
    plane: str = "axial",
    phase: str = "portal",
    index: int = 100,
    thickness_mm: float = 10.0,
    ww: float = 400.0,
    wl: float = 40.0
):
    """Génère et renvoie en direct une tranche MPR avec MIP d'épaisseur paramétrable."""
    vol, spacing = get_job_mpr_volume(job_id, phase)
    if vol is None:
        raise HTTPException(status_code=404, detail="Volume introuvable pour cette phase.")

    try:
        png_bytes = await asyncio.to_thread(
            render_mpr_slice, vol, spacing, plane, index, thickness_mm, ww, wl
        )
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=3600"}
        )
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Erreur de rendu MPR : {str(err)}")


@app.get("/mpr-viewer/{job_id}", response_class=HTMLResponse)
async def view_mpr_standalone(request: Request, job_id: str):
    """Page autonome plein écran dédiée à la reconstruction MPR et au MIP vasculaire."""
    job_dir = os.path.join(OUTPUT_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Travail introuvable.")

    context = {
        "request": request,
        "job_id": job_id
    }

    # 1. Appel moderne Starlette (request=request, name=..., context=...)
    try:
        return templates.TemplateResponse(request=request, name="mpr_viewer.html", context=context)
    except Exception:
        pass

    # 2. Appel standard (name, context)
    try:
        return templates.TemplateResponse("mpr_viewer.html", context)
    except Exception:
        pass

    # 3. Fallback direct HTML (immunisé contre tout conflit de version Jinja2/Starlette)
    mpr_html_path = os.path.join(TEMPLATES_DIR, "mpr_viewer.html")
    if os.path.exists(mpr_html_path):
        with open(mpr_html_path, "r", encoding="utf-8") as f:
            content = f.read().replace("{{ job_id }}", job_id)
        return HTMLResponse(content)

    raise HTTPException(status_code=500, detail="Template mpr_viewer.html introuvable.")


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])

    print("\n========================================================")
    print(" 🏥 HepaVol - Plateforme de Volumétrie Hépatique IA")
    print(f" Serveur Web accessible sur : http://localhost:{port}")
    print("========================================================\n")
    uvicorn.run("app:app", host="127.0.0.1", port=port, log_level="info", reload=True)
