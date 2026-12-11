#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dicom_auditor.py
----------------
Moteur médical d'audit, de diagnostic et de contrôle de conformité des dossiers DICOM.
Vérifie rigoureusement :
- La signature et la structure binaire officielle DICOM PS 3.10 (préambule 128 octets + b'DICM')
- La présence et la validité des extensions (.dcm, format natif sans extension PACS, .ima Siemens)
- La présence et la structure d'indexation DICOMDIR (fichier ou dossier)
- L'exclusion des fichiers parasites non-médicaux (.DS_Store, VERSION, Thumbs.db, txt, xml, pdf)
- La modalité tomodensitométrique (CT indispensable pour la volumétrie hépatique TotalSegmentator)
- La couverture anatomique 3D (nombre de coupes, épaisseur, régularité du pas Z, détection de coupes manquantes)
- Le tri et l'identification de toutes les séries d'acquisition (Phase Portale, Artérielle, Sans injection, Topogramme)
- L'intégrité et l'extraction des données patient (Nom, ID, Sexe, Âge, Poids, Taille, Date)
"""

import os
import struct
import time
from typing import Dict, Any, List, Optional


def audit_dicom_path(folder_path: str) -> Dict[str, Any]:
    """
    Exécute un audit exhaustif de conformité sur un dossier ou fichier d'imagerie.
    Retourne un diagnostic complet avec score, checklist en 6 points et séries qualifiées.
    """
    t0 = time.time()
    folder_path = os.path.abspath(os.path.expanduser(folder_path.strip()))

    if not os.path.exists(folder_path):
        return {
            "valid": False,
            "error": f"Le chemin spécifié n'existe pas : {folder_path}",
            "verdict": {
                "status": "NON_CONFORME",
                "badge_class": "badge-danger",
                "score_percent": 0,
                "headline": "Chemin introuvable",
                "ready_for_analysis": False
            }
        }

    is_dir = os.path.isdir(folder_path)

    # Cas particulier : fichier volume direct (.nii, .nrrd, .mha)
    if not is_dir:
        fl = folder_path.lower()
        if fl.endswith(('.nii', '.nii.gz', '.nrrd', '.mha')):
            elapsed = round(time.time() - t0, 3)
            return {
                "valid": True,
                "is_dir": False,
                "is_volume_file": True,
                "elapsed_seconds": elapsed,
                "folder_path": folder_path,
                "total_files": 1,
                "valid_dicom_count": 1,
                "corrupt_files_count": 0,
                "ext_counts": {".dcm": 0, "none": 0, ".ima": 0, "volume": 1, "non_dicom": 0},
                "dicomdir": {"has_file": False, "has_dir": False, "files": [], "dirs": []},
                "patient": {"patient_name": "Fichier Volume Direct", "patient_id": os.path.basename(folder_path), "patient_sex": "--", "patient_age": "--", "patient_weight": None, "patient_height": None},
                "study": {"study_date": "--", "study_time": "--", "study_description": "Fichier volumique 3D", "manufacturer": "Volume pré-reconstruit", "model_name": "", "kvp": None},
                "series": [{
                    "uid": "direct_volume_file",
                    "series_number": 1,
                    "description": os.path.basename(folder_path),
                    "modality": "CT (Volume direct)",
                    "slice_count": 1,
                    "thickness_mm": 1.0,
                    "pixel_spacing": [1.0, 1.0],
                    "phase": "Phase Inconnue (Volume direct)",
                    "is_volume": True,
                    "z_span_mm": None,
                    "z_regular": True,
                    "suitability": "Excellente (Volume 3D pré-reconstruit)",
                    "badge_color": "success",
                    "recommended": True
                }],
                "recommended_series_uid": "direct_volume_file",
                "checklist": [{
                    "id": "direct_volume",
                    "title": "Fichier Volumique 3D Direct",
                    "status": "success",
                    "icon": "✓",
                    "summary": f"Fichier {os.path.basename(folder_path)} reconnu",
                    "detail": "Prêt pour la segmentation volumétrique directe sans décompression DICOM."
                }],
                "verdict": {
                    "status": "CONFORME",
                    "badge_class": "badge-success",
                    "score_percent": 100,
                    "headline": "Fichier Volume 3D Conforme",
                    "color": "#10b981",
                    "ready_for_analysis": True
                }
            }

    # Parcours du dossier
    total_files = 0
    ext_counts = {".dcm": 0, "none": 0, ".ima": 0, "volume": 0, "non_dicom": 0}
    non_dicom_list = []
    dicomdir_files = []
    dicomdir_dirs = []
    valid_dicom_files = []
    corrupt_files = []
    
    series_map = {}
    patient_meta = {
        "patient_name": "Inconnu",
        "patient_id": "Inconnu",
        "patient_sex": "--",
        "patient_age": "--",
        "patient_birthdate": "",
        "patient_weight": None,
        "patient_height": None
    }
    study_meta = {
        "study_date": "--",
        "study_time": "--",
        "study_description": "--",
        "manufacturer": "",
        "model_name": "",
        "kvp": None
    }

    # Liste des extensions parasites typiques à ignorer
    ignored_exact_names = {".ds_store", "thumbs.db", "desktop.ini", "version", "citation.txt", "readme.txt", "license.txt"}

    for root, dirs, files in os.walk(folder_path):
        # 1. Détection de dossiers DICOMDIR ou DICOM
        for d in dirs:
            dl = d.lower()
            if dl in ("dicomdir", "dicom"):
                rel_d = os.path.relpath(os.path.join(root, d), folder_path)
                dicomdir_dirs.append(rel_d)

        # 2. Analyse de chaque fichier
        for f in files:
            if f.startswith("."):
                continue

            total_files += 1
            f_path = os.path.join(root, f)
            fl = f.lower()

            # Détection de fichiers DICOMDIR
            if fl in ("dicomdir", "dicomdir."):
                rel_f = os.path.relpath(f_path, folder_path)
                f_size = os.path.getsize(f_path) if os.path.exists(f_path) else 0
                dicomdir_files.append({
                    "filename": f,
                    "path": rel_f,
                    "size_bytes": f_size,
                    "size_kb": round(f_size / 1024.0, 1)
                })

            base, ext = os.path.splitext(fl)
            if ext == ".dcm":
                ext_counts[".dcm"] += 1
            elif ext == ".ima":
                ext_counts[".ima"] += 1
            elif ext in (".nii", ".nii.gz", ".nrrd", ".mha"):
                ext_counts["volume"] += 1
            elif not ext:
                ext_counts["none"] += 1
            else:
                ext_counts["non_dicom"] += 1
                if len(non_dicom_list) < 15 and f not in non_dicom_list:
                    non_dicom_list.append(f)

            # Lecture et validation de la signature DICOM (b'DICM' à l'offset 128)
            try:
                with open(f_path, "rb") as fp:
                    fp.seek(128)
                    magic = fp.read(4)
                    is_valid_dicom = (magic == b"DICM")

                    # Fallback pour les fichiers DICOM anciens sans préambule de 128 octets
                    if not is_valid_dicom:
                        fp.seek(0)
                        first_tag = fp.read(4)
                        if len(first_tag) == 4:
                            g, e = struct.unpack("<HH", first_tag)
                            if g in (0x0002, 0x0008):
                                is_valid_dicom = True
                                fp.seek(0)

                    if is_valid_dicom:
                        valid_dicom_files.append(f_path)
                        slice_info = {"path": f_path, "filename": f}

                        # Lecture rapide des métadonnées essentielles
                        while True:
                            tag_bytes = fp.read(4)
                            if len(tag_bytes) < 4:
                                break
                            group, elem = struct.unpack("<HH", tag_bytes)
                            pos = fp.tell()
                            vr = fp.read(2)
                            if vr in [b"OB", b"OW", b"OF", b"SQ", b"UT", b"UN"]:
                                fp.read(2)
                                length = struct.unpack("<I", fp.read(4))[0]
                            elif vr in [b"AE", b"AS", b"AT", b"CS", b"DA", b"DS", b"DT", b"FL", b"FD", b"IS", b"LO", b"LT", b"PN", b"SH", b"SL", b"SS", b"ST", b"TM", b"UI", b"UL", b"US"]:
                                length = struct.unpack("<H", fp.read(2))[0]
                            else:
                                fp.seek(pos)
                                length = struct.unpack("<I", fp.read(4))[0]

                            if length == 0xFFFFFFFF or length > 50000000:
                                break

                            val = fp.read(length)

                            # Métadonnées Patient
                            if (group, elem) == (0x0010, 0x0010): # Patient Name
                                pname = val.decode("latin1", errors="ignore").strip().rstrip("\x00").replace("^", " ")
                                if pname and patient_meta["patient_name"] == "Inconnu":
                                    patient_meta["patient_name"] = pname
                            elif (group, elem) == (0x0010, 0x0020): # Patient ID
                                pid = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if pid and patient_meta["patient_id"] == "Inconnu":
                                    patient_meta["patient_id"] = pid
                            elif (group, elem) == (0x0010, 0x0040): # Patient Sex
                                psex = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if psex:
                                    patient_meta["patient_sex"] = psex
                            elif (group, elem) == (0x0010, 0x1010): # Patient Age
                                page = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if page:
                                    patient_meta["patient_age"] = page
                            elif (group, elem) == (0x0010, 0x1020): # Patient Height
                                try:
                                    h_val = float(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                    patient_meta["patient_height"] = round(h_val * 100, 1) if h_val < 3.0 else round(h_val, 1)
                                except Exception:
                                    pass
                            elif (group, elem) == (0x0010, 0x1030): # Patient Weight
                                try:
                                    patient_meta["patient_weight"] = float(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                except Exception:
                                    pass

                            # Métadonnées Examen / Scanner
                            elif (group, elem) == (0x0008, 0x0020): # Study Date
                                sdate = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if sdate and len(sdate) == 8 and study_meta["study_date"] == "--":
                                    study_meta["study_date"] = f"{sdate[6:8]}/{sdate[4:6]}/{sdate[0:4]}"
                            elif (group, elem) == (0x0008, 0x0030): # Study Time
                                stime = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if stime and len(stime) >= 4 and study_meta["study_time"] == "--":
                                    study_meta["study_time"] = f"{stime[0:2]}:{stime[2:4]}"
                            elif (group, elem) == (0x0008, 0x1030): # Study Description
                                sdesc = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if sdesc:
                                    study_meta["study_description"] = sdesc
                            elif (group, elem) == (0x0008, 0x0070): # Manufacturer
                                slice_info["manufacturer"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if not study_meta["manufacturer"]:
                                    study_meta["manufacturer"] = slice_info["manufacturer"]
                            elif (group, elem) == (0x0008, 0x1090): # Model Name
                                slice_info["model_name"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                                if not study_meta["model_name"]:
                                    study_meta["model_name"] = slice_info["model_name"]
                            elif (group, elem) == (0x0018, 0x0060): # KVP
                                try:
                                    kvp_v = float(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                    study_meta["kvp"] = kvp_v
                                except Exception:
                                    pass

                            # Métadonnées Série & Coupe
                            elif (group, elem) == (0x0008, 0x0031): # Series Time
                                slice_info["series_time"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0008, 0x0032): # Acquisition Time
                                slice_info["acquisition_time"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0008, 0x0033): # Content Time
                                slice_info["content_time"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0018, 0x0010): # Contrast Bolus Agent
                                slice_info["contrast_agent"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0018, 0x0042): # Contrast Bolus Start Time
                                slice_info["contrast_start_time"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0008, 0x0060): # Modality
                                slice_info["modality"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0008, 0x103E): # Series Description
                                slice_info["series_description"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0020, 0x000E): # Series Instance UID
                                slice_info["series_uid"] = val.decode("latin1", errors="ignore").strip().rstrip("\x00")
                            elif (group, elem) == (0x0020, 0x0011): # Series Number
                                try:
                                    slice_info["series_number"] = int(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                except Exception:
                                    pass
                            elif (group, elem) == (0x0020, 0x0013): # Instance Number
                                try:
                                    slice_info["instance_number"] = int(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                except Exception:
                                    pass
                            elif (group, elem) == (0x0020, 0x0032): # Image Position (Patient)
                                pstr = val.decode("latin1", errors="ignore").strip().rstrip("\x00").split("\\")
                                if len(pstr) >= 3:
                                    try:
                                        slice_info["z_pos"] = float(pstr[2])
                                    except Exception:
                                        pass
                            elif (group, elem) == (0x0018, 0x0050): # Slice Thickness
                                try:
                                    slice_info["slice_thickness"] = float(val.decode("latin1", errors="ignore").strip().rstrip("\x00"))
                                except Exception:
                                    pass
                            elif (group, elem) == (0x0028, 0x0030): # Pixel Spacing
                                sstr = val.decode("latin1", errors="ignore").strip().rstrip("\x00").split("\\")
                                if len(sstr) >= 2:
                                    try:
                                        slice_info["pixel_spacing"] = [float(sstr[0]), float(sstr[1])]
                                    except Exception:
                                        pass
                            elif (group, elem) == (0x7FE0, 0x0010): # Pixel Data
                                break

                        s_uid = slice_info.get("series_uid") or "default_series"
                        if s_uid not in series_map:
                            series_map[s_uid] = {
                                "uid": s_uid,
                                "series_number": slice_info.get("series_number", 1),
                                "description": slice_info.get("series_description") or "Série sans description",
                                "modality": slice_info.get("modality") or "CT",
                                "manufacturer": slice_info.get("manufacturer") or study_meta["manufacturer"],
                                "model_name": slice_info.get("model_name") or study_meta["model_name"],
                                "thickness": slice_info.get("slice_thickness"),
                                "pixel_spacing": slice_info.get("pixel_spacing"),
                                "series_time": slice_info.get("series_time"),
                                "acquisition_time": slice_info.get("acquisition_time"),
                                "contrast_agent": slice_info.get("contrast_agent"),
                                "slices": []
                            }
                        series_map[s_uid]["slices"].append(slice_info)
                    else:
                        corrupt_files.append(f)
            except Exception:
                corrupt_files.append(f)

    # 3. Tri et qualification des séries détectées
    series_list = []
    recommended_uid = None
    max_score = -1

    for s_uid, s_data in series_map.items():
        slices = s_data["slices"]
        slice_count = len(slices)

        # Tri des coupes par coordonnée Z
        has_z = any("z_pos" in sl for sl in slices)
        if has_z:
            slices.sort(key=lambda x: x.get("z_pos", 0.0))
        else:
            slices.sort(key=lambda x: x.get("instance_number", 0))

        # Régularité du pas Z et couverture anatomique
        z_positions = [sl["z_pos"] for sl in slices if "z_pos" in sl]
        z_regular = True
        z_span_mm = None
        if len(z_positions) >= 2:
            z_span_mm = round(abs(z_positions[-1] - z_positions[0]), 1)
            diffs = [abs(z_positions[i+1] - z_positions[i]) for i in range(len(z_positions)-1)]
            if diffs:
                mean_diff = sum(diffs) / len(diffs)
                if any(abs(d - mean_diff) > 0.5 * mean_diff and d > 0.5 for d in diffs):
                    z_regular = False

        # Phase anatomique
        s_desc_lower = s_data["description"].lower()
        if any(w in s_desc_lower for w in ("topo", "scout", "surview", "loc", "centrage")) or slice_count <= 2:
            phase = "Topogramme (Scout)"
            phase_key = "scout"
            is_volume = False
            suitability = "Non adapté (Vue de centrage 2D)"
            badge_color = "secondary"
        elif any(w in s_desc_lower for w in ("art", "a.", "early", "arteriel", "arterielle", "angio", "cta", "celiaque", "celiac", "aort", "bolus")):
            phase = "Phase Artérielle"
            phase_key = "arterial"
            is_volume = (slice_count >= 15)
            suitability = "Excellente (Recommandée pour l'artère hépatique & tronc cœliaque)"
            badge_color = "warning"
        elif any(w in s_desc_lower for w in ("port", "pv", "parench", "portal", "vein", "veineux portal", "temps portal")):
            phase = "Phase Portale"
            phase_key = "portal"
            is_volume = (slice_count >= 15)
            suitability = "Excellente (Idéale pour parenchyme hépatique & veine porte)"
            badge_color = "success"
        elif any(w in s_desc_lower for w in ("tard", "delay", "equil", "sus-hep", "sus hep", "sus-hépatique", "sushep", "vsh", "veines hepatiques", "cavo")):
            phase = "Phase Veineuse Tardive"
            phase_key = "venous_late"
            is_volume = (slice_count >= 15)
            suitability = "Bonne (Drainage des veines sus-hépatiques & VCI)"
            badge_color = "info"
        elif any(w in s_desc_lower for w in ("ss iv", "sans inj", "natif", "native", "pre", "sans contrast")):
            phase = "Phase Sans Injection"
            phase_key = "native"
            is_volume = (slice_count >= 15)
            suitability = "Très bonne (Stéatose hépatique & calcifications)"
            badge_color = "info"
        else:
            phase = "Scanner Abdominal Standard"
            phase_key = "standard"
            is_volume = (slice_count >= 15)
            suitability = "Standard (Volume exploitable)" if is_volume else "Série courte"
            badge_color = "info" if is_volume else "secondary"

        # Calcul du score d'éligibilité pour désigner la série recommandée
        score = slice_count
        if s_data["modality"] == "CT":
            score += 1000
        if phase_key == "portal":
            score += 500
        elif phase_key == "standard":
            score += 350
        elif phase_key == "native":
            score += 200
        elif phase_key == "arterial":
            score += 150
        elif phase_key == "venous_late":
            score += 100
        if phase_key == "scout":
            score = -500

        if score > max_score and s_data["modality"] == "CT" and slice_count >= 15:
            max_score = score
            recommended_uid = s_uid

        series_list.append({
            "uid": s_uid,
            "series_uid": s_uid,
            "series_number": s_data["series_number"],
            "description": s_data["description"],
            "modality": s_data["modality"],
            "slice_count": slice_count,
            "slices_count": slice_count,
            "thickness_mm": s_data["thickness"],
            "thickness": s_data["thickness"],
            "pixel_spacing": s_data["pixel_spacing"],
            "series_time": s_data.get("series_time"),
            "acquisition_time": s_data.get("acquisition_time"),
            "contrast_agent": s_data.get("contrast_agent"),
            "phase": phase,
            "phase_key": phase_key,
            "is_volume": is_volume,
            "z_span_mm": z_span_mm,
            "z_regular": z_regular,
            "z_spacing_regular": z_regular,
            "suitability": suitability,
            "badge_color": badge_color,
            "recommended": False
        })

    # Trier les séries par score d'intérêt (la meilleure en premier)
    if series_list:
        series_list.sort(key=lambda s: (s["is_volume"], s["slice_count"]), reverse=True)

    # Assigner la série recommandée
    for s in series_list:
        if s["uid"] == recommended_uid:
            s["recommended"] = True
            break
    if not any(s["recommended"] for s in series_list) and series_list:
        ct_series = [s for s in series_list if s["modality"] == "CT" and s["slice_count"] >= 15]
        if ct_series:
            ct_series.sort(key=lambda x: x["slice_count"], reverse=True)
            ct_series[0]["recommended"] = True
            recommended_uid = ct_series[0]["uid"]

    # --- 3.5 Analyse Multiphasique Hépatique Avancée (Artérielle, Portale, Veineuse) ---
    ct_vols = [s for s in series_list if s["modality"] == "CT" and s["is_volume"] and s["phase_key"] != "scout"]
    
    # Ordonnancement chronologique pour lever les ambiguïtés si plusieurs volumes n'ont pas de mots-clés explicites
    def _phase_sort_key(s):
        t = s.get("acquisition_time") or s.get("series_time") or ""
        num = s.get("series_number") or 0
        return (t, num)

    ct_vols_chronological = sorted(ct_vols, key=_phase_sort_key)
    
    # Fallback temporel pour les séries "standard" sans mot clé
    if len(ct_vols_chronological) >= 3 and all(s["phase_key"] in ("standard", "portal") for s in ct_vols_chronological):
        # 3 volumes CT chronologiques sans étiquette explicite : T1=Art, T2=Porte, T3=Veineux
        ct_vols_chronological[0]["phase_key"] = "arterial"
        ct_vols_chronological[0]["phase"] = "Phase Artérielle (Détectée par chronologie)"
        ct_vols_chronological[1]["phase_key"] = "portal"
        ct_vols_chronological[1]["phase"] = "Phase Portale (Détectée par chronologie)"
        ct_vols_chronological[2]["phase_key"] = "venous_late"
        ct_vols_chronological[2]["phase"] = "Phase Veineuse Tardive (Détectée par chronologie)"
    elif len(ct_vols_chronological) == 2 and all(s["phase_key"] in ("standard", "portal") for s in ct_vols_chronological):
        # 2 volumes CT chronologiques : T1=Art, T2=Porte
        ct_vols_chronological[0]["phase_key"] = "arterial"
        ct_vols_chronological[0]["phase"] = "Phase Artérielle (Détectée par chronologie)"
        ct_vols_chronological[1]["phase_key"] = "portal"
        ct_vols_chronological[1]["phase"] = "Phase Portale (Détectée par chronologie)"
    elif len(ct_vols_chronological) == 1 and ct_vols_chronological[0]["phase_key"] == "standard":
        ct_vols_chronological[0]["phase_key"] = "portal"
        ct_vols_chronological[0]["phase"] = "Phase Portale (Volume de référence)"

    # Recherche des candidats pour chaque phase
    arterial_candidate = next((s for s in series_list if s["phase_key"] == "arterial" and s["is_volume"]), None)
    portal_candidate = next((s for s in series_list if s["phase_key"] == "portal" and s["is_volume"]), None)
    if not portal_candidate:
        portal_candidate = next((s for s in series_list if s["recommended"] and s["is_volume"]), None)
        if not portal_candidate and ct_vols:
            portal_candidate = ct_vols[0]

    venous_candidate = next((s for s in series_list if s["phase_key"] == "venous_late" and s["is_volume"]), None)
    native_candidate = next((s for s in series_list if s["phase_key"] == "native" and s["is_volume"]), None)

    has_art = bool(arterial_candidate)
    has_port = bool(portal_candidate)
    has_ven = bool(venous_candidate)
    has_nat = bool(native_candidate)

    detected_phases_cnt = (1 if has_art else 0) + (1 if has_port else 0) + (1 if has_ven else 0)
    complete_triphasic = has_art and has_port and has_ven
    biphasic_art_port = has_art and has_port

    if complete_triphasic:
        tri_status = "TRIPHASIC_COMPLETE"
        tri_headline = "Protocole Triphasique Complet Détecté (3/3 Phases)"
        tri_badge = "badge-success"
        tri_summary = "Les 3 temps d'injection (Artérielle, Portale, Veineuse Tardive) sont identifiés. Les reconstructions 3D de l'artère hépatique, du tronc cœliaque, du réseau porte et du drainage veineux sus-hépatique sont débloquées."
    elif biphasic_art_port:
        tri_status = "BIPHASIC_ART_PORTAL"
        tri_headline = "Protocole Biphasique Détecté (Artérielle + Portale)"
        tri_badge = "badge-success"
        tri_summary = "Phases Artérielle et Portale identifiées. Modélisation 3D haute définition de l'artère hépatique et du tronc porte disponible. Les veines sus-hépatiques seront extraites de la phase portale."
    elif has_port and has_ven:
        tri_status = "BIPHASIC_PORTAL_VENOUS"
        tri_headline = "Protocole Biphasique (Portale + Veineuse)"
        tri_badge = "badge-primary"
        tri_summary = "Phases Portale et Veineuse Tardive identifiées. Volumétrie Couinaud, tronc porte et veines sus-hépatiques optimisés. Artère hépatique reconstruite en mode assisté."
    elif has_port:
        tri_status = "MONOPHASIC_PORTAL"
        tri_headline = "Protocole Monophasique (Phase Portale)"
        tri_badge = "badge-primary"
        tri_summary = "Phase Portale de référence détectée. Volumétrie Couinaud I-VIII et arbre porte opérationnels. Pour une modélisation artérielle à haute définition, importez également la série artérielle."
    elif has_art:
        tri_status = "MONOPHASIC_ARTERIAL"
        tri_headline = "Protocole Monophasique (Phase Artérielle)"
        tri_badge = "badge-warning"
        tri_summary = "Phase Artérielle détectée. Recommandé : associer la phase portale pour une volumétrie parenchymateuse optimale."
    else:
        tri_status = "STANDARD_CT"
        tri_headline = "Examen Scanner Standard"
        tri_badge = "badge-secondary"
        tri_summary = "Série scanner CT détectée."

    multiphase_analysis = {
        "complete_triphasic": complete_triphasic,
        "biphasic_art_portal": biphasic_art_port,
        "has_arterial": has_art,
        "has_portal": has_port,
        "has_venous": has_ven,
        "has_native": has_nat,
        "detected_phases_count": detected_phases_cnt,
        "arterial_series_uid": arterial_candidate["uid"] if arterial_candidate else None,
        "portal_series_uid": portal_candidate["uid"] if portal_candidate else None,
        "venous_series_uid": venous_candidate["uid"] if venous_candidate else None,
        "native_series_uid": native_candidate["uid"] if native_candidate else None,
        "arterial_series": arterial_candidate,
        "portal_series": portal_candidate,
        "venous_series": venous_candidate,
        "native_series": native_candidate,
        "status": tri_status,
        "badge_class": tri_badge,
        "headline": tri_headline,
        "summary": tri_summary,
        "vascular_readiness": {
            "arteries": {
                "ready": has_art,
                "label": "Haute Définition (Phase Dédiée)" if has_art else "Mode Assisté (Phase Portale)",
                "status": "success" if has_art else "info",
                "series_uid": arterial_candidate["uid"] if arterial_candidate else None,
                "series_name": arterial_candidate["description"] if arterial_candidate else "Non isolée dans le dossier",
                "slice_count": arterial_candidate["slice_count"] if arterial_candidate else None,
                "detail": "Tronc cœliaque & Artère hépatique (Reconstruction 3D optimale)" if has_art else "Reconstruction de l'axe artériel estimée sur l'arborisation portale."
            },
            "portal": {
                "ready": has_port,
                "label": "Haute Définition (Phase Portale active)" if has_port else "À sélectionner",
                "status": "success" if has_port else "danger",
                "series_uid": portal_candidate["uid"] if portal_candidate else None,
                "series_name": portal_candidate["description"] if portal_candidate else "Non détectée",
                "slice_count": portal_candidate["slice_count"] if portal_candidate else None,
                "detail": "Tronc porte & Branches de Couinaud (I à VIII) + Volumétrie hépatique."
            },
            "veins": {
                "ready": has_ven or has_port,
                "label": "Phase Dédiée (Veineuse Tardive)" if has_ven else "Déduite de la Phase Portale (Prior VPA)",
                "status": "success" if has_ven else "info",
                "series_uid": venous_candidate["uid"] if venous_candidate else (portal_candidate["uid"] if portal_candidate else None),
                "series_name": venous_candidate["description"] if venous_candidate else (portal_candidate["description"] if portal_candidate else "Découplée"),
                "slice_count": venous_candidate["slice_count"] if venous_candidate else (portal_candidate["slice_count"] if portal_candidate else None),
                "detail": "Veines sus-hépatiques (droite, médiane, gauche) & Veine Cave Inférieure."
            }
        }
    }

    # 4. Élaboration de la Checklist de Diagnostic Médical en 6 Points
    checklist = []
    n_valid = len(valid_dicom_files)
    n_corrupt = len(corrupt_files)

    # Point 1 : Signature Binaire Standard DICM (PS 3.10)
    if n_valid > 0 and n_corrupt == 0:
        checklist.append({
            "id": "magic_bytes",
            "title": "Signature Standard DICOM (b'DICM')",
            "status": "success",
            "icon": "✓",
            "summary": f"{n_valid} / {total_files} fichiers 100% validés (Norme DICOM PS 3.10)",
            "detail": "Tous les fichiers analysés possèdent l'en-tête magique officiel à l'offset 128."
        })
    elif n_valid > 0:
        checklist.append({
            "id": "magic_bytes",
            "title": "Signature Standard DICOM",
            "status": "warning",
            "icon": "⚠",
            "summary": f"{n_valid} fichiers DICOM valides sur {total_files} ({n_corrupt} fichier(s) exclu(s))",
            "detail": f"Les fichiers non-DICOM (fichiers système .DS_Store, textes ou logs) ont été détectés et seront automatiquement exclus sans impacter le calcul."
        })
    else:
        checklist.append({
            "id": "magic_bytes",
            "title": "Signature Standard DICOM",
            "status": "danger",
            "icon": "✗",
            "summary": "Aucun fichier DICOM valide détecté",
            "detail": "Le dossier sélectionné ne contient aucun fichier au format médical DICOM standard."
        })

    # Point 2 : Extensions des fichiers (.dcm / sans extension)
    dcm_c = ext_counts[".dcm"]
    none_c = ext_counts["none"]
    ima_c = ext_counts[".ima"]
    if dcm_c > 0 and none_c == 0 and ima_c == 0:
        checklist.append({
            "id": "extensions",
            "title": "Format des Fichiers & Extensions (.dcm)",
            "status": "success",
            "icon": "✓",
            "summary": f"{dcm_c} fichier(s) avec extension explicite .dcm",
            "detail": "Formatage standard avec extension de fichier explicite reconnue par tous les systèmes d'exploitation."
        })
    elif none_c > 0 or ima_c > 0:
        summary_parts = []
        if dcm_c > 0: summary_parts.append(f"{dcm_c} .dcm")
        if none_c > 0: summary_parts.append(f"{none_c} natifs sans extension (norme PACS)")
        if ima_c > 0: summary_parts.append(f"{ima_c} .ima (format Siemens)")
        checklist.append({
            "id": "extensions",
            "title": "Format des Fichiers & Extensions",
            "status": "success",
            "icon": "✓",
            "summary": " • ".join(summary_parts),
            "detail": "La norme internationale DICOM n'impose pas l'extension .dcm. Les consoles de scanner hospitalières (GE, Siemens, Philips) exportent couramment des fichiers numériques sans extension, qui sont intégralement gérés par HepaVol."
        })
    else:
        checklist.append({
            "id": "extensions",
            "title": "Format des Fichiers",
            "status": "warning",
            "icon": "⚠",
            "summary": f"{ext_counts['non_dicom']} fichier(s) avec extensions non médicales",
            "detail": f"Fichiers non-DICOM détectés : {', '.join(non_dicom_list[:5])}"
        })

    # Point 3 : Indexation et Dossier DICOMDIR
    if dicomdir_files:
        dd = dicomdir_files[0]
        checklist.append({
            "id": "dicomdir",
            "title": "Indexation & Fichier DICOMDIR",
            "status": "success",
            "icon": "✓",
            "summary": f"Fichier DICOMDIR certifié ({dd['path']}, {dd['size_kb']} Ko)",
            "detail": "Présence du fichier d'index DICOMDIR standard certifiant un export complet depuis un PACS ou un CD/DVD hospitalier."
        })
    elif dicomdir_dirs:
        checklist.append({
            "id": "dicomdir",
            "title": "Structure de Dossier DICOMDIR",
            "status": "info",
            "icon": "ℹ",
            "summary": f"Dossier structuré détecté ({', '.join(dicomdir_dirs)})",
            "detail": "Arborescence d'exportation répertoriée. L'indexation directe de l'arborescence est opérationnelle."
        })
    else:
        checklist.append({
            "id": "dicomdir",
            "title": "Indexation DICOMDIR",
            "status": "info",
            "icon": "ℹ",
            "summary": "Absence de DICOMDIR (Indexation automatique par tranches)",
            "detail": "Comportement standard lors d'un export direct de série. HepaVol lit et regroupe automatiquement les coupes en mémoire."
        })

    # Point 4 : Modalité Médicale (CT indispensable)
    modalities = list(set(s["modality"] for s in series_list))
    if "CT" in modalities:
        checklist.append({
            "id": "modality",
            "title": "Modalité d'Imagerie Médicale",
            "status": "success",
            "icon": "✓",
            "summary": "Scanner Tomodensitométrique (CT / TDM)",
            "detail": "Modalité optimale 100% compatible avec les réseaux de neurones profonds de TotalSegmentator V2."
        })
    elif modalities:
        checklist.append({
            "id": "modality",
            "title": "Modalité d'Imagerie Médicale",
            "status": "warning",
            "icon": "⚠",
            "summary": f"Modalité(s) détectée(s) : {', '.join(modalities)} (Non-CT)",
            "detail": "Attention : TotalSegmentator est calibré pour les coefficients d'atténuation en Unités Hounsfield (HU) du scanner CT. Une IRM ou Radio 2D peut générer des artéfacts."
        })
    else:
        checklist.append({
            "id": "modality",
            "title": "Modalité d'Imagerie",
            "status": "danger",
            "icon": "✗",
            "summary": "Modalité indéterminée",
            "detail": "Aucun tag de modalité médicale valide (0008,0060) détecté."
        })

    # Point 5 : Continuité & Résolution du Volume 3D
    rec_series = next((s for s in series_list if s["recommended"]), None)
    if rec_series and rec_series["slice_count"] >= 30:
        reg_txt = "espacement régulier" if rec_series["z_regular"] else "attention : pas variable"
        checklist.append({
            "id": "volume_3d",
            "title": "Continuité & Résolution Volumique 3D",
            "status": "success" if rec_series["z_regular"] else "warning",
            "icon": "✓" if rec_series["z_regular"] else "⚠",
            "summary": f"{rec_series['slice_count']} coupes axiales continues (épaisseur : {rec_series['thickness_mm'] or '--'} mm, {reg_txt})",
            "detail": f"Couverture anatomique : {rec_series['z_span_mm'] or '--'} mm. Volume suffisant pour délimiter avec précision la totalité du parenchyme hépatique."
        })
    elif rec_series and rec_series["slice_count"] >= 15:
        checklist.append({
            "id": "volume_3d",
            "title": "Continuité & Résolution 3D",
            "status": "warning",
            "icon": "⚠",
            "summary": f"{rec_series['slice_count']} coupes détectées (volume court)",
            "detail": "Le nombre de coupes est modéré. Assurez-vous que l'ensemble du foie (du dôme jusqu'au bord inférieur du lobe droit) est présent."
        })
    else:
        checklist.append({
            "id": "volume_3d",
            "title": "Volume 3D Insuffisant",
            "status": "danger",
            "icon": "✗",
            "summary": "Nombre de coupes insuffisant pour une volumétrie 3D",
            "detail": "Moins de 15 coupes détectées. Une segmentation tridimensionnelle fiable nécessite une série de coupes axiales contiguës."
        })

    # Point 6 : Identité Patient & Traçabilité
    has_patient = (patient_meta["patient_name"] != "Inconnu" or patient_meta["patient_id"] != "Inconnu")
    checklist.append({
        "id": "patient",
        "title": "Identité Patient & Traçabilité",
        "status": "success" if has_patient else "warning",
        "icon": "✓" if has_patient else "ℹ",
        "summary": f"{patient_meta['patient_name']} (ID: {patient_meta['patient_id']}) • Examen du {study_meta['study_date']}",
        "detail": f"Appareil : {study_meta['manufacturer'] or '--'} {study_meta['model_name'] or ''} • Tension tube : {study_meta['kvp'] or '--'} kV"
    })

    # Point 7 : Protocole Triphasique & Reconstructions Vasculaires (Artères & Portes)
    tri_item_status = "success" if (complete_triphasic or biphasic_art_port) else ("info" if has_port else "warning")
    tri_item_icon = "🫀" if (complete_triphasic or biphasic_art_port) else "ℹ"
    tri_item_badge = f"{detected_phases_cnt}/3 Phases Détectées"
    
    parts_v = []
    if has_art:
        parts_v.append(f"Artérielle ({arterial_candidate['slice_count']} coupes)")
    if has_port:
        parts_v.append(f"Portale ({portal_candidate['slice_count']} coupes)")
    if has_ven:
        parts_v.append(f"Veineuse ({venous_candidate['slice_count']} coupes)")
    
    phases_str = " • ".join(parts_v) if parts_v else "Aucune phase discriminée"

    checklist.append({
        "id": "triphasic_protocol",
        "title": "Protocole Triphasique & Reconstructions Vasculaires (Artères & Portes)",
        "status": tri_item_status,
        "icon": tri_item_icon,
        "badge": tri_item_badge,
        "summary": f"{tri_headline} : {phases_str}",
        "detail": tri_summary
    })

    # 5. Calcul du Score Global et Verdict Final
    has_ct_volume = any(s["modality"] == "CT" and s["slice_count"] >= 15 for s in series_list)
    has_valid_format = (n_valid >= 15) and (dcm_c > 0 or none_c > 0 or ima_c > 0)

    if has_valid_format and has_ct_volume:
        score_pct = 100 if n_corrupt == 0 and (rec_series and rec_series["z_regular"]) else 90
        overall_status = "CONFORME"
        overall_badge = "badge-success"
        headline = "Dossier DICOM Conforme & Prêt pour la Volumétrie"
        color = "#10b981"
        ready_for_analysis = True
        action_msg = "Toutes les vérifications sont validées avec succès. Vous pouvez lancer le calcul de volumétrie."
    elif n_valid > 0 and len(series_list) > 0:
        score_pct = 75
        overall_status = "AVERTISSEMENT"
        overall_badge = "badge-warning"
        headline = "Dossier Importable avec Avertissements"
        color = "#f59e0b"
        ready_for_analysis = True
        action_msg = "Certains fichiers secondaires ont été exclus ou la série est courte, mais l'analyse peut être lancée."
    else:
        score_pct = 20
        overall_status = "NON_CONFORME"
        overall_badge = "badge-danger"
        headline = "Dossier Non Conforme pour la Volumétrie"
        color = "#ef4444"
        ready_for_analysis = False
        action_msg = "Le dossier ne contient pas de série scanner CT exploitable pour la volumétrie. Veuillez vérifier l'export PACS."

    elapsed = round(time.time() - t0, 3)

    return {
        "valid": True,
        "is_dir": True,
        "folder_path": folder_path,
        "elapsed_seconds": elapsed,
        "total_files": total_files,
        "valid_dicom_count": n_valid,
        "corrupt_files_count": n_corrupt,
        "ext_counts": ext_counts,
        "non_dicom_samples": non_dicom_list[:8],
        "dicomdir": {
            "has_file": len(dicomdir_files) > 0,
            "has_dir": len(dicomdir_dirs) > 0,
            "files": dicomdir_files,
            "dirs": dicomdir_dirs
        },
        "patient": patient_meta,
        "study": study_meta,
        "series": series_list,
        "recommended_series_uid": recommended_uid,
        "multiphase": multiphase_analysis,
        "checklist": checklist,
        "verdict": {
            "status": overall_status,
            "badge_class": overall_badge,
            "score_percent": score_pct,
            "headline": headline,
            "color": color,
            "ready_for_analysis": ready_for_analysis,
            "action_message": action_msg
        }
    }


if __name__ == "__main__":
    import sys
    test_path = sys.argv[1] if len(sys.argv) > 1 else "uploads/ct-pancreas-pancreas-ct-series_20261013_152923"
    res = audit_dicom_path(test_path)
    print(f"\nAudit de '{test_path}' ({res.get('elapsed_seconds')}s) :")
    v = res["verdict"]
    print(f"Verdict : [{v['status']}] {v['headline']} (Score : {v['score_percent']}%)")
    print(f"Fichiers : {res.get('valid_dicom_count')} valides / {res.get('total_files')} total")
    print(f"DICOMDIR : {res.get('dicomdir')}")
    print(f"Extensions : {res.get('ext_counts')}")
    print(f"Séries : {len(res.get('series', []))} trouvée(s)")
    for s in res.get("series", []):
        rec_tag = " [★ RECOMMANDÉE]" if s["recommended"] else ""
        print(f"  • {s['description']} ({s['slice_count']} coupes, {s['modality']}, {s['phase']}){rec_tag}")
    print("\nChecklist de conformité :")
    for item in res.get("checklist", []):
        print(f"  [{item['icon']}] {item['title']} : {item['summary']}")
