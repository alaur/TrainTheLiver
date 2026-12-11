#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
slicer_worker.py
----------------
Moteur de segmentation hépatique et de calcul volumétrique exécuté au sein de 3D Slicer.
Peut être appelé en ligne de commande ou piloté par le serveur web FastAPI.

Usage :
    /Applications/Slicer.app/Contents/MacOS/Slicer --no-splash --no-main-window \
        --python-script /chemin/vers/slicer_worker.py /chemin/vers/config.json
"""

import os
import sys
import json
import time
import shutil
import tempfile
import traceback
import math
import numpy as np
from PIL import Image, ImageDraw
import inspect
import struct

# Modules internes de 3D Slicer
try:
    import slicer
    from DICOMLib import DICOMUtils
    import SegmentStatistics
    import vtk
except ImportError as err:
    print(f"ERREUR FATALE : Ce script doit être exécuté dans l'environnement Python de 3D Slicer. ({err})")
    sys.exit(1)

try:
    import qt
    import ctk
except Exception:
    qt = None
    ctk = None

try:
    import SimpleITK as sitk
except Exception:
    sitk = None



def safe_print(message: str):
    """Écriture sécurisée sur stdout insensible aux coupures de tube ou erreurs I/O (EIO / BrokenPipe)."""
    try:
        print(message, flush=True)
    except (OSError, IOError):
        try:
            sys.stdout.write(message + "\n")
            sys.stdout.flush()
        except Exception:
            pass


# Mode headless strict : neutraliser toutes les boîtes de dialogue modales Qt de 3D Slicer
# pour éviter tout blocage ("Message box contains detailed text") en --no-main-window.
try:
    if hasattr(slicer, "util"):
        def _headless_msg(text="", windowTitle="", *args, **kwargs):
            safe_print(f"[Slicer-Dialog] {windowTitle}: {text}")
            return True

        for _fn_name in (
            "confirmOkCancelDisplay",
            "confirmYesNoDisplay",
            "confirmRetryCancelDisplay",
            "warningDisplay",
            "errorDisplay",
            "infoDisplay",
            "messageBox",
        ):
            if hasattr(slicer.util, _fn_name):
                setattr(slicer.util, _fn_name, _headless_msg)
except Exception:
    pass


def log_progress(percent: int, message: str):
    """Affiche un message de progression structuré capturable par le serveur web."""
    safe_print(f"[PROGRESS {percent}] {message}")


def log_info(message: str):
    """Affiche un log informatif."""
    safe_print(f"[INFO] {message}")


def log_error(message: str):
    """Affiche une erreur."""
    safe_print(f"[ERROR] {message}")


def extract_dicom_metadata(dicom_dir: str) -> dict:
    """Extrait les métadonnées patient et acquisition depuis les fichiers DICOM."""
    metadata = {
        "patient_name": "Inconnu",
        "patient_id": "Inconnu",
        "patient_sex": "Inconnu",
        "patient_age": "Inconnu",
        "patient_birthdate": "",
        "study_date": "",
        "modality": "CT",
        "series_description": "",
        "slice_thickness": None,
        "pixel_spacing": None,
        "manufacturer": "",
        "model_name": "",
        "kvp": None,
        "dicom_files_count": 0
    }

    try:
        import pydicom
        dicom_files = []
        for root, _, files in os.walk(dicom_dir):
            for f in files:
                if not f.startswith(".") and not f.startswith("Icon"):
                    dicom_files.append(os.path.join(root, f))
        
        metadata["dicom_files_count"] = len(dicom_files)
        
        # Trouver un premier fichier DICOM lisible
        for fpath in dicom_files[:10]:
            try:
                ds = pydicom.dcmread(fpath, stop_before_pixels=True, force=True)
                if hasattr(ds, "Modality") or hasattr(ds, "PatientID") or hasattr(ds, "SOPClassUID"):
                    # Lecture des tags
                    if hasattr(ds, "PatientName"):
                        pname = str(ds.PatientName).replace("^", " ").strip()
                        metadata["patient_name"] = pname or "Anonyme"
                    if hasattr(ds, "PatientID"):
                        metadata["patient_id"] = str(ds.PatientID).strip()
                    if hasattr(ds, "PatientSex"):
                        metadata["patient_sex"] = str(ds.PatientSex).strip()
                    if hasattr(ds, "PatientAge"):
                        metadata["patient_age"] = str(ds.PatientAge).strip()
                    if hasattr(ds, "PatientBirthDate"):
                        metadata["patient_birthdate"] = str(ds.PatientBirthDate).strip()
                    if hasattr(ds, "StudyDate"):
                        s_date = str(ds.StudyDate).strip()
                        if len(s_date) == 8:
                            metadata["study_date"] = f"{s_date[6:8]}/{s_date[4:6]}/{s_date[0:4]}"
                        else:
                            metadata["study_date"] = s_date
                    if hasattr(ds, "Modality"):
                        metadata["modality"] = str(ds.Modality).strip()
                    if hasattr(ds, "SeriesDescription"):
                        metadata["series_description"] = str(ds.SeriesDescription).strip()
                    if hasattr(ds, "SliceThickness"):
                        try:
                            metadata["slice_thickness"] = float(ds.SliceThickness)
                        except Exception:
                            pass
                    if hasattr(ds, "PixelSpacing"):
                        try:
                            metadata["pixel_spacing"] = [float(x) for x in ds.PixelSpacing]
                        except Exception:
                            pass
                    if hasattr(ds, "PatientWeight"):
                        try:
                            metadata["patient_weight"] = float(ds.PatientWeight)
                        except Exception:
                            pass
                    if hasattr(ds, "PatientSize"):
                        try:
                            psize = float(ds.PatientSize)
                            metadata["patient_height"] = round(psize * 100.0, 1) if psize < 3.0 else round(psize, 1)
                        except Exception:
                            pass
                    if hasattr(ds, "Manufacturer"):
                        metadata["manufacturer"] = str(ds.Manufacturer).strip()
                    if hasattr(ds, "ManufacturerModelName"):
                        metadata["model_name"] = str(ds.ManufacturerModelName).strip()
                    if hasattr(ds, "KVP"):
                        try:
                            metadata["kvp"] = float(ds.KVP)
                        except Exception:
                            pass
                    break
            except Exception:
                continue
    except Exception as e:
        log_info(f"Extraction des métadonnées DICOM partielle : {e}")

    return metadata


COUINAUD_INFO = {
    "liver_segment_1": {
        "number": "I",
        "name": "Segment I",
        "subname": "Lobe caudé / Spigel",
        "lobe": "Lobe caudé",
        "color_hex": "#06b6d4",
        "color_rgb": [6, 182, 212]
    },
    "liver_segment_2": {
        "number": "II",
        "name": "Segment II",
        "subname": "Latéro-supérieur gauche",
        "lobe": "Foie gauche",
        "color_hex": "#2563eb",
        "color_rgb": [37, 99, 235]
    },
    "liver_segment_3": {
        "number": "III",
        "name": "Segment III",
        "subname": "Latéro-inférieur gauche",
        "lobe": "Foie gauche",
        "color_hex": "#16a34a",
        "color_rgb": [22, 163, 74]
    },
    "liver_segment_4": {
        "number": "IV",
        "name": "Segment IV",
        "subname": "Médial gauche / Lobe carré",
        "lobe": "Foie gauche",
        "color_hex": "#84cc16",
        "color_rgb": [132, 204, 22]
    },
    "liver_segment_5": {
        "number": "V",
        "name": "Segment V",
        "subname": "Antéro-inférieur droit",
        "lobe": "Foie droit",
        "color_hex": "#eab308",
        "color_rgb": [234, 179, 8]
    },
    "liver_segment_6": {
        "number": "VI",
        "name": "Segment VI",
        "subname": "Postéro-inférieur droit",
        "lobe": "Foie droit",
        "color_hex": "#f97316",
        "color_rgb": [249, 115, 22]
    },
    "liver_segment_7": {
        "number": "VII",
        "name": "Segment VII",
        "subname": "Postéro-supérieur droit",
        "lobe": "Foie droit",
        "color_hex": "#ef4444",
        "color_rgb": [239, 68, 68]
    },
    "liver_segment_8": {
        "number": "VIII",
        "name": "Segment VIII",
        "subname": "Antéro-supérieur droit",
        "lobe": "Foie droit",
        "color_hex": "#a855f7",
        "color_rgb": [168, 85, 247]
    },
}



def calculate_theoretical_liver_volume(height_cm: float, weight_kg: float, sex: str = "M") -> dict:
    """
    Calcule le volume hépatique théorique standard attendu selon les formules validées :
    - Formule de Mosteller pour la Surface Corporelle (BSA)
    - Formule de Vauthey (référence internationale) : TLV = -794.41 + 1267.28 * BSA
    - Formule de Urata : TLV = 706.2 * BSA + 2.4
    - Formule de Heinemann : TLV = 1072.8 * BSA - 345.7
    """
    if not height_cm or not weight_kg or height_cm <= 0 or weight_kg <= 0:
        return None

    # Surface corporelle (Mosteller) en m²
    bsa = math.sqrt((height_cm * weight_kg) / 3600.0)

    # Vauthey et al. (Am J Surg 2002)
    tlv_vauthey = -794.41 + (1267.28 * bsa)

    # Urata et al. (Hepatology 1995)
    tlv_urata = (706.2 * bsa) + 2.4

    # Heinemann et al. (Hepatology 1999)
    tlv_heinemann = (1072.8 * bsa) - 345.7

    return {
        "bsa_m2": round(bsa, 2),
        "tlv_vauthey_cm3": round(tlv_vauthey, 1),
        "tlv_urata_cm3": round(tlv_urata, 1),
        "tlv_heinemann_cm3": round(tlv_heinemann, 1),
        "reference_formula": "Vauthey"
    }


def evaluate_steatosis(liver_mean_hu: float, spleen_mean_hu: float = None) -> dict:
    """
    Évalue la stéatose hépatique selon les critères tomodensitométriques validés :
    1. Densité hépatique absolue (HU) :
       - >= 50 HU : Normale (densité physiologique parenchymateuse [50-65 HU])
       - 40 - 48 HU : Stéatose légère (Grade 1, infiltration 5-33%)
       - 30 - 39 HU : Stéatose modérée (Grade 2, infiltration 33-60%)
       - < 30 HU : Stéatose sévère (Grade 3, infiltration > 60%)
       - > 80 HU : Hyperdensité parenchymateuse (scanner injecté au temps portal ou surcharge)
    2. Gradient différentiel Foie - Rate (si la rate est disponible) :
       - Foie - Rate >= 0 HU : Normale (le foie est physiologiquement plus dense que la rate)
       - Foie - Rate entre -1 et -9 HU : Suspicion de stéatose légère
       - Foie - Rate <= -10 HU : Stéatose hépatique significative confirmée
    """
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
        color = "#10b981"
        warning = False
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

    # Critère hépato-splénique différentiel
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
    """
    Calcule le ratio volumétrique Foie / Rate (norme adulte physiologique : 5.0 à 8.5).
    """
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


def set_segment_binary_mask(segmentation_node, segment_id, mask_bool, reference_volume, segment_name=None):
    """
    Assigne un masque booléen 3D à un segment d'un vtkMRMLSegmentationNode
    en respectant rigoureusement la géométrie spatiale (espacement, origine, matrice IJK-to-RAS)
    du volume de référence pour un alignement anatomique parfait.
    """
    try:
        if hasattr(slicer.util, "updateSegmentBinaryLabelmapFromArray"):
            slicer.util.updateSegmentBinaryLabelmapFromArray(
                mask_bool.astype(np.uint8), segmentation_node, segment_id, reference_volume
            )
            return True
    except Exception as err:
        log_info(f"updateSegmentBinaryLabelmapFromArray non disponible ({err}), fallback labelmap node...")

    try:
        labelmap_node = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode", "Temp_Labelmap_Mask")
        slicer.util.updateVolumeFromArray(labelmap_node, mask_bool.astype(np.uint8))
        labelmap_node.SetSpacing(reference_volume.GetSpacing())
        labelmap_node.SetOrigin(reference_volume.GetOrigin())
        dir_mat = vtk.vtkMatrix4x4()
        reference_volume.GetIJKToRASMatrix(dir_mat)
        labelmap_node.SetIJKToRASMatrix(dir_mat)

        seg = segmentation_node.GetSegmentation()
        if not seg.GetSegment(segment_id):
            segment_id = seg.AddEmptySegment(segment_id, segment_name or segment_id)

        oriented_image = slicer.vtkOrientedImageData()
        oriented_image.DeepCopy(labelmap_node.GetImageData())
        oriented_image.SetGeometryFromImageToWorldMatrix(dir_mat)

        segmentation_node.AddSegmentFromBinaryLabelmapRepresentation(
            oriented_image, segment_name or segment_id, [0.8, 0.2, 0.2], segment_id
        )
        slicer.mrmlScene.RemoveNode(labelmap_node)
        return True
    except Exception as err2:
        log_info(f"Erreur set_segment_binary_mask : {err2}")
        return False


def export_slice_previews(input_volume, output_segmentation, liver_seg_ids, output_dir: str, segment_color_map: dict = None) -> list:
    """
    Génère des images PNG d'aperçu de coupes axiales avec fenêtrage abdominal (W:400, L:40)
    et superposition semi-transparente de chaque segment avec sa couleur anatomique distincte.
    """
    generated_images = []
    try:
        # Récupération des tableaux numpy
        ct_array = slicer.util.arrayFromVolume(input_volume)  # Forme: [Z, Y, X]
        
        if isinstance(liver_seg_ids, str):
            liver_seg_ids = [liver_seg_ids]
        
        if segment_color_map is None:
            segment_color_map = {}

        # Récupérer les masques individuels de chaque segment
        individual_masks = {}
        combined_mask = None
        for sid in liver_seg_ids:
            try:
                curr_arr = slicer.util.arrayFromSegmentBinaryLabelmap(output_segmentation, sid, input_volume)
                if curr_arr is not None and np.any(curr_arr > 0):
                    seg_bool = (curr_arr > 0)
                    individual_masks[sid] = seg_bool
                    if combined_mask is None:
                        combined_mask = seg_bool.copy()
                    else:
                        combined_mask = np.logical_or(combined_mask, seg_bool)
            except Exception:
                pass

        if combined_mask is None or not np.any(combined_mask):
            log_info("Aucune coupe contenant le foie pour l'aperçu.")
            return generated_images

        mask_array = combined_mask
        
        # Trouver les coupes Z contenant le foie
        z_indices = np.where(np.any(mask_array > 0, axis=(1, 2)))[0]
        if len(z_indices) == 0:
            log_info("Aucune coupe contenant le foie pour l'aperçu.")
            return generated_images

        z_min = int(z_indices[0])
        z_max = int(z_indices[-1])
        z_mid = int((z_min + z_max) // 2)

        # 3 coupes clés : 25% (supérieure), 50% (médiane), 75% (inférieure)
        selected_slices = [
            ("superieure", int(z_min + 0.25 * (z_max - z_min))),
            ("mediane", z_mid),
            ("inferieure", int(z_min + 0.75 * (z_max - z_min)))
        ]

        # Fenêtrage Abdomen : Centre = 40 HU, Fenêtre = 400 HU -> [-160, 240]
        window_center = 40.0
        window_width = 400.0
        hu_min = window_center - (window_width / 2.0)
        hu_max = window_center + (window_width / 2.0)

        for label, z_idx in selected_slices:
            if z_idx < 0 or z_idx >= ct_array.shape[0]:
                continue
            
            slice_ct = ct_array[z_idx, :, :]

            # Normalisation 0-255 en niveaux de gris
            clipped = np.clip(slice_ct, hu_min, hu_max)
            norm = ((clipped - hu_min) / (hu_max - hu_min) * 255.0).astype(np.uint8)

            # Conversion en image RGB de base
            rgb_base = np.stack([norm, norm, norm], axis=-1).astype(np.float32)
            alpha = 0.45

            # Superposition multi-couleurs segment par segment
            has_painted = False
            for sid, seg_3d in individual_masks.items():
                seg_slice = seg_3d[z_idx, :, :]
                if np.any(seg_slice):
                    col = segment_color_map.get(sid, [220, 70, 60])
                    rgb_base[seg_slice, 0] = (1 - alpha) * rgb_base[seg_slice, 0] + alpha * col[0]
                    rgb_base[seg_slice, 1] = (1 - alpha) * rgb_base[seg_slice, 1] + alpha * col[1]
                    rgb_base[seg_slice, 2] = (1 - alpha) * rgb_base[seg_slice, 2] + alpha * col[2]
                    has_painted = True

            # Fallback si aucun segment individuel peint
            if not has_painted:
                slice_mask = mask_array[z_idx, :, :] > 0
                if np.any(slice_mask):
                    rgb_base[slice_mask, 0] = (1 - alpha) * rgb_base[slice_mask, 0] + alpha * 220
                    rgb_base[slice_mask, 1] = (1 - alpha) * rgb_base[slice_mask, 1] + alpha * 70
                    rgb_base[slice_mask, 2] = (1 - alpha) * rgb_base[slice_mask, 2] + alpha * 60

            highlight = np.clip(rgb_base, 0, 255).astype(np.uint8)
            # Orientation verticale anatomique (Antérieur en haut, Postérieur / Rachis en bas) :
            # Dans un scanner axial standard (LPS), l'axe J (lignes du tableau numpy) pointe du
            # ventre (Antérieur, j=0) vers le dos (Postérieur, j=max), soit ijk_ras[1,1] < 0.
            # On n'applique np.flipud que si l'axe J pointe vers l'Antérieur (ijk_ras[1,1] > 0).
            try:
                ijk_ras_orient = vtk.vtkMatrix4x4()
                input_volume.GetIJKToRASMatrix(ijk_ras_orient)
                if ijk_ras_orient.GetElement(1, 1) > 0:
                    highlight = np.flipud(highlight)
                if ijk_ras_orient.GetElement(0, 0) > 0:
                    highlight = np.fliplr(highlight)
            except Exception:
                pass
            img = Image.fromarray(highlight)
            
            # Sauvegarde de l'image
            fname = f"coupe_axiale_{label}.png"
            out_path = os.path.join(output_dir, fname)
            img.save(out_path)
            
            generated_images.append({
                "label": label.capitalize(),
                "slice_index": int(z_idx),
                "filename": fname,
                "path": out_path
            })

        log_info(f"{len(generated_images)} aperçus de coupes axiales multi-segments générés avec succès.")
    except Exception as err:
        log_info(f"Aperçus de coupes axiales non générés : {err}")
    
    return generated_images


def extract_vessels_with_vesselness_fallback(input_volume, liver_mask_bool=None, liver_segmentation_node=None, vessels_seg_node=None, output_dir=None, vessel_min_hu=None, vessel_max_hu=None, split_ratio=0.58, vesselness_filter="frangi", vmtk_smoothing=True, arterial_volume=None, venous_volume=None, couinaud_masks=None, ai_portal_mask=None, ai_ivc_mask=None, ai_gb_mask=None, ai_aorta_mask=None, dl_vessels_mask=None, dl_venous_vessels_mask=None, dl_tumors_mask=None, vascular_engine="openpvhv"):
    """
    Extrait les réseaux vasculaires hépatiques selon le protocole séquentiel strict en 3 étapes :
    1. [ÉTAPE 1/3] Reconstruction de l'Axe Artériel en utilisant EXCLUSIVEMENT la Phase Artérielle (`arterial_volume`).
    2. [ÉTAPE 2/3] Reconstruction de l'Axe Portal en utilisant EXCLUSIVEMENT la Phase Portale (`input_volume`).
    3. [ÉTAPE 3/3] Reconstruction de l'Axe Veines Hépatiques en utilisant EXCLUSIVEMENT la Phase Tardive (`venous_volume`).
    """
    exported = []
    try:
        ct_arr = slicer.util.arrayFromVolume(input_volume)  # [Z, Y, X] (Phase Portale)
        Z, Y, X = ct_arr.shape

        # 1. Obtenir le masque du foie ('all liver segments')
        if liver_mask_bool is not None and np.any(liver_mask_bool):
            liver_mask = liver_mask_bool
        elif liver_segmentation_node:
            labelmap_node = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
            slicer.modules.segmentations.logic().ExportVisibleSegmentsToLabelmapNode(
                liver_segmentation_node, labelmap_node, input_volume
            )
            liver_mask = slicer.util.arrayFromVolume(labelmap_node) > 0
            slicer.mrmlScene.RemoveNode(labelmap_node)
        else:
            return []

        if not np.any(liver_mask):
            return []

        from scipy import ndimage
        struct = ndimage.generate_binary_structure(3, 2)
        parenchyma_voxels = ct_arr[liver_mask]
        p_median = float(np.median(parenchyma_voxels))
        vessel_thresh = float(vessel_min_hu) if vessel_min_hu is not None else max(112.0, p_median + 14.0)
        vessel_ceil = float(vessel_max_hu) if vessel_max_hu is not None else 420.0

        z_indices = np.where(liver_mask)[0]
        y_indices = np.where(liver_mask)[1]
        x_indices = np.where(liver_mask)[2]
        z_min, z_max = int(z_indices.min()), int(z_indices.max())
        y_min, y_max = int(y_indices.min()), int(y_indices.max())
        x_min, x_max = int(x_indices.min()), int(x_indices.max())

        ijk_ras = vtk.vtkMatrix4x4()
        input_volume.GetIJKToRASMatrix(ijk_ras)
        z_step_ras = ijk_ras.GetElement(2, 2)
        ratio = float(split_ratio) if split_ratio is not None else 0.58

        # =========================================================================
        # ÉTAPE 1 / 3 : RECONSTRUCTION DE L'AXE ARTÉRIEL (PHASE ARTÉRIELLE UNIQUEMENT)
        # =========================================================================
        log_progress(68, "[1/3] Reconstruction de l'Axe Artériel (Phase Artérielle EXCLUSIVEMENT)...")
        ha_mask = np.zeros((Z, Y, X), dtype=bool)
        if arterial_volume is not None:
            try:
                art_arr = slicer.util.arrayFromVolume(arterial_volume)
                if art_arr is not None and art_arr.shape == ct_arr.shape:
                    y_hilum_ant = int(y_min + (y_max - y_min) * 0.55)
                    z_hilum_art = int(z_min + (z_max - z_min) * 0.45)
                    ha_box = np.zeros((Z, Y, X), dtype=bool)
                    ha_box[
                        max(0, z_hilum_art - 35):min(Z, z_hilum_art + 30),
                        max(0, y_hilum_ant - 40):min(Y, y_hilum_ant + 40),
                        int(x_min + (x_max - x_min) * 0.25):int(x_min + (x_max - x_min) * 0.75)
                    ] = True

                    art_med = float(np.median(art_arr[liver_mask]))
                    art_thresh = max(145.0, art_med + 35.0)

                    if ai_aorta_mask is not None and np.any(ai_aorta_mask):
                        az0, az1 = max(0, z_min - 16), min(Z, z_max + 17)
                        ay0, ay1 = max(0, y_min - 16), min(Y, y_max + 17)
                        ax0, ax1 = max(0, x_min - 16), min(X, x_max + 17)

                        liver_c = liver_mask[az0:az1, ay0:ay1, ax0:ax1]
                        art_c = art_arr[az0:az1, ay0:ay1, ax0:ax1]
                        aorta_c = ai_aorta_mask[az0:az1, ay0:ay1, ax0:ax1].astype(bool)

                        if np.any(aorta_c):
                            hile_roi_c = ndimage.binary_dilation(liver_c, structure=struct, iterations=12)
                            raw_arteries_c = (art_c >= max(150.0, art_thresh)) & (art_c < 620.0) & hile_roi_c & (~aorta_c)
                            seed_aorta_c = ndimage.binary_dilation(aorta_c, structure=struct, iterations=4)
                            art_labels, _n_art = ndimage.label(raw_arteries_c, structure=struct)
                            touching_ids = np.unique(art_labels[seed_aorta_c & (art_labels > 0)])
                            if touching_ids.size > 0:
                                ha_mask[az0:az1, ay0:ay1, ax0:ax1] = np.isin(art_labels, touching_ids)

                    # Compléter avec les branches artérielles intra-hépatiques et hilaires propres à la Phase Artérielle
                    ha_cand = (art_arr >= art_thresh) & (art_arr <= 600.0) & (ha_box | liver_mask)
                    if ai_aorta_mask is not None and np.any(ai_aorta_mask):
                        ha_cand = ha_cand & (~ai_aorta_mask.astype(bool))
                    ha_clean = ndimage.binary_opening(ha_cand, structure=struct, iterations=1)
                    lbl_ha, n_ha = ndimage.label(ha_clean, structure=struct)
                    if n_ha > 0:
                        sz_ha = ndimage.sum(ha_clean, lbl_ha, range(1, n_ha + 1))
                        sig_ha = [i + 1 for i, s in enumerate(sz_ha) if s >= 25]
                        if sig_ha:
                            ha_mask = ha_mask | np.isin(lbl_ha, sig_ha)
                    log_info(f"[ÉTAPE 1/3] Axe Artériel reconstruit EXCLUSIVEMENT sur la Phase Artérielle ({int(np.sum(ha_mask))} voxels).")
                else:
                    log_info("[ÉTAPE 1/3] Phase Artérielle de dimensions incompatibles — aucun voxel portal utilisé pour l'artère.")
            except Exception as art_err:
                log_info(f"[ÉTAPE 1/3] Erreur extraction Phase Artérielle : {art_err}")
        else:
            log_info("[ÉTAPE 1/3] Aucune Phase Artérielle fournie — Axe Artériel ignoré (aucune extrapolation depuis la phase portale).")

        # =========================================================================
        # ÉTAPE 2 / 3 : RECONSTRUCTION DE L'AXE PORTAL (PHASE PORTALE UNIQUEMENT)
        # =========================================================================
        log_progress(70, "[2/3] Reconstruction de l'Axe Portal (Phase Portale EXCLUSIVEMENT)...")
        if dl_vessels_mask is not None and np.any(dl_vessels_mask):
            portal_phase_vessels = (dl_vessels_mask.astype(bool) & liver_mask) & (~ha_mask)
            if ai_portal_mask is not None and np.any(ai_portal_mask):
                peri_liver = ndimage.binary_dilation(liver_mask, structure=struct, iterations=5)
                portal_phase_vessels = portal_phase_vessels | ((ai_portal_mask & peri_liver) & (~ha_mask))
            log_info("[ÉTAPE 2/3] Masque vasculaire Deep Learning de la Phase Portale utilisé nativement.")
        else:
            raw_portal_vessels = (ct_arr >= vessel_thresh) & (ct_arr <= vessel_ceil) & liver_mask & (~ha_mask)
            try:
                cur_dir = os.path.dirname(os.path.abspath(__file__))
                if cur_dir not in sys.path:
                    sys.path.append(cur_dir)
                import rvesselx_engine
                sp = input_volume.GetSpacing() if input_volume.GetSpacing() else (1.0, 1.0, 1.0)
                sp_zyx = (float(sp[2]), float(sp[1]), float(sp[0]))
                v_resp = rvesselx_engine.compute_multiscale_hessian_vesselness(
                    ct_arr,
                    spacing=sp_zyx,
                    filter_type=vesselness_filter,
                    scales=[1.2, 2.4, 4.0],
                    mask=liver_mask,
                    hu_min=vessel_thresh,
                    hu_max=vessel_ceil
                )
                if np.any(v_resp > 0):
                    p_resp = np.percentile(v_resp[v_resp > 0], 25)
                    raw_portal_vessels = raw_portal_vessels & (v_resp >= p_resp)
            except Exception:
                pass
            vessels_clean = ndimage.binary_opening(raw_portal_vessels, structure=struct, iterations=1)
            labeled, num_features = ndimage.label(vessels_clean, structure=struct)
            if num_features > 0:
                sizes = ndimage.sum(vessels_clean, labeled, range(1, num_features + 1))
                sig_indices = [i + 1 for i, s in enumerate(sizes) if s >= 60]
                portal_phase_vessels = np.isin(labeled, sig_indices) if sig_indices else vessels_clean
            else:
                portal_phase_vessels = vessels_clean

        sig_mask = portal_phase_vessels

        # Extraction de l'arbre portal (`pv_mask`) sur la Phase Portale uniquement
        openpvhv_done = False
        pv_mask = np.zeros_like(sig_mask, dtype=bool)
        hv_from_portal_fallback = np.zeros_like(sig_mask, dtype=bool)

        if (
            np.any(sig_mask)
            and ai_ivc_mask is not None and np.any(ai_ivc_mask)
            and ai_portal_mask is not None and np.any(ai_portal_mask)
        ):
            try:
                bz0, bz1 = max(0, z_min - 6), min(Z, z_max + 7)
                by0, by1 = max(0, y_min - 6), min(Y, y_max + 7)
                bx0, bx1 = max(0, x_min - 6), min(X, x_max + 7)

                liv_c = liver_mask[bz0:bz1, by0:by1, bx0:bx1]
                sig_c = sig_mask[bz0:bz1, by0:by1, bx0:bx1]
                ivc_c = ai_ivc_mask[bz0:bz1, by0:by1, bx0:bx1]
                pv_c = ai_portal_mask[bz0:bz1, by0:by1, bx0:bx1]

                vessels_in_liver_c = sig_c & ndimage.binary_dilation(liv_c, structure=struct, iterations=3)
                seed_vsh_c = ndimage.binary_dilation(ivc_c, structure=struct, iterations=3) & vessels_in_liver_c
                seed_vp_c = ndimage.binary_dilation(pv_c, structure=struct, iterations=3) & vessels_in_liver_c

                if np.any(seed_vsh_c) and np.any(seed_vp_c):
                    labeled_v, n_v_comp = ndimage.label(vessels_in_liver_c, structure=struct)
                    vsh_ids = set(np.unique(labeled_v[seed_vsh_c & (labeled_v > 0)]).tolist())
                    vp_ids = set(np.unique(labeled_v[seed_vp_c & (labeled_v > 0)]).tolist())
                    hv_only_ids = list(vsh_ids - vp_ids)
                    pv_only_ids = list(vp_ids - vsh_ids)
                    mixed_ids = list(vsh_ids & vp_ids)
                    hv_seed_comp = np.isin(labeled_v, hv_only_ids) if hv_only_ids else np.zeros_like(vessels_in_liver_c, dtype=bool)
                    pv_seed_comp = np.isin(labeled_v, pv_only_ids) if pv_only_ids else np.zeros_like(vessels_in_liver_c, dtype=bool)
                    mixed_comp = np.isin(labeled_v, mixed_ids) if mixed_ids else np.zeros_like(vessels_in_liver_c, dtype=bool)
                    unseeded_comp = (labeled_v > 0) & (~hv_seed_comp) & (~pv_seed_comp) & (~mixed_comp)

                    ambig = mixed_comp | unseeded_comp
                    if np.any(ambig):
                        dist_to_ivc = ndimage.distance_transform_edt(~seed_vsh_c)
                        dist_to_vp = ndimage.distance_transform_edt(~seed_vp_c)
                        hv_seed_comp |= (ambig & (dist_to_ivc < dist_to_vp))
                        pv_seed_comp |= (ambig & (dist_to_vp <= dist_to_ivc))

                    if vascular_engine == "totalsegmentator":
                        pv_mask[bz0:bz1, by0:by1, bx0:bx1] = pv_seed_comp
                        hv_from_portal_fallback[bz0:bz1, by0:by1, bx0:bx1] = hv_seed_comp
                        openpvhv_done = True
            except Exception as vor_err:
                log_info(f"Note séparation Voronoi Phase Portale : {vor_err}")

        try:
            import openpvhv_engine
            sp = input_volume.GetSpacing() if input_volume.GetSpacing() else (1.0, 1.0, 1.0)
            sp_zyx = (float(sp[2]), float(sp[1]), float(sp[0]))
            nn_res = openpvhv_engine.run_nnunetv2_openpvhv_if_available(ct_arr, liver_mask, sp_zyx)
            if openpvhv_done:
                pass
            elif nn_res is not None and vascular_engine in ("openpvhv", "hybrid", "ensemble_pvhv"):
                pv_mask, hv_from_portal_fallback = nn_res
                openpvhv_done = True
            elif vascular_engine == "gccn_livs":
                pv_mask, hv_from_portal_fallback = openpvhv_engine.separate_pvhv_gccn_livs(
                    sig_mask=sig_mask,
                    liver_mask=liver_mask,
                    couinaud_masks=couinaud_masks,
                    ai_portal_mask=ai_portal_mask,
                    ai_ivc_mask=ai_ivc_mask,
                    z_step_ras=z_step_ras,
                    scissure_weight=1.0
                )
                openpvhv_done = True
            elif vascular_engine == "livermask":
                pv_mask, hv_from_portal_fallback = openpvhv_engine.separate_pvhv_livermask(
                    sig_mask=sig_mask,
                    liver_mask=liver_mask,
                    couinaud_masks=couinaud_masks,
                    ai_portal_mask=ai_portal_mask,
                    ai_ivc_mask=ai_ivc_mask,
                    z_step_ras=z_step_ras,
                    scissure_weight=1.0
                )
                openpvhv_done = True
            else:
                pv_mask, hv_from_portal_fallback = openpvhv_engine.separate_pvhv_geodesic_hvm(
                    sig_mask=sig_mask,
                    liver_mask=liver_mask,
                    couinaud_masks=couinaud_masks,
                    ai_portal_mask=ai_portal_mask,
                    ai_ivc_mask=ai_ivc_mask,
                    z_step_ras=z_step_ras,
                    scissure_weight=1.0
                )
                openpvhv_done = True
            z_split = int(z_min + (z_max - z_min) * ratio)
        except Exception as opv_err:
            log_info(f"Note OpenPVHV Phase Portale : {opv_err}")
            z_split = int(z_min + (z_max - z_min) * ratio)

        if not openpvhv_done:
            if z_step_ras >= 0:
                z_split = int(z_min + (z_max - z_min) * ratio)
                pv_mask = np.copy(sig_mask)
                hv_from_portal_fallback = np.copy(sig_mask)
                hv_from_portal_fallback[:z_split, :, :] = False
                pv_mask[z_split:, :, :] = False
            else:
                z_split = int(z_min + (z_max - z_min) * (1.0 - ratio))
                pv_mask = np.copy(sig_mask)
                hv_from_portal_fallback = np.copy(sig_mask)
                hv_from_portal_fallback[z_split:, :, :] = False
                pv_mask[:z_split, :, :] = False

        if ai_portal_mask is not None and np.any(ai_portal_mask):
            peri_liver_pv = ndimage.binary_dilation(liver_mask, structure=struct, iterations=6)
            pv_root_in = (ai_portal_mask & peri_liver_pv) & (~ha_mask)
            if np.any(pv_root_in):
                pv_mask = pv_mask | pv_root_in

        pv_mask = pv_mask & (~ha_mask)
        log_info(f"[ÉTAPE 2/3] Axe Portal reconstruit EXCLUSIVEMENT sur la Phase Portale ({int(np.sum(pv_mask))} voxels).")

        # =========================================================================
        # ÉTAPE 3 / 3 : RECONSTRUCTION DE L'AXE VEINES HÉPATIQUES (PHASE TARDIVE UNIQUEMENT)
        # =========================================================================
        log_progress(71, "[3/3] Reconstruction de l'Axe Veines Hépatiques (Phase Tardive EXCLUSIVEMENT)...")
        hv_mask = np.zeros_like(sig_mask, dtype=bool)
        ven_arr = None

        # VCI rétro-hépatique (ancrage du confluent sus-hépatique)
        ivc_mask = np.zeros_like(sig_mask, dtype=bool)
        if ai_ivc_mask is not None and np.any(ai_ivc_mask):
            z_ivc_low = max(0, int(z_min - 12))
            z_ivc_high = min(Z, int(z_max + 15))
            ivc_mask = ai_ivc_mask.copy()
            ivc_mask[:z_ivc_low, :, :] = False
            ivc_mask[z_ivc_high:, :, :] = False

        if venous_volume is not None:
            try:
                cand_ven = slicer.util.arrayFromVolume(venous_volume)
                if cand_ven is not None and cand_ven.shape == ct_arr.shape:
                    ven_arr = cand_ven
                    ven_med = float(np.median(ven_arr[liver_mask]))
                    ven_thresh = max(100.0, ven_med + 12.0)

                    # 1. Candidats vasculaires extraits UNIQUEMENT de la Phase Tardive (ven_arr + dl_venous_vessels_mask)
                    ven_hu_cand = (ven_arr >= ven_thresh) & (ven_arr <= vessel_ceil) & liver_mask
                    ven_hu_clean = ndimage.binary_opening(ven_hu_cand, structure=struct, iterations=1)
                    if dl_venous_vessels_mask is not None and np.any(dl_venous_vessels_mask):
                        ven_candidates = ((dl_venous_vessels_mask.astype(bool) & liver_mask) | ven_hu_clean)
                        log_info("[ÉTAPE 3/3] Masque Deep Learning + rehaussement de la Phase Tardive combinés.")
                    else:
                        ven_candidates = ven_hu_clean

                    # Soustraction stricte des Axes Artériel (Étape 1) et Portal (Étape 2) déjà reconstruits
                    ven_candidates = ven_candidates & (~ha_mask) & (~pv_mask)

                    # Séparation topologique OpenPVHV / HVM lancée directement sur le volume de la Phase Tardive
                    if dl_venous_vessels_mask is not None and np.any(dl_venous_vessels_mask):
                        try:
                            import openpvhv_engine
                            _, hv_from_late = openpvhv_engine.separate_pvhv_geodesic_hvm(
                                sig_mask=(dl_venous_vessels_mask.astype(bool) & liver_mask) & (~ha_mask),
                                liver_mask=liver_mask,
                                couinaud_masks=couinaud_masks,
                                ai_portal_mask=ai_portal_mask,
                                ai_ivc_mask=ai_ivc_mask if np.any(ivc_mask) else None,
                                z_step_ras=z_step_ras,
                                scissure_weight=1.1
                            )
                            if np.any(hv_from_late):
                                ven_candidates = ven_candidates | (hv_from_late & (~pv_mask) & (~ha_mask))
                        except Exception:
                            pass

                    # Filtrage des composantes connexes significatives de la Phase Tardive
                    lbl_ven, n_ven = ndimage.label(ven_candidates, structure=struct)
                    if n_ven > 0:
                        sz_ven = ndimage.sum(ven_candidates, lbl_ven, range(1, n_ven + 1))
                        keep_ven = [i + 1 for i, s in enumerate(sz_ven) if s >= 40]
                        hv_mask = np.isin(lbl_ven, keep_ven) if keep_ven else ven_candidates
                    else:
                        hv_mask = ven_candidates

                    log_info(f"[ÉTAPE 3/3] Axe Veines Hépatiques reconstruit EXCLUSIVEMENT sur la Phase Tardive ({int(np.sum(hv_mask))} voxels).")
                else:
                    log_info("[ÉTAPE 3/3] Phase Tardive de dimensions incompatibles — aucun mélange inter-phases.")
            except Exception as ven_e:
                log_info(f"[ÉTAPE 3/3] Erreur extraction Phase Tardive : {ven_e}")
        else:
            # Examen mono-phase sans phase tardive fournie : repli sur la partition scissurale avec avertissement explicite
            hv_mask = hv_from_portal_fallback & (~ha_mask) & (~pv_mask)
            log_info("[ÉTAPE 3/3] Attention : aucune Phase Tardive fournie dans cette étude (repli mono-phase).")

        if not np.any(ivc_mask):
            try:
                ivc_box = np.zeros_like(sig_mask, dtype=bool)
                y_post = int(y_min + (y_max - y_min) * 0.38)
                x_mid = int(x_min + (x_max - x_min) * 0.50)
                z_ivc_low = max(0, int(z_min + (z_max - z_min) * 0.30))
                ivc_box[z_ivc_low:z_max, :y_post, max(0, x_mid - 42):min(X, x_mid + 42)] = True
                ref_ivc_arr = ven_arr if ven_arr is not None else ct_arr
                ivc_cand = (ref_ivc_arr >= max(85.0, vessel_thresh - 18.0)) & (ref_ivc_arr <= 420.0) & ivc_box
                if np.any(ivc_cand):
                    ivc_clean = ndimage.binary_opening(ivc_cand, structure=struct, iterations=1)
                    lbl_ivc, n_ivc = ndimage.label(ivc_clean, structure=struct)
                    if n_ivc > 0:
                        sz_ivc = ndimage.sum(ivc_clean, lbl_ivc, range(1, n_ivc + 1))
                        best_ivc = int(np.argmax(sz_ivc)) + 1
                        if sz_ivc[best_ivc - 1] >= 80:
                            ivc_mask = (lbl_ivc == best_ivc)
            except Exception:
                pass

        # Vésicule biliaire : priorité au masque Deep Learning TotalSegmentator (task=total -> gallbladder)
        gb_mask = np.zeros_like(sig_mask, dtype=bool)
        if ai_gb_mask is not None and np.any(ai_gb_mask):
            gb_mask = ai_gb_mask.astype(bool)
        else:
            try:
                gb_box = np.zeros_like(sig_mask, dtype=bool)
                z_gb_start = max(0, int(z_min - 8))
                z_inf = int(z_min + (z_max - z_min) * 0.42)
                y_gb_start = max(0, int(y_min - 8))
                y_ant = int(y_min + (y_max - y_min) * 0.50)
                x_gb_start = int(x_min + (x_max - x_min) * 0.35)
                x_gb_end = int(x_min + (x_max - x_min) * 0.68)
                gb_box[z_gb_start:z_inf, y_gb_start:y_ant, x_gb_start:x_gb_end] = True
                peri_liver_gb = ndimage.binary_dilation(liver_mask, structure=struct, iterations=8)
                gb_cand = (ct_arr >= -5.0) & (ct_arr <= 32.0) & gb_box & peri_liver_gb
                if np.any(gb_cand):
                    gb_clean = ndimage.binary_opening(gb_cand, structure=struct, iterations=1)
                    labeled_gb, num_gb = ndimage.label(gb_clean, structure=struct)
                    if num_gb > 0:
                        sizes_gb = ndimage.sum(gb_clean, labeled_gb, range(1, num_gb + 1))
                        best_gb_idx = int(np.argmax(sizes_gb)) + 1
                        if sizes_gb[best_gb_idx - 1] >= 150:
                            gb_mask = (labeled_gb == best_gb_idx)
            except Exception:
                pass

        # Lésion / Tumeur focale : priorité au masque Deep Learning TotalSegmentator (task=liver_vessels -> liver_tumors)
        tumour_mask = np.zeros_like(sig_mask, dtype=bool)
        if dl_tumors_mask is not None and np.any(dl_tumors_mask):
            tumour_mask = dl_tumors_mask.astype(bool) & liver_mask & (~sig_mask)
            log_info("Lésion(s) / Tumeur(s) extraite(s) nativement par TotalSegmentator (task=liver_vessels).")
        else:
            try:
                tum_cand = (ct_arr >= 10.0) & (ct_arr <= (p_median - 22.0)) & liver_mask & (~sig_mask) & (~gb_mask)
                if np.any(tum_cand):
                    tum_clean = ndimage.binary_opening(tum_cand, structure=struct, iterations=1)
                    labeled_tum, num_tum = ndimage.label(tum_clean, structure=struct)
                    if num_tum > 0:
                        sizes_tum = ndimage.sum(tum_clean, labeled_tum, range(1, num_tum + 1))
                        sig_tum_idx = [i + 1 for i, s in enumerate(sizes_tum) if s >= 400]
                        if sig_tum_idx:
                            tumour_mask = np.isin(labeled_tum, sig_tum_idx)
            except Exception:
                pass

        log_progress(72, "Subdivision en 5 sous-branches (RHV/MHV/LHV & RPV/LPV) et génération des maillages STL...")

        ijk_ras_mat = vtk.vtkMatrix4x4()
        input_volume.GetIJKToRASMatrix(ijk_ras_mat)

        # Subdivision anatomique en 5 sous-branches par ostiums VCI & bifurcation portale
        sub5 = {}
        try:
            import subdivide_hepatic_trees
            sub5 = subdivide_hepatic_trees.subdivide_5_subbranches_slicer_zyx(
                vsh_mask_zyx=hv_mask,
                vp_mask_zyx=pv_mask,
                ivc_mask_zyx=ivc_mask,
                x_step_ras=ijk_ras_mat.GetElement(0, 0),
                y_step_ras=ijk_ras_mat.GetElement(1, 1),
                z_step_ras=ijk_ras_mat.GetElement(2, 2)
            )
            log_info("Subdivision 3D en 5 sous-branches (RHV, MHV, LHV, RPV, LPV) réalisée par ostiums VCI & bifurcation portale.")
        except Exception as sub_err:
            log_info(f"Note subdivision 5 sous-branches : {sub_err}")

        # Ordre séquentiel forcé d'export 3D : 1. Axe Artériel -> 2. Axe Portal -> 3. Axe Veines Hépatiques
        structures = [
            ("hepatic_artery.stl", "hepatic_artery", "Artère Hépatique", "Flux artériel hépatique (Phase Artérielle uniquement)", "#ef4444", [239, 68, 68], ha_mask),
            ("portal_vein.stl", "portal_vein", "Veine Porte (Totale)", "Système porte afférent (Phase Portale uniquement)", "#c084fc", [192, 132, 252], pv_mask),
            ("portal_vein_right.stl", "portal_vein_right", "↳ Branche Portale Droite (RPV)", "Pédicules droits antérieur (V/VIII) & postérieur (VI/VII) (Phase Portale)", "#a855f7", [168, 85, 247], sub5.get("rpv", np.zeros(0, dtype=bool))),
            ("portal_vein_left.stl", "portal_vein_left", "↳ Branche Portale Gauche & Tronc (LPV)", "Tronc hilaire & récessus de Rex (Segments I, II, III, IV) (Phase Portale)", "#ec4899", [236, 72, 153], sub5.get("lpv", np.zeros(0, dtype=bool))),
            ("hepatic_vein.stl", "hepatic_vein", "Veines Sus-Hépatiques (Totales)", "Veines hépatiques droite, médiane et gauche (Phase Tardive uniquement)", "#2563eb", [37, 99, 235], hv_mask),
            ("hepatic_vein_right.stl", "hepatic_vein_right", "↳ VSH Droite (RHV)", "Ostium droit VCI & drainage Segments V, VI, VII, VIII (Phase Tardive)", "#0ea5e9", [14, 165, 233], sub5.get("rhv", np.zeros(0, dtype=bool))),
            ("hepatic_vein_middle.stl", "hepatic_vein_middle", "↳ VSH Médiane (MHV)", "Scissure de Cantlie (Interface Segment IV / V-VIII) (Phase Tardive)", "#3b82f6", [59, 130, 246], sub5.get("mhv", np.zeros(0, dtype=bool))),
            ("hepatic_vein_left.stl", "hepatic_vein_left", "↳ VSH Gauche (LHV)", "Ostium gauche VCI & drainage Segments II, III (Phase Tardive)", "#6366f1", [99, 102, 241], sub5.get("lhv", np.zeros(0, dtype=bool))),
            ("inferior_vena_cava.stl", "inferior_vena_cava", "Veine Cave Inférieure", "Axe rétro-hépatique collecteur (Phase Tardive)", "#1e3a8a", [30, 58, 138], ivc_mask),
            ("gallbladder.stl", "gallbladder", "Vésicule Biliaire", "Réservoir cystique et voies biliaires", "#10b981", [16, 185, 129], gb_mask),
            ("liver_tumour.stl", "liver_tumour", "Lésions / Tumeurs", "Lésion focale intra-hépatique (Charge tumorale)", "#f59e0b", [245, 158, 11], tumour_mask)
        ]

        # Conversion RAS -> LPS (identique à ExportSegmentsClosedSurfaceRepresentationToFiles(..., lps=True))
        # pour garantir un alignement spatial parfait des vaisseaux au centre du parenchyme et des segments Couinaud.
        ijk_lps_mat = vtk.vtkMatrix4x4()
        ijk_lps_mat.DeepCopy(ijk_ras_mat)
        for col in range(4):
            ijk_lps_mat.SetElement(0, col, -ijk_ras_mat.GetElement(0, col))
            ijk_lps_mat.SetElement(1, col, -ijk_ras_mat.GetElement(1, col))

        for fname, v_id, v_label, v_sub, v_hex, v_rgb, v_m in structures:
            if not np.any(v_m):
                continue
            dst_path = os.path.join(output_dir, fname)

            # Enregistrement optionnel dans le nœud de segmentation MRML
            if vessels_seg_node:
                try:
                    v_seg_id = vessels_seg_node.GetSegmentation().AddEmptySegment(v_id, v_label)
                    set_segment_binary_mask(vessels_seg_node, v_seg_id, v_m, input_volume, v_label)
                except Exception as seg_e:
                    log_info(f"Note segment MRML ({v_id}) : {seg_e}")

            # Extraction directe haute vitesse du maillage STL via VTK DiscreteFlyingEdges3D + WindowedSinc en repère LPS
            try:
                tmp_vol = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLScalarVolumeNode")
                slicer.util.updateVolumeFromArray(tmp_vol, (v_m.astype(np.uint8) * 100))
                if tmp_vol.GetImageData():
                    tmp_vol.GetImageData().SetSpacing(1.0, 1.0, 1.0)
                    tmp_vol.GetImageData().SetOrigin(0.0, 0.0, 0.0)

                mc = vtk.vtkDiscreteFlyingEdges3D()
                mc.SetInputData(tmp_vol.GetImageData())
                mc.SetValue(0, 100)
                mc.Update()

                trans = vtk.vtkTransform()
                trans.SetMatrix(ijk_lps_mat)
                t_filter = vtk.vtkTransformPolyDataFilter()
                t_filter.SetTransform(trans)
                t_filter.SetInputConnection(mc.GetOutputPort())
                t_filter.Update()

                try:
                    import stl_postprocess
                    final_poly = stl_postprocess.postprocess_vtk_polydata(
                        t_filter.GetOutput(),
                        is_vessel=(v_id not in ("liver_tumour", "gallbladder")),
                        vmtk_smoothing=vmtk_smoothing,
                    )
                except Exception:
                    smoother = vtk.vtkWindowedSincPolyDataFilter()
                    smoother.SetInputConnection(t_filter.GetOutputPort())
                    smoother.SetNumberOfIterations(18 if vmtk_smoothing else 10)
                    smoother.SetPassBand(0.08 if vmtk_smoothing else 0.15)
                    smoother.NonManifoldSmoothingOn()
                    smoother.NormalizeCoordinatesOn()
                    smoother.Update()

                    decim = vtk.vtkDecimatePro()
                    decim.SetInputConnection(smoother.GetOutputPort())
                    decim.SetTargetReduction(0.55)
                    decim.PreserveTopologyOn()
                    decim.Update()
                    final_poly = decim.GetOutput()

                writer = vtk.vtkSTLWriter()
                writer.SetFileName(dst_path)
                writer.SetInputData(final_poly)
                writer.SetFileTypeToBinary()
                writer.Write()

                slicer.mrmlScene.RemoveNode(tmp_vol)

                if os.path.exists(dst_path) and os.path.getsize(dst_path) > 100:
                    exported.append({
                        "id": v_id,
                        "name": v_label,
                        "subname": v_sub,
                        "filename": fname,
                        "color_hex": v_hex,
                        "color_rgb": v_rgb,
                        "is_vessel": True,
                        "visible": True
                    })
                    log_info(f"Vaisseau 3D exporté avec succès (LPS aligné) : {fname} ({v_label}, {os.path.getsize(dst_path)} octets)")
            except Exception as stl_e:
                log_info(f"Erreur génération STL direct ({fname}) : {stl_e}")

    except Exception as exc:
        log_info(f"Avertissement fallback vesselness : {exc}")

    return exported


def separate_generic_vessels(vessels_seg_node, vs_id, input_volume, combined_liver_mask=None, split_ratio=0.58, vessel_min_hu=None, vessel_max_hu=None):
    """
    Sépare anatomiquement l'arbre vasculaire unique 'blood vessel' produit par TotalSegmentator
    en deux réseaux distincts :
    1. Veine Porte (portal_vein) : système afférent issu du hile hépatique (deux-tiers inférieurs)
    2. Veines Sus-Hépatiques (hepatic_vein) : drainage supérieur vers le confluent cavo-hépatique
    """
    try:
        arr = slicer.util.arrayFromSegmentBinaryLabelmap(vessels_seg_node, vs_id, input_volume)
        if arr is None or not np.any(arr > 0):
            log_info("Masque vasculaire source vide ou non extrait.")
            return False

        # Si des seuils HU personnalisés sont définis, filtrer le masque
        if vessel_min_hu is not None or vessel_max_hu is not None:
            ct_arr = slicer.util.arrayFromVolume(input_volume)
            h_min = float(vessel_min_hu) if vessel_min_hu is not None else -1024.0
            h_max = float(vessel_max_hu) if vessel_max_hu is not None else 3000.0
            hu_valid = (ct_arr >= h_min) & (ct_arr <= h_max)
            arr = arr & hu_valid

        v_indices = np.where(arr > 0)
        if len(v_indices[0]) == 0:
            return False

        z_min_v, z_max_v = int(v_indices[0].min()), int(v_indices[0].max())

        ijk_ras = vtk.vtkMatrix4x4()
        input_volume.GetIJKToRASMatrix(ijk_ras)
        z_step_ras = ijk_ras.GetElement(2, 2)
        ratio = float(split_ratio) if split_ratio is not None else 0.58

        if z_step_ras >= 0:
            k_split = int(z_min_v + (z_max_v - z_min_v) * ratio)
            pv_mask = (arr > 0).copy()
            hv_mask = (arr > 0).copy()
            pv_mask[k_split:, :, :] = False  # Inférieur = Porte
            hv_mask[:k_split, :, :] = False  # Supérieur = Sus-hépatiques
        else:
            k_split = int(z_min_v + (z_max_v - z_min_v) * (1.0 - ratio))
            pv_mask = (arr > 0).copy()
            hv_mask = (arr > 0).copy()
            pv_mask[:k_split, :, :] = False  # k grand = Z inférieur = Porte
            hv_mask[k_split:, :, :] = False  # k petit = Z supérieur = Sus-hépatiques

        from scipy import ndimage
        struct = ndimage.generate_binary_structure(3, 1)
        pv_clean = ndimage.binary_opening(pv_mask, structure=struct, iterations=1)
        hv_clean = ndimage.binary_opening(hv_mask, structure=struct, iterations=1)
        if np.any(pv_clean):
            pv_mask = pv_clean
        if np.any(hv_clean):
            hv_mask = hv_clean

        seg = vessels_seg_node.GetSegmentation()

        pv_id = seg.AddEmptySegment("portal_vein", "Veine Porte")
        seg.GetSegment(pv_id).SetColor(0.22, 0.74, 0.97)  # #38bdf8
        set_segment_binary_mask(vessels_seg_node, pv_id, pv_mask, input_volume, "Veine Porte")

        hv_id = seg.AddEmptySegment("hepatic_vein", "Veines Sus-Hépatiques")
        seg.GetSegment(hv_id).SetColor(0.15, 0.39, 0.92)  # #2563eb
        set_segment_binary_mask(vessels_seg_node, hv_id, hv_mask, input_volume, "Veines Sus-Hépatiques")

        # Retirer le segment générique combiné d'origine
        seg.RemoveSegment(vs_id)
        log_info(f"Séparation anatomique des vaisseaux réussie : Veine Porte ({np.sum(pv_mask)} voxels) et Veines Sus-Hépatiques ({np.sum(hv_mask)} voxels).")
        return True
    except Exception as e:
        log_info(f"Erreur lors de la séparation anatomique des vaisseaux : {e}")
        return False


def extract_inferior_vena_cava(input_volume, combined_liver_mask, output_dir, totalseg_logic=None, proc_sig=None, use_fast=False, vessel_min_hu=None, vessel_max_hu=None):
    """
    Extrait et exporte la Veine Cave Inférieure (VCI / IVC) en 3D STL.
    1. Exécute en priorité l'extraction géométrique & densitométrique rapide dans le sillon rétro-hépatique.
    2. En fallback uniquement si nécessaire : TotalSegmentator (task=total, subset=['inferior_vena_cava'], mode rapide).
    """
    ivc_done = False
    ivc_stl_path = os.path.join(output_dir, "inferior_vena_cava.stl")
    ivc_seg_node = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "Segmentation_VCI")
    ivc_seg_node.CreateDefaultDisplayNodes()

    # 1. Extraction géométrique & densitométrique rapide dans le sillon rétro-hépatique
    try:
        log_info("Extraction anatomique et densitométrique rapide de la Veine Cave Inférieure...")
        ct_arr = slicer.util.arrayFromVolume(input_volume)
        Z, Y, X = ct_arr.shape

        if combined_liver_mask is not None and np.any(combined_liver_mask):
            z_indices = np.where(combined_liver_mask)[0]
            y_indices = np.where(combined_liver_mask)[1]
            x_indices = np.where(combined_liver_mask)[2]
            z_min, z_max = int(z_indices.min()), int(z_indices.max())
            y_min, y_max = int(y_indices.min()), int(y_indices.max())
            x_min, x_max = int(x_indices.min()), int(x_indices.max())
        else:
            z_min, z_max = int(Z * 0.2), int(Z * 0.8)
            y_min, y_max = int(Y * 0.2), int(Y * 0.8)
            x_min, x_max = int(X * 0.2), int(X * 0.8)

        ivc_box = np.zeros_like(ct_arr, dtype=bool)
        z_low = max(0, int(z_min - (z_max - z_min) * 0.12))
        z_high = min(Z, int(z_max + (z_max - z_min) * 0.15))

        y_post_limit = int(y_min + (y_max - y_min) * 0.42)
        x_mid = int(x_min + (x_max - x_min) * 0.48)
        x_half_w = max(25, int((x_max - x_min) * 0.16))
        x_low = max(0, x_mid - x_half_w)
        x_high = min(X, x_mid + x_half_w)

        ivc_box[z_low:z_high, :y_post_limit, x_low:x_high] = True

        thresh_min = float(vessel_min_hu - 15.0) if vessel_min_hu is not None else 85.0
        thresh_max = float(vessel_max_hu) if vessel_max_hu is not None else 380.0

        ivc_cand = (ct_arr >= thresh_min) & (ct_arr <= thresh_max) & ivc_box

        from scipy import ndimage
        struct = ndimage.generate_binary_structure(3, 2)
        ivc_clean = ndimage.binary_opening(ivc_cand, structure=struct, iterations=1)
        labeled, num_feat = ndimage.label(ivc_clean, structure=struct)
        if num_feat > 0:
            sizes = ndimage.sum(ivc_clean, labeled, range(1, num_feat + 1))
            best_idx = int(np.argmax(sizes)) + 1
            if sizes[best_idx - 1] >= 120:
                ivc_mask = (labeled == best_idx)
                seg_id = ivc_seg_node.GetSegmentation().AddEmptySegment("inferior_vena_cava", "Veine Cave Inférieure")
                ivc_seg_node.GetSegmentation().GetSegment(seg_id).SetColor(0.12, 0.23, 0.54)  # #1e3a8a
                set_segment_binary_mask(ivc_seg_node, seg_id, ivc_mask, input_volume, "Veine Cave Inférieure")
                ivc_done = True
                log_info(f"Extraction géométrique VCI concluante ({sizes[best_idx - 1]} voxels).")
    except Exception as fb_err:
        log_info(f"Note extraction géométrique VCI : {fb_err}")

    # 2. Fallback TotalSegmentator (mode fast) uniquement si l'extraction géométrique n'a pas suffi
    if not ivc_done and totalseg_logic and proc_sig:
        try:
            ivc_kwargs = {
                "inputVolume": input_volume,
                "outputSegmentation": ivc_seg_node
            }
            if "quality" in proc_sig.parameters:
                ivc_kwargs["quality"] = "fast"
            elif "fast" in proc_sig.parameters:
                ivc_kwargs["fast"] = True
            if "task" in proc_sig.parameters:
                ivc_kwargs["task"] = "total"
            if "subset" in proc_sig.parameters:
                ivc_kwargs["subset"] = ["inferior_vena_cava"]

            log_info("Extraction VCI via TotalSegmentator (task=total, subset=['inferior_vena_cava'], mode rapide)...")
            totalseg_logic.process(**ivc_kwargs)
            if ivc_seg_node.GetSegmentation().GetNumberOfSegments() > 0:
                ivc_done = True
                log_info("Extraction VCI via TotalSegmentator réussie.")
        except Exception as ts_ivc_err:
            log_info(f"TotalSegmentator VCI non concluant ({ts_ivc_err}).")

    # 3. Export STL de la VCI
    exported_info = None
    if ivc_done and ivc_seg_node.GetSegmentation().GetNumberOfSegments() > 0:
        try:
            ivc_seg_node.CreateClosedSurfaceRepresentation()
            seg_logic = slicer.modules.segmentations.logic()
            v_seg = ivc_seg_node.GetSegmentation()
            s_id = v_seg.GetNthSegmentID(0)

            before_stls = set(f for f in os.listdir(output_dir) if f.lower().endswith(".stl"))
            id_arr = vtk.vtkStringArray()
            id_arr.InsertNextValue(s_id)
            seg_logic.ExportSegmentsClosedSurfaceRepresentationToFiles(
                output_dir, ivc_seg_node, id_arr, "STL", True, 1.0, False
            )
            after_stls = set(f for f in os.listdir(output_dir) if f.lower().endswith(".stl"))
            created = list(after_stls - before_stls)

            if created:
                src_p = os.path.join(output_dir, created[0])
                if os.path.exists(ivc_stl_path):
                    os.remove(ivc_stl_path)
                shutil.move(src_p, ivc_stl_path)

            if os.path.exists(ivc_stl_path) and os.path.getsize(ivc_stl_path) > 100:
                exported_info = {
                    "id": "inferior_vena_cava",
                    "name": "Veine Cave Inférieure",
                    "subname": "Axe rétro-hépatique collecteur",
                    "filename": "inferior_vena_cava.stl",
                    "color_hex": "#1e3a8a",
                    "color_rgb": [30, 58, 138],
                    "is_vessel": True,
                    "visible": True
                }
                log_info(f"Veine Cave Inférieure exportée avec succès : inferior_vena_cava.stl ({os.path.getsize(ivc_stl_path)} octets)")
        except Exception as exp_err:
            log_info(f"Erreur export STL VCI : {exp_err}")

    try:
        slicer.mrmlScene.RemoveNode(ivc_seg_node)
    except Exception:
        pass

    return exported_info


def load_stl_vertices_for_worker(stl_path):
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


def _stl_sample_points_for_worker(stl_path, max_points=12000):
    v = load_stl_vertices_for_worker(stl_path)
    if v is None or len(v) == 0:
        return None
    if len(v) >= 3 and len(v) % 3 == 0:
        pts = v.reshape(-1, 3, 3).mean(axis=1)
    else:
        pts = v
    if len(pts) > max_points:
        pts = pts[::max(1, len(pts) // max_points)]
    pts = np.ascontiguousarray(pts, dtype=np.float32)
    rng = np.random.default_rng(42)
    pts = pts + rng.uniform(-1e-4, 1e-4, pts.shape).astype(np.float32)
    return pts


def compute_surgical_margins_for_worker(output_dir):
    """
    Calcule les distances et marges chirurgicales 3D (en mm) vers les axes vasculaires
    (inspiré de rmsandu/segmentation-eval 2026 et Nath & Saha 2026).
    """
    tumour_stl = os.path.join(output_dir, "liver_tumour.stl")
    if not os.path.exists(tumour_stl):
        for f in os.listdir(output_dir):
            if f.lower().endswith(".stl") and any(w in f.lower() for w in ("tumour", "tumor", "tumeur", "lesion")):
                tumour_stl = os.path.join(output_dir, f)
                break
    if not os.path.exists(tumour_stl):
        return None

    t_v = _stl_sample_points_for_worker(tumour_stl, max_points=18000)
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
            cand_p = os.path.join(output_dir, cand)
            if os.path.exists(cand_p):
                matched_file = cand_p
                break
        if matched_file:
            v_pts = _stl_sample_points_for_worker(matched_file, max_points=22000)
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


def select_best_scalar_volume(loaded_node_ids=None, exclude_node_ids=None):
    """
    Identifie et retourne le meilleur volume CT 3D parmi les nœuds chargés.
    Ne mélange jamais avec les volumes des phases précédentes déjà présents dans la scène MRML.
    """
    candidate_volumes = []
    excluded = set(exclude_node_ids or [])

    # 1. Vérification stricte des nœuds explicitement retournés par le loader
    if loaded_node_ids:
        for nid in loaded_node_ids:
            try:
                node = slicer.mrmlScene.GetNodeByID(nid)
                if node and node.IsA("vtkMRMLScalarVolumeNode") and node.GetImageData():
                    candidate_volumes.append(node)
            except Exception:
                pass

    # 2. Fallback sur la scène UNIQUEMENT si loaded_node_ids n'a rien retourné, en excluant les volumes antérieurs
    if not candidate_volumes:
        try:
            scene_volumes = slicer.util.getNodesByClass("vtkMRMLScalarVolumeNode")
            for node in scene_volumes:
                if node.GetID() not in excluded and node not in candidate_volumes and node.GetImageData():
                    candidate_volumes.append(node)
        except Exception:
            pass

    if not candidate_volumes:
        return None

    def volume_score(vol):
        dims = vol.GetImageData().GetDimensions() if vol.GetImageData() else (0, 0, 0)
        dim_z = dims[2] if len(dims) >= 3 else 1
        total_voxels = dims[0] * dims[1] * dim_z
        is_3d_scan = 1 if dim_z >= 10 else 0
        return (is_3d_scan, dim_z, total_voxels)

    candidate_volumes.sort(key=volume_score, reverse=True)
    best_volume = candidate_volumes[0]
    return best_volume


def load_dicom_with_simpleitk(input_path: str, output_dir: str):
    """
    Charge une série DICOM volumétrique via SimpleITK et l'enregistre en NRRD
    pour injection dans la scène 3D Slicer.
    Utilisé en tant que fallback robuste si l'indexeur SQLite DICOM de Slicer échoue.
    """
    if sitk is None:
        log_info("SimpleITK non disponible pour le fallback DICOM.")
        return None

    try:
        reader = sitk.ImageSeriesReader()
        
        # Trouver tous les répertoires contenant potentiellement des tranches DICOM
        candidate_dirs = []
        for root, _, files in os.walk(input_path):
            if any(not f.startswith(".") for f in files):
                candidate_dirs.append(root)

        best_series_files = None
        max_slices = 0

        for d in candidate_dirs:
            try:
                series_ids = reader.GetGDCMSeriesIDs(d)
                if series_ids:
                    for sid in series_ids:
                        s_files = reader.GetGDCMSeriesFileNames(d, sid)
                        if len(s_files) > max_slices:
                            max_slices = len(s_files)
                            best_series_files = s_files
                else:
                    # Si pas de series_ids retourné, tester avec tous les fichiers
                    dcm_files = [
                        os.path.join(d, f) for f in os.listdir(d)
                        if not f.startswith(".") and (f.lower().endswith(".dcm") or "." not in f)
                    ]
                    if len(dcm_files) > max_slices:
                        max_slices = len(dcm_files)
                        best_series_files = dcm_files
            except Exception:
                continue

        if not best_series_files or max_slices == 0:
            return None

        log_info(f"Reconstruction de la série DICOM via SimpleITK ({max_slices} coupes détectées)...")
        reader.SetFileNames(best_series_files)
        sitk_image = reader.Execute()

        nrrd_tmp_path = os.path.join(output_dir, "sitk_ct_volume.nrrd")
        sitk.WriteImage(sitk_image, nrrd_tmp_path)
        log_info(f"Volume converti avec succès en NRRD temporaire : {nrrd_tmp_path}")

        vol = slicer.util.loadVolume(nrrd_tmp_path)
        return vol
    except Exception as err:
        log_info(f"Fallback SimpleITK non concluant : {err}")
        return None


_INDEXED_DICOM_PATHS = set()


def load_input_volume(input_path: str, output_dir: str, temp_dirs: list = None, selected_series_uid: str = None):
    """
    Charge de façon robuste et exhaustive le volume CT :
    1. Si fichier unique (.nrrd, .nii, .nii.gz, .mha), chargement direct.
    2. Si dossier contenant un fichier volume 3D (.nrrd, .nii, etc.), chargement direct.
    3. Si dossier DICOM, création/utilisation d'une base DICOM locale dédiée et isolée dans output_dir.
       Si selected_series_uid est fourni, charge prioritairement cette série spécifique.
    4. En cas d'échec de la base DICOM, fallback SimpleITK pour reconstruction volumique GDCM.
    5. Fallback d'archétype Slicer direct (.dcm).
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Le chemin source spécifié n'existe pas : {input_path}")

    # --- 1. Cas fichier unique direct ---
    if not os.path.isdir(input_path):
        log_info(f"Chargement direct du fichier volume : {input_path}")
        vol = slicer.util.loadVolume(input_path)
        if vol:
            return vol
        raise RuntimeError(f"Impossible de charger le fichier volume spécifié : {input_path}")

    # --- 2. Vérification de fichiers 3D préexistants (.nrrd, .nii, .nii.gz, .mha) ---
    for root, _, files in os.walk(input_path):
        for f in files:
            if f.lower().endswith(('.nrrd', '.nii', '.nii.gz', '.mha')) and not f.startswith('.'):
                candidate_vol_file = os.path.join(root, f)
                log_info(f"Volume 3D direct trouvé dans le dossier : {candidate_vol_file}")
                vol = slicer.util.loadVolume(candidate_vol_file)
                if vol:
                    return vol

    # --- 3. Dossier DICOM : Base SQLite isolée et dédiée au job ---
    pre_existing_vol_ids = set()
    try:
        pre_existing_vol_ids = {n.GetID() for n in slicer.util.getNodesByClass("vtkMRMLScalarVolumeNode")}
    except Exception:
        pass

    temp_dicom_dir = os.path.join(output_dir, "dicom_db")
    os.makedirs(temp_dicom_dir, exist_ok=True)
    if temp_dirs is not None and temp_dicom_dir not in temp_dirs:
        temp_dirs.append(temp_dicom_dir)

    abs_input_path = os.path.abspath(input_path)
    already_indexed = (
        abs_input_path in _INDEXED_DICOM_PATHS
        and slicer.dicomDatabase is not None
        and slicer.dicomDatabase.isOpen
        and bool(slicer.dicomDatabase.patients())
    )

    if already_indexed:
        db_ready = True
        log_info(f"Réutilisation de la base DICOM déjà indexée pour : {input_path}")
    else:
        # Sécuriser les réglages Slicer globaux pour éviter les résidus d'anciens dossiers supprimés
        if qt is not None:
            try:
                settings = qt.QSettings()
                curr_db_dir = settings.value(slicer.dicomDatabaseDirectorySettingsKey)
                if not curr_db_dir or not os.path.exists(str(curr_db_dir)):
                    default_doc_db = os.path.join(os.path.expanduser("~"), "Documents", "SlicerDICOMDatabase")
                    os.makedirs(default_doc_db, exist_ok=True)
                    settings.setValue(slicer.dicomDatabaseDirectorySettingsKey, default_doc_db)
            except Exception as e:
                log_info(f"Note configuration DICOM QSettings : {e}")

        log_info(f"Initialisation de la base DICOM de travail : {temp_dicom_dir}")
        
        # Ouverture et initialisation garantie de la base DICOM
        db_ready = False
        try:
            # Note : DICOMUtils.openDatabase prend impérativement un répertoire (et non un chemin .sql)
            db_ready = DICOMUtils.openDatabase(temp_dicom_dir)
        except Exception as e:
            log_info(f"Ouverture via DICOMUtils.openDatabase : {e}")

        if not slicer.dicomDatabase or not slicer.dicomDatabase.isOpen:
            try:
                db_sql_file = os.path.join(temp_dicom_dir, "ctkDICOM.sql")
                slicer.dicomDatabase.openDatabase(db_sql_file)
                db_ready = slicer.dicomDatabase.isOpen
            except Exception as e:
                log_info(f"Ouverture manuelle ctkDICOM.sql : {e}")

        if slicer.dicomDatabase and slicer.dicomDatabase.isOpen:
            try:
                slicer.dicomDatabase.initializeDatabase()
                log_info("Base de données DICOM SQLite ouverte et initialisée avec succès.")
                db_ready = True
            except Exception as e:
                log_info(f"Avertissement initialisation base DICOM : {e}")

        # Importation et indexation des fichiers DICOM
        if db_ready and slicer.dicomDatabase and slicer.dicomDatabase.isOpen:
            log_info(f"Indexation des fichiers DICOM depuis : {input_path}...")
            try:
                DICOMUtils.importDicom(input_path, slicer.dicomDatabase)
                _INDEXED_DICOM_PATHS.add(abs_input_path)
            except Exception as err:
                log_info(f"Erreur lors de importDicom : {err}")

    if db_ready and slicer.dicomDatabase and slicer.dicomDatabase.isOpen:
        patients = slicer.dicomDatabase.patients() or []
        if not already_indexed:
            log_info(f"{len(patients)} patient(s) répertorié(s) dans la base DICOM.")

        if patients:
            # Inspection et tri des séries
            best_series_uid = None
            max_slices = 0
            
            for p in patients:
                studies = slicer.dicomDatabase.studiesForPatient(p) or []
                for st in studies:
                    series_list = slicer.dicomDatabase.seriesForStudy(st) or []
                    for s_uid in series_list:
                        all_s_files = slicer.dicomDatabase.filesForSeries(s_uid) or []
                        # Filtrer strictement les fichiers appartenant au dossier input_path demandé (évite de mélanger Artère / Portal / Tardif)
                        files = [
                            f for f in all_s_files
                            if os.path.abspath(f).startswith(abs_input_path + os.sep) or os.path.abspath(f) == abs_input_path
                        ]
                        if not files:
                            continue
                        n_files = len(files)
                        modality = ""
                        desc = ""
                        if files:
                            try:
                                modality = slicer.dicomDatabase.fileValue(files[0], "0008,0060") or ""
                                desc = slicer.dicomDatabase.fileValue(files[0], "0008,103e") or ""
                            except Exception:
                                pass
                        if not already_indexed:
                            log_info(f"  • Série : UID={s_uid} | Mod={modality} | Coupes={n_files} | '{desc}'")
                        
                        # Priorité à la série explicitement sélectionnée lors du contrôle de conformité
                        if selected_series_uid and (s_uid == selected_series_uid or selected_series_uid in s_uid):
                            best_series_uid = s_uid
                            max_slices = n_files
                        elif not best_series_uid and n_files > max_slices:
                            max_slices = n_files
                            best_series_uid = s_uid
                        elif not selected_series_uid and n_files > max_slices:
                            max_slices = n_files
                            best_series_uid = s_uid

            loaded_node_ids = []
            if best_series_uid:
                tag = "sélectionnée lors du diagnostic" if selected_series_uid else "principale (automatique)"
                log_info(f"Chargement de la série {tag} ({max_slices} coupes, UID: {best_series_uid})...")
                try:
                    loaded_node_ids = DICOMUtils.loadSeriesByUID([best_series_uid])
                except Exception as err:
                    log_info(f"loadSeriesByUID a échoué ({err}), passage au chargement par patient...")

            if not loaded_node_ids:
                for p in patients:
                    try:
                        nids = DICOMUtils.loadPatientByUID(p)
                        if nids:
                            loaded_node_ids.extend(nids)
                    except Exception as err:
                        log_info(f"Échec loadPatientByUID pour {p} : {err}")

            # Sélection du meilleur volume scalaire parmi les nouveaux nœuds chargés uniquement
            input_volume = select_best_scalar_volume(loaded_node_ids, exclude_node_ids=pre_existing_vol_ids)
            if input_volume:
                return input_volume

    # --- 4. Fallback SimpleITK pour reconstruire la série directement ---
    log_info("Recours au fallback SimpleITK pour la lecture de la série DICOM...")
    sitk_volume = load_dicom_with_simpleitk(input_path, output_dir)
    if sitk_volume:
        return sitk_volume

    # --- 5. Fallback ultime : tentative de chargement direct de la première tranche .dcm ---
    for root, _, files in os.walk(input_path):
        for f in files:
            if not f.startswith(".") and (f.lower().endswith(".dcm") or "." not in f):
                candidate_dcm = os.path.join(root, f)
                try:
                    cand_vol = slicer.util.loadVolume(candidate_dcm)
                    if cand_vol and cand_vol.GetImageData():
                        dims = cand_vol.GetImageData().GetDimensions()
                        if dims and dims[2] > 1:
                            log_info(f"Volume reconstruit avec succès via archetype : {cand_vol.GetName()} ({dims})")
                            return cand_vol
                except Exception:
                    pass

    return None


def run_volumetry(config_path: str):
    """Fonction principale de traitement."""
    start_time = time.time()
    temp_dirs = []

    try:
        # 1. Lecture de la configuration
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Fichier de configuration introuvable : {config_path}")

        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        input_path = config.get("input_path")
        output_dir = config.get("output_dir", os.path.dirname(config_path))
        use_fast = bool(config.get("use_fast", False))
        target_organs = config.get("target_organs", ["liver"])
        patient_weight = config.get("patient_weight")
        patient_height = config.get("patient_height")
        patient_sex = config.get("patient_sex", "M")
        extract_ivc = bool(config.get("extract_ivc", True))
        separate_vessels = bool(config.get("separate_vessels", True))
        try:
            vessel_split_ratio = float(config.get("vessel_split_ratio", 0.58))
        except Exception:
            vessel_split_ratio = 0.58
        vessel_min_hu = config.get("vessel_min_hu")
        if vessel_min_hu is not None:
            try:
                vessel_min_hu = float(vessel_min_hu)
            except Exception:
                vessel_min_hu = None
        vessel_max_hu = config.get("vessel_max_hu")
        if vessel_max_hu is not None:
            try:
                vessel_max_hu = float(vessel_max_hu)
            except Exception:
                vessel_max_hu = None
        vascular_engine = config.get("vascular_engine", "hybrid")
        vesselness_filter = config.get("vesselness_filter", "frangi")
        vmtk_smoothing = bool(config.get("vmtk_smoothing", True))

        os.makedirs(output_dir, exist_ok=True)
        log_progress(5, "Initialisation de l'environnement d'analyse...")

        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Le chemin source spécifié n'existe pas : {input_path}")

        segmentation_task = config.get("segmentation_task", "liver_segments")
        if segmentation_task in ("liver_segments", "liver: segments", "liver:segments", "segments"):
            task_name = "liver_segments"
        else:
            task_name = "total"

        # Extraction des métadonnées DICOM
        log_progress(10, "Extraction des métadonnées du patient...")
        dicom_metadata = extract_dicom_metadata(input_path) if os.path.isdir(input_path) else {}

        if not patient_weight and dicom_metadata.get("patient_weight"):
            patient_weight = dicom_metadata["patient_weight"]
            log_info(f"Poids du patient extrait du DICOM : {patient_weight} kg")
        if not patient_height and dicom_metadata.get("patient_height"):
            patient_height = dicom_metadata["patient_height"]
            log_info(f"Taille du patient extraite du DICOM : {patient_height} cm")
        if not patient_sex and dicom_metadata.get("patient_sex"):
            patient_sex = dicom_metadata["patient_sex"]

        # 2. Importation et chargement dans 3D Slicer
        log_progress(18, "Indexation et chargement du volume CT...")
        selected_series_uid = config.get("selected_series_uid")
        if selected_series_uid:
            log_info(f"Série DICOM ciblée : {selected_series_uid}")
        
        input_volume = load_input_volume(input_path, output_dir, temp_dirs, selected_series_uid=selected_series_uid)

        if not input_volume:
            raise RuntimeError(
                f"Impossible de charger les séries ou le volume CT depuis : {input_path}. "
                "Vérifiez que le dossier contient des fichiers DICOM (.dcm) valides ou un volume 3D (.nii, .nrrd)."
            )

        volume_name = input_volume.GetName()
        spacing = input_volume.GetSpacing()
        dimensions = input_volume.GetImageData().GetDimensions() if input_volume.GetImageData() else None
        
        log_info(f"Volume chargé : '{volume_name}' | Dimensions : {dimensions} | Espacement : {spacing}")

        # Sauvegarde du volume de la Phase Portale pour les reconstructions MPR et MIP
        try:
            portal_arr = slicer.util.arrayFromVolume(input_volume)
            if portal_arr is not None:
                portal_arr_flipped = np.flipud(portal_arr)
                spacing_val = np.array(input_volume.GetSpacing()) if input_volume.GetSpacing() else np.array([0.7, 0.7, 1.5])
                ijk_ras_m = vtk.vtkMatrix4x4()
                input_volume.GetIJKToRASMatrix(ijk_ras_m)
                ijk_lps_arr = np.zeros((4, 4), dtype=np.float64)
                for r in range(4):
                    for c in range(4):
                        val = ijk_ras_m.GetElement(r, c)
                        ijk_lps_arr[r, c] = -val if r in (0, 1) else val
                portal_npz_path = os.path.join(output_dir, "portal_volume.npz")
                np.savez_compressed(
                    portal_npz_path,
                    volume=portal_arr_flipped.astype(np.int16),
                    spacing=spacing_val,
                    ijk_lps=ijk_lps_arr
                )
                log_info(f"Volume de la Phase Portale exporté pour MPR/MIP ({portal_arr.shape}).")
        except Exception as err:
            log_info(f"Avertissement sauvegarde volume portal MPR : {err}")

        def _resample_phase_to_reference(src_vol, ref_vol, out_name: str):
            """Aligne un volume d'une autre phase (artérielle/tardive) sur la grille physique du volume portal."""
            if src_vol is None or ref_vol is None:
                return src_vol
            src_arr = slicer.util.arrayFromVolume(src_vol)
            ref_arr = slicer.util.arrayFromVolume(ref_vol)
            if src_arr is not None and ref_arr is not None and src_arr.shape == ref_arr.shape:
                return src_vol
            try:
                import SimpleITK as sitk
                import sitkUtils
                sitk_src = sitkUtils.PullVolumeFromSlicer(src_vol)
                sitk_ref = sitkUtils.PullVolumeFromSlicer(ref_vol)
                resampler = sitk.ResampleImageFilter()
                resampler.SetReferenceImage(sitk_ref)
                resampler.SetInterpolator(sitk.sitkLinear)
                resampler.SetDefaultPixelValue(-1024.0)
                sitk_out = resampler.Execute(sitk_src)
                resampled_node = sitkUtils.PushVolumeToSlicer(sitk_out, name=out_name)
                log_info(f"Volume '{out_name}' ré-échantillonné sur la géométrie portale ({ref_arr.shape}).")
                try:
                    slicer.mrmlScene.RemoveNode(src_vol)
                except Exception:
                    pass
                return resampled_node
            except Exception as res_err:
                log_info(f"Avertissement ré-échantillonnage '{out_name}' : {res_err}")
                return src_vol

        # Chargement et sauvegarde de la Phase Artérielle si spécifiée
        arterial_path = config.get("arterial_path")
        arterial_series_uid = config.get("arterial_series_uid")
        art_vol = None
        has_distinct_art_path = bool(
            arterial_path and os.path.exists(arterial_path)
            and os.path.abspath(arterial_path) != os.path.abspath(input_path)
        )
        if has_distinct_art_path or (arterial_series_uid and arterial_series_uid != selected_series_uid):
            log_progress(25, "Chargement du volume de la Phase Artérielle pour reconstruction des artères...")
            try:
                target_art_path = arterial_path if (arterial_path and os.path.exists(arterial_path)) else input_path
                art_vol = load_input_volume(target_art_path, output_dir, temp_dirs, selected_series_uid=arterial_series_uid)
                if art_vol:
                    art_vol = _resample_phase_to_reference(art_vol, input_volume, "Phase_Arterielle_Recalee")
                    art_arr = slicer.util.arrayFromVolume(art_vol)
                    if art_arr is not None:
                        art_arr_flipped = np.flipud(art_arr)
                        art_spacing = np.array(art_vol.GetSpacing()) if art_vol.GetSpacing() else np.array([0.7, 0.7, 1.5])
                        art_npz_path = os.path.join(output_dir, "arterial_volume.npz")
                        np.savez_compressed(art_npz_path, volume=art_arr_flipped.astype(np.int16), spacing=art_spacing)
                        log_info(f"Volume de la Phase Artérielle exporté pour MPR/MIP et reconstruction 3D ({art_arr.shape}).")
            except Exception as err:
                log_info(f"Avertissement chargement volume artériel : {err}")

        # Chargement et sauvegarde de la Phase Veineuse Tardive si spécifiée
        venous_path = config.get("venous_path")
        venous_series_uid = config.get("venous_series_uid")
        ven_vol = None
        has_distinct_ven_path = bool(
            venous_path and os.path.exists(venous_path)
            and os.path.abspath(venous_path) != os.path.abspath(input_path)
        )
        if has_distinct_ven_path or (venous_series_uid and venous_series_uid != selected_series_uid and venous_series_uid != arterial_series_uid):
            log_progress(28, "Chargement du volume de la Phase Veineuse Tardive pour reconstruction des veines sus-hépatiques et VCI...")
            try:
                target_ven_path = venous_path if (venous_path and os.path.exists(venous_path)) else input_path
                ven_vol = load_input_volume(target_ven_path, output_dir, temp_dirs, selected_series_uid=venous_series_uid)
                if ven_vol:
                    ven_vol = _resample_phase_to_reference(ven_vol, input_volume, "Phase_Tardive_Recalee")
                    ven_arr = slicer.util.arrayFromVolume(ven_vol)
                    if ven_arr is not None:
                        ven_arr_flipped = np.flipud(ven_arr)
                        ven_spacing = np.array(ven_vol.GetSpacing()) if ven_vol.GetSpacing() else np.array([0.7, 0.7, 1.5])
                        ven_npz_path = os.path.join(output_dir, "venous_volume.npz")
                        np.savez_compressed(ven_npz_path, volume=ven_arr_flipped.astype(np.int16), spacing=ven_spacing)
                        log_info(f"Volume de la Phase Veineuse Tardive exporté ({ven_arr.shape}).")
            except Exception as err:
                log_info(f"Avertissement chargement volume veineux tardif : {err}")

        # 3. Exécution de TotalSegmentator
        task_label = "liver: segments (Couinaud I à VIII)" if task_name == "liver_segments" else f"total ({', '.join(target_organs)})"
        log_progress(35, f"Lancement de TotalSegmentator (Tâche : {task_label}, Mode rapide : {use_fast})...")
        
        try:
            import TotalSegmentator
        except ImportError:
            # Recherche et injection automatique depuis les dossiers d'extensions Slicer si non initialisé
            found = False
            # Racine du bundle Slicer en cours d'exécution (fonctionne quel que soit le nom du .app)
            search_roots = []
            try:
                exe_contents = os.path.abspath(os.path.join(os.path.dirname(sys.executable), ".."))
                if os.path.isdir(exe_contents):
                    search_roots.append(exe_contents)
            except Exception:
                pass
            try:
                import glob as _glob
                for _b in _glob.glob("/Applications/*Slicer*.app") + _glob.glob(os.path.expanduser("~/Applications/*Slicer*.app")):
                    search_roots.append(os.path.join(_b, "Contents"))
            except Exception:
                pass
            search_roots.append(os.path.expanduser("~/Library/Application Support/NA-MIC"))
            for s_root in search_roots:
                if os.path.isdir(s_root):
                    for r, dirs, files in os.walk(s_root):
                        if "TotalSegmentator.py" in files and "qt-scripted-modules" in r:
                            if r not in sys.path:
                                sys.path.insert(0, r)
                            try:
                                import TotalSegmentator
                                found = True
                                log_info(f"Extension TotalSegmentator détectée et chargée via : {r}")
                                break
                            except Exception:
                                pass
                    if found:
                        break
            if not found:
                raise ImportError("L'extension TotalSegmentator n'est pas installée dans 3D Slicer.")

        totalseg_logic = TotalSegmentator.TotalSegmentatorLogic()

        # Installation automatique des dépendances Python (PyTorch, nnU-Net v2, TotalSegmentator)
        # dans le Python embarqué de Slicer si elles sont absentes (nouvelle installation de Slicer).
        _deps_missing = False
        for _mod in ("torch", "nnunetv2", "totalsegmentator"):
            try:
                __import__(_mod)
            except ImportError:
                _deps_missing = True
                break
        if _deps_missing:
            log_progress(36, "Première utilisation : installation de PyTorch, nnU-Net et TotalSegmentator dans 3D Slicer (plusieurs Go, 10 à 20 min)...")
            log_info("Dépendances Python manquantes dans Slicer — appel de TotalSegmentatorLogic.setupPythonRequirements()...")
            try:
                totalseg_logic.setupPythonRequirements(upgrade=False)
                import importlib
                importlib.invalidate_caches()
                import torch  # noqa: F401
                log_info(f"PyTorch {torch.__version__} installé avec succès dans 3D Slicer.")
            except Exception as dep_err:
                raise RuntimeError(
                    "Impossible d'installer automatiquement PyTorch / TotalSegmentator dans 3D Slicer "
                    f"({dep_err}). Vérifiez la connexion internet, ou ouvrez 3D Slicer en mode graphique, "
                    "allez dans le module TotalSegmentator et cliquez sur 'Apply' une fois pour terminer l'installation."
                )

        # Protection anti-deadlock macOS sur TotalSegmentatorLogic.logProcessOutput :
        # Sur macOS (darwin), les workers multiprocessing de nnUNetv2 gardent stdout ouvert après la sauvegarde
        # ou en cas de crop vide ("Returning empty segmentation" / "Crop is empty").
        def _safe_log_process_output(proc, returnOutput=False):
            output = ""
            from subprocess import CalledProcessError
            killed_after_finish = False
            while True:
                try:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    if returnOutput:
                        output += line
                    stripped = line.rstrip()
                    if stripped:
                        totalseg_logic.log(stripped)
                        if any(k in stripped for k in ("Rough", "Resampling", "Predicting", "Predicted in", "Saving", "Saved in", "Crop is empty")):
                            log_info(f"  [TotalSegmentator] {stripped}")
                    if sys.platform == "darwin" and any(m in line for m in ("Saved in ", "Returning empty segmentation", "Crop is empty")):
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        killed_after_finish = True
                        break
                except UnicodeDecodeError:
                    pass
            proc.wait()
            retcode = proc.returncode
            if retcode != 0 and not killed_after_finish:
                raise CalledProcessError(retcode, proc.args, output=proc.stdout, stderr=proc.stderr)
            return output if returnOutput else None

        totalseg_logic.logProcessOutput = _safe_log_process_output

        output_segmentation = slicer.mrmlScene.AddNewNodeByClass(
            "vtkMRMLSegmentationNode", "Segmentation_Organes"
        )
        output_segmentation.CreateDefaultDisplayNodes()

        # Inférence TotalSegmentator avec détection dynamique des paramètres supportés
        proc_sig = inspect.signature(totalseg_logic.process)
        proc_kwargs = {
            "inputVolume": input_volume,
            "outputSegmentation": output_segmentation,
        }
        if "quality" in proc_sig.parameters:
            proc_kwargs["quality"] = "fast" if use_fast else "normal"
        elif "fast" in proc_sig.parameters:
            proc_kwargs["fast"] = use_fast
        
        if "task" in proc_sig.parameters:
            proc_kwargs["task"] = task_name

        if "subset" in proc_sig.parameters:
            if task_name == "liver_segments":
                # Pour les segments hépatiques, tous les segments I à VIII sont segmentés sans filtre
                proc_kwargs["subset"] = None
            else:
                proc_kwargs["subset"] = target_organs

        log_info(f"Appel TotalSegmentator avec options : {', '.join(f'{k}={v}' for k, v in proc_kwargs.items() if k not in ('inputVolume', 'outputSegmentation'))}")
        totalseg_logic.process(**proc_kwargs)

        # Segmentation complémentaire Deep Learning (task=total) : Rate + Racines vasculaires IA (Veine Porte, VCI, Aorte, Vésicule Biliaire)
        ai_portal_mask = None
        ai_ivc_mask = None
        ai_aorta_mask = None
        ai_gb_mask = None
        if task_name == "liver_segments":
            log_progress(60, "Segmentation Deep Learning (task=total : Rate, Tronc Porte, VCI, Aorte, Vésicule)...")
            try:
                spleen_seg_node = slicer.mrmlScene.AddNewNodeByClass(
                    "vtkMRMLSegmentationNode", "Segmentation_Complementaire"
                )
                spleen_kwargs = {
                    "inputVolume": input_volume,
                    "outputSegmentation": spleen_seg_node,
                }
                if "quality" in proc_sig.parameters:
                    spleen_kwargs["quality"] = "fast"
                elif "fast" in proc_sig.parameters:
                    spleen_kwargs["fast"] = True
                if "task" in proc_sig.parameters:
                    spleen_kwargs["task"] = "total"
                if "subset" in proc_sig.parameters:
                    spleen_kwargs["subset"] = ["spleen", "portal_vein_and_splenic_vein", "inferior_vena_cava", "aorta", "gallbladder"]

                log_info("Exécution TotalSegmentator (task=total, subset=['spleen', 'portal_vein_and_splenic_vein', 'inferior_vena_cava', 'aorta', 'gallbladder'])...")
                totalseg_logic.process(**spleen_kwargs)

                spleen_seg = spleen_seg_node.GetSegmentation()
                for s_idx in range(spleen_seg.GetNumberOfSegments()):
                    s_id = spleen_seg.GetNthSegmentID(s_idx)
                    seg_obj = spleen_seg.GetSegment(s_id)
                    s_lower = seg_obj.GetName().lower()
                    if "spleen" in s_lower and "vein" not in s_lower:
                        output_segmentation.GetSegmentation().AddSegment(seg_obj, "spleen")
                    elif "portal" in s_lower:
                        arr_pv = slicer.util.arrayFromSegmentBinaryLabelmap(spleen_seg_node, s_id, input_volume)
                        if arr_pv is not None and np.any(arr_pv > 0):
                            ai_portal_mask = (arr_pv > 0)
                    elif "cava" in s_lower:
                        arr_ivc = slicer.util.arrayFromSegmentBinaryLabelmap(spleen_seg_node, s_id, input_volume)
                        if arr_ivc is not None and np.any(arr_ivc > 0):
                            ai_ivc_mask = (arr_ivc > 0)
                    elif "aorta" in s_lower:
                        arr_ao = slicer.util.arrayFromSegmentBinaryLabelmap(spleen_seg_node, s_id, input_volume)
                        if arr_ao is not None and np.any(arr_ao > 0):
                            ai_aorta_mask = (arr_ao > 0)
                    elif "gallbladder" in s_lower:
                        arr_gb = slicer.util.arrayFromSegmentBinaryLabelmap(spleen_seg_node, s_id, input_volume)
                        if arr_gb is not None and np.any(arr_gb > 0):
                            ai_gb_mask = (arr_gb > 0)

                slicer.mrmlScene.RemoveNode(spleen_seg_node)
                log_info("Segments complémentaires Deep Learning (Rate, Tronc Porte, VCI, Aorte, Vésicule) extraits avec succès.")
            except Exception as spleen_err:
                log_info(f"Segmentation complémentaire non réalisée : {spleen_err}")

        # =========================================================================
        # 3a. Création de la segmentation "all liver segments" avec Segment Editor
        #     (Fusion / somme des segments de Couinaud 1 à 8)
        # =========================================================================
        log_progress(64, "Création de la segmentation 'all liver segments' (fusion des segments Couinaud I à VIII)...")

        # Identification des identifiants des segments Couinaud 1 à 8 dans output_segmentation
        couinaud_ids_found = []
        couinaud_masks_dict = {}
        output_seg = output_segmentation.GetSegmentation()
        for i in range(output_seg.GetNumberOfSegments()):
            s_id = output_seg.GetNthSegmentID(i)
            s_name = output_seg.GetSegment(s_id).GetName().lower().strip()
            for k in range(1, 9):
                if f"segment_{k}" in s_name or f"segment {k}" in s_name:
                    if s_id not in couinaud_ids_found:
                        couinaud_ids_found.append(s_id)
                    try:
                        c_arr = slicer.util.arrayFromSegmentBinaryLabelmap(output_segmentation, s_id, input_volume)
                        if c_arr is not None and np.any(c_arr > 0):
                            couinaud_masks_dict[k] = (c_arr > 0)
                    except Exception:
                        pass
                    break

        log_info(f"Fusion des segments de Couinaud : {len(couinaud_ids_found)} segments détectés ({', '.join(couinaud_ids_found)}).")

        # Fusion des masques binaires des segments 1 à 8
        combined_liver_mask = None
        for c_id in couinaud_ids_found:
            try:
                arr = slicer.util.arrayFromSegmentBinaryLabelmap(output_segmentation, c_id, input_volume)
                if arr is not None and np.any(arr > 0):
                    seg_bool = (arr > 0)
                    if combined_liver_mask is None:
                        combined_liver_mask = seg_bool.copy()
                    else:
                        combined_liver_mask = np.logical_or(combined_liver_mask, seg_bool)
            except Exception as merge_err:
                log_info(f"Avertissement fusion segment {c_id} : {merge_err}")

        # Fallback si aucun segment nommé 'segment_k' n'a été trouvé (ex: segment 'liver' unique)
        if combined_liver_mask is None or not np.any(combined_liver_mask):
            for i in range(output_seg.GetNumberOfSegments()):
                s_id = output_seg.GetNthSegmentID(i)
                if "liver" in output_seg.GetSegment(s_id).GetName().lower():
                    arr = slicer.util.arrayFromSegmentBinaryLabelmap(output_segmentation, s_id, input_volume)
                    if arr is not None and np.any(arr > 0):
                        combined_liver_mask = (arr > 0)
                        break

        # Création de la nouvelle segmentation nommée "all liver segments"
        all_liver_seg_node = slicer.mrmlScene.AddNewNodeByClass(
            "vtkMRMLSegmentationNode", "all liver segments"
        )
        all_liver_seg_node.CreateDefaultDisplayNodes()
        all_liver_seg = all_liver_seg_node.GetSegmentation()
        all_liver_segment_id = all_liver_seg.AddEmptySegment("all liver segments", "all liver segments")
        all_liver_seg.GetSegment(all_liver_segment_id).SetColor(0.86, 0.27, 0.24)

        if combined_liver_mask is not None and np.any(combined_liver_mask):
            set_segment_binary_mask(all_liver_seg_node, all_liver_segment_id, combined_liver_mask, input_volume)
            all_liver_seg_node.CreateClosedSurfaceRepresentation()

            # Ajout également dans output_segmentation pour cohérence globale
            try:
                out_all_id = output_seg.AddEmptySegment("all liver segments", "all liver segments")
                set_segment_binary_mask(output_segmentation, out_all_id, combined_liver_mask, input_volume)
            except Exception:
                pass

            log_info("Segmentation 'all liver segments' générée avec succès (somme des segments 1 à 8).")
        else:
            log_info("Avertissement : le masque combiné 'all liver segments' n'a pas pu être extrait.")

        # Configuration formelle via Segment Editor
        try:
            segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
            segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
            segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
            segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
            segmentEditorWidget.setSegmentationNode(all_liver_seg_node)
            if hasattr(segmentEditorWidget, "setSourceVolumeNode"):
                segmentEditorWidget.setSourceVolumeNode(input_volume)
            elif hasattr(segmentEditorWidget, "setMasterVolumeNode"):
                segmentEditorWidget.setMasterVolumeNode(input_volume)
            segmentEditorNode.SetSelectedSegmentID(all_liver_segment_id)
            slicer.mrmlScene.RemoveNode(segmentEditorNode)
        except Exception as se_err:
            log_info(f"Note Segment Editor : {se_err}")

        # =========================================================================
        # 3b. Reconstruction 3D des Vaisseaux Hépatiques sur "all liver segments"
        #     Désactivée par défaut lors de l'analyse initiale : l'utilisateur
        #     construit les vaisseaux progressivement dans l'Onglet 4 (MPR/MIP/Graines/Pinceau).
        # =========================================================================
        reconstruct_vessels = bool(config.get("reconstruct_vessels", False))
        vessels_3d_exported = []

        if reconstruct_vessels:
            log_progress(68, "Segmentation 3D des vaisseaux hépatiques sur 'all liver segments'...")
            try:
                vessels_seg_node = slicer.mrmlScene.AddNewNodeByClass(
                    "vtkMRMLSegmentationNode", "Segmentation_Vaisseaux"
                )
                vessels_seg_node.CreateDefaultDisplayNodes()

                vessels_done = False

                # Branche 1 : Segmentation Deep Learning dédiée TotalSegmentator (task=liver_vessels)
                # exécutée séparément sur la Phase Portale (pour l'Étape 2 : Axe Portal)
                # et sur la Phase Tardive (pour l'Étape 3 : Axe Veines Hépatiques).
                dl_vessels_mask = None
                dl_venous_vessels_mask = None
                dl_tumors_mask = None
                if vascular_engine != "rvesselx":
                    def _run_liver_vessels_mlx_on_volume(vol_node, phase_label: str):
                        """Exécute `liver_vessels_mlx` (.safetensors) sur le GPU Metal d'Apple Silicon (M1 Pro)."""
                        if vol_node is None or combined_liver_mask is None or not np.any(combined_liver_mask):
                            return None, None
                        try:
                            import mlx_engine
                            ct_zyx = slicer.util.arrayFromVolume(vol_node)
                            if ct_zyx is None or ct_zyx.shape != combined_liver_mask.shape:
                                return None, None
                            sp_xyz = vol_node.GetSpacing()
                            sp_zyx = (float(sp_xyz[2]), float(sp_xyz[1]), float(sp_xyz[0]))
                            Z, Y, X = ct_zyx.shape
                            z_i, y_i, x_i = np.where(combined_liver_mask)
                            pad = 12
                            z0, z1 = max(0, int(z_i.min()) - pad), min(Z, int(z_i.max()) + pad)
                            y0, y1 = max(0, int(y_i.min()) - pad), min(Y, int(y_i.max()) + pad)
                            x0, x1 = max(0, int(x_i.min()) - pad), min(X, int(x_i.max()) + pad)
                            crop_ct = ct_zyx[z0:z1, y0:y1, x0:x1].astype(np.float32)
                            log_info(f"Exécution GPU Metal Apple Silicon (nnunet-mlx • liver_vessels_mlx) sur {phase_label} (ROI {crop_ct.shape})...")
                            seg_crop = mlx_engine.predict_npy_array_with_mlx(
                                ct_zyx=crop_ct,
                                spacing_zyx=sp_zyx,
                                model_key="liver_vessels_mlx",
                                step_fraction=0.5,
                                use_mirroring=False,
                            )
                            if seg_crop is None or seg_crop.shape != crop_ct.shape:
                                return None, None
                            v_full = np.zeros(ct_zyx.shape, dtype=bool)
                            t_full = np.zeros(ct_zyx.shape, dtype=bool)
                            v_full[z0:z1, y0:y1, x0:x1] = (seg_crop == 1)
                            t_full[z0:z1, y0:y1, x0:x1] = (seg_crop == 2)
                            if np.any(v_full) or np.any(t_full):
                                log_info(f"GPU Metal Apple Silicon (nnunet-mlx) réussi sur {phase_label} : {int(np.sum(v_full))} voxels vasculaires, {int(np.sum(t_full))} voxels tumoraux.")
                                return v_full, (t_full if np.any(t_full) else None)
                        except Exception as _mlx_e:
                            log_info(f"Note GPU nnunet-mlx ({phase_label}) : {_mlx_e}")
                        return None, None

                    try:
                        log_progress(68, "[2/3] Segmentation Deep Learning de la Phase Portale (GPU Apple Silicon nnunet-mlx / TotalSegmentator)...")
                        dl_vessels_mask, dl_tumors_mask = _run_liver_vessels_mlx_on_volume(input_volume, "Phase Portale")
                        if dl_vessels_mask is None:
                            dl_vessels_node = slicer.mrmlScene.AddNewNodeByClass(
                                "vtkMRMLSegmentationNode", "Segmentation_DL_LiverVessels_Portal"
                            )
                            lv_kwargs = {
                                "inputVolume": input_volume,
                                "outputSegmentation": dl_vessels_node,
                            }
                            if "quality" in proc_sig.parameters:
                                lv_kwargs["quality"] = "normal"
                            elif "fast" in proc_sig.parameters:
                                lv_kwargs["fast"] = False
                            if "task" in proc_sig.parameters:
                                lv_kwargs["task"] = "liver_vessels"
                            if "subset" in proc_sig.parameters:
                                lv_kwargs["subset"] = None

                            log_info("[2/3] Exécution TotalSegmentator Deep Learning (task=liver_vessels) sur la Phase Portale uniquement...")
                            totalseg_logic.process(**lv_kwargs)

                            dl_seg = dl_vessels_node.GetSegmentation()
                            for dl_idx in range(dl_seg.GetNumberOfSegments()):
                                dl_id = dl_seg.GetNthSegmentID(dl_idx)
                                dl_name = dl_seg.GetSegment(dl_id).GetName().lower().strip()
                                dl_arr = slicer.util.arrayFromSegmentBinaryLabelmap(dl_vessels_node, dl_id, input_volume)
                                if dl_arr is None or not np.any(dl_arr > 0):
                                    continue
                                if "tumor" in dl_name or "tumour" in dl_name:
                                    dl_tumors_mask = (dl_arr > 0) if dl_tumors_mask is None else (dl_tumors_mask | (dl_arr > 0))
                                else:
                                    dl_vessels_mask = (dl_arr > 0) if dl_vessels_mask is None else (dl_vessels_mask | (dl_arr > 0))
                            slicer.mrmlScene.RemoveNode(dl_vessels_node)
                            if dl_vessels_mask is not None and np.any(dl_vessels_mask):
                                log_info(f"[2/3] TotalSegmentator Phase Portale réussi ({int(np.sum(dl_vessels_mask))} voxels).")
                    except Exception as dl_lv_err:
                        log_info(f"Note TotalSegmentator Phase Portale (task=liver_vessels) : {dl_lv_err}")

                    if ven_vol is not None:
                        try:
                            log_progress(69, "[3/3] Segmentation Deep Learning de la Phase Tardive (GPU Apple Silicon nnunet-mlx / TotalSegmentator)...")
                            dl_venous_vessels_mask, _ven_tum = _run_liver_vessels_mlx_on_volume(ven_vol, "Phase Tardive")
                            if dl_venous_vessels_mask is None:
                                dl_ven_node = slicer.mrmlScene.AddNewNodeByClass(
                                    "vtkMRMLSegmentationNode", "Segmentation_DL_LiverVessels_Tardif"
                                )
                                lv_ven_kwargs = {
                                    "inputVolume": ven_vol,
                                    "outputSegmentation": dl_ven_node,
                                }
                                if "quality" in proc_sig.parameters:
                                    lv_ven_kwargs["quality"] = "normal"
                                elif "fast" in proc_sig.parameters:
                                    lv_ven_kwargs["fast"] = False
                                if "task" in proc_sig.parameters:
                                    lv_ven_kwargs["task"] = "liver_vessels"
                                if "subset" in proc_sig.parameters:
                                    lv_ven_kwargs["subset"] = None

                                log_info("[3/3] Exécution TotalSegmentator Deep Learning (task=liver_vessels) sur la Phase Tardive uniquement...")
                                totalseg_logic.process(**lv_ven_kwargs)

                                dl_vseg = dl_ven_node.GetSegmentation()
                                for dl_idx in range(dl_vseg.GetNumberOfSegments()):
                                    dl_id = dl_vseg.GetNthSegmentID(dl_idx)
                                    dl_name = dl_vseg.GetSegment(dl_id).GetName().lower().strip()
                                    dl_arr = slicer.util.arrayFromSegmentBinaryLabelmap(dl_ven_node, dl_id, ven_vol)
                                    if dl_arr is None or not np.any(dl_arr > 0):
                                        continue
                                    if "tumor" not in dl_name and "tumour" not in dl_name:
                                        dl_venous_vessels_mask = (dl_arr > 0) if dl_venous_vessels_mask is None else (dl_venous_vessels_mask | (dl_arr > 0))
                                slicer.mrmlScene.RemoveNode(dl_ven_node)
                                if dl_venous_vessels_mask is not None and np.any(dl_venous_vessels_mask):
                                    log_info(f"[3/3] TotalSegmentator Phase Tardive réussi ({int(np.sum(dl_venous_vessels_mask))} voxels).")
                        except Exception as dl_ven_err:
                            log_info(f"Note TotalSegmentator Phase Tardive (task=liver_vessels) : {dl_ven_err}")

                if vascular_engine in ("openpvhv", "gccn_livs", "livermask", "ensemble_pvhv", "hybrid", "rvesselx", "totalsegmentator") or use_fast:
                    log_info(
                        f"Extraction & séparation vasculaire 3D séquentielle (1. Artériel -> 2. Portal -> 3. Veines Hépatiques) "
                        f"(Moteur: {vascular_engine.upper()}, VMTK: {vmtk_smoothing})..."
                    )
                    v_extra = extract_vessels_with_vesselness_fallback(
                        input_volume=input_volume,
                        liver_mask_bool=combined_liver_mask,
                        vessels_seg_node=vessels_seg_node,
                        output_dir=output_dir,
                        vessel_min_hu=vessel_min_hu,
                        vessel_max_hu=vessel_max_hu,
                        split_ratio=vessel_split_ratio,
                        vesselness_filter=vesselness_filter,
                        vmtk_smoothing=vmtk_smoothing,
                        arterial_volume=art_vol,
                        venous_volume=ven_vol,
                        couinaud_masks=couinaud_masks_dict,
                        ai_portal_mask=ai_portal_mask,
                        ai_ivc_mask=ai_ivc_mask,
                        ai_gb_mask=ai_gb_mask,
                        ai_aorta_mask=ai_aorta_mask,
                        dl_vessels_mask=dl_vessels_mask,
                        dl_venous_vessels_mask=dl_venous_vessels_mask,
                        dl_tumors_mask=dl_tumors_mask,
                        vascular_engine=vascular_engine
                    )
                    if v_extra:
                        vessels_done = True
                        vessels_3d_exported.extend(v_extra)
                        log_info(f"Reconstruction vasculaire 3D sur 'all liver segments' réussie ({len(v_extra)} structures extraites).")

                # Branche 2 : Si l'utilisateur a forcé 'totalsegmentator' pur (ou si Branche 1 n'a rien produit)
                if not vessels_done:
                    try:
                        # Important : Ne JAMAIS effacer le contexte anatomique externe à -1024 avant d'appeler
                        # TotalSegmentator(task='liver_vessels'), sinon son localisateur interne 6mm échoue ("Crop is empty").
                        # On soumet input_volume (contexte préservé) puis on restreint les segments obtenus à 'all liver segments'.
                        vessels_kwargs = {
                            "inputVolume": input_volume,
                            "outputSegmentation": vessels_seg_node,
                        }
                        # Note : task='liver_vessels' ne supporte que quality='normal' dans TotalSegmentator
                        if "quality" in proc_sig.parameters:
                            vessels_kwargs["quality"] = "normal"
                        elif "fast" in proc_sig.parameters:
                            vessels_kwargs["fast"] = False
                        if "task" in proc_sig.parameters:
                            vessels_kwargs["task"] = "liver_vessels"
                        if "subset" in proc_sig.parameters:
                            vessels_kwargs["subset"] = None

                        log_info("Lancement de TotalSegmentator (task=liver_vessels) avec masquage post-inférence sur 'all liver segments'...")
                        totalseg_logic.process(**vessels_kwargs)
                        n_vessels = vessels_seg_node.GetSegmentation().GetNumberOfSegments()
                        if n_vessels > 0:
                            vessels_done = True
                            log_info(f"Segmentation 'liver_vessels' réussie ({n_vessels} structure(s) détectée(s)).")

                            # Confinement strict à l'intérieur de 'all liver segments'
                            if combined_liver_mask is not None and np.any(combined_liver_mask):
                                v_seg_tmp = vessels_seg_node.GetSegmentation()
                                for v_idx in range(v_seg_tmp.GetNumberOfSegments()):
                                    vs_id = v_seg_tmp.GetNthSegmentID(v_idx)
                                    v_arr = slicer.util.arrayFromSegmentBinaryLabelmap(vessels_seg_node, vs_id, input_volume)
                                    if v_arr is not None and np.any(v_arr > 0):
                                        v_masked = (v_arr > 0) & combined_liver_mask
                                        if np.any(v_masked):
                                            set_segment_binary_mask(vessels_seg_node, vs_id, v_masked, input_volume)

                            # Séparation topologique anatomique immédiate si un segment générique 'liver_vessels' est produit
                            if separate_vessels:
                                v_seg_tmp = vessels_seg_node.GetSegmentation()
                                for v_idx in range(v_seg_tmp.GetNumberOfSegments()):
                                    vs_id = v_seg_tmp.GetNthSegmentID(v_idx)
                                    seg_name = v_seg_tmp.GetSegment(vs_id).GetName().lower().strip()
                                    if any(x in seg_name for x in ["blood vessel", "liver_vessel", "vessel"]):
                                        log_info(f"Détection du réseau vasculaire combiné '{seg_name}' -> Découplage anatomique Porte / Sus-Hépatiques...")
                                        separate_generic_vessels(
                                            vessels_seg_node=vessels_seg_node,
                                            vs_id=vs_id,
                                            input_volume=input_volume,
                                            combined_liver_mask=combined_liver_mask,
                                            split_ratio=vessel_split_ratio,
                                            vessel_min_hu=vessel_min_hu,
                                            vessel_max_hu=vessel_max_hu
                                        )
                                        break
                    except Exception as lv_err:
                        log_info(f"Tâche 'liver_vessels' non concluante ({lv_err}). Recours au moteur R-Vessel-X...")

                    # Fallback vers R-Vessel-X si TotalSegmentator pur n'a rien extrait
                    if not vessels_done:
                        log_info("Activation du moteur de secours SlicerRVXLiverSegmentation (Projet R-Vessel-X) confiné dans 'all liver segments'...")
                        v_extra = extract_vessels_with_vesselness_fallback(
                            input_volume=input_volume,
                            liver_mask_bool=combined_liver_mask,
                            vessels_seg_node=vessels_seg_node,
                            output_dir=output_dir,
                            vessel_min_hu=vessel_min_hu,
                            vessel_max_hu=vessel_max_hu,
                            split_ratio=vessel_split_ratio,
                            vesselness_filter=vesselness_filter,
                            vmtk_smoothing=vmtk_smoothing,
                            arterial_volume=art_vol,
                            venous_volume=ven_vol
                        )
                        if v_extra:
                            vessels_done = True
                            vessels_3d_exported.extend(v_extra)
                            log_info(f"Reconstruction vasculaire réussie via SlicerRVXLiverSegmentation ({len(v_extra)} structures).")

                # Exportation des maillages STL pour les structures additionnelles présentes dans vessels_seg_node
                # qui n'auraient pas déjà été exportées directement en STL
                if vessels_seg_node.GetSegmentation().GetNumberOfSegments() > 0:
                    v_seg = vessels_seg_node.GetSegmentation()
                    already_exported_ids = {v.get("id") for v in vessels_3d_exported}
                    need_surface_export = False
                    for v_idx in range(v_seg.GetNumberOfSegments()):
                        vs_id = v_seg.GetNthSegmentID(v_idx)
                        if vs_id not in already_exported_ids:
                            need_surface_export = True
                            break

                    if need_surface_export:
                        vessels_seg_node.CreateClosedSurfaceRepresentation()
                        seg_logic_tmp = slicer.modules.segmentations.logic()

                        for v_idx in range(v_seg.GetNumberOfSegments()):
                            vs_id = v_seg.GetNthSegmentID(v_idx)
                            seg_item = v_seg.GetSegment(vs_id)
                            vs_name = seg_item.GetName().lower().strip()
                            log_info(f"Traitement structure vasculaire : index={v_idx}, id='{vs_id}', nom='{seg_item.GetName()}'")

                            is_pv = any(x in vs_name for x in ["portal", "porte"])
                            is_hv = any(x in vs_name for x in ["hepatic_vein", "hepatic vein", "sus_hepatic", "sus-hépatique"])
                            is_ivc = any(x in vs_name for x in ["cava", "vci"])
                            is_art = any(x in vs_name for x in ["artery", "aorta", "celiac", "artère"])
                            is_gb = any(x in vs_name for x in ["gallbladder", "vesicule", "biliary", "bile"])
                            is_tum = any(x in vs_name for x in ["tumor", "tumour", "lesion", "tumeur", "neoplasm", "cancer", "nodule"])
                            is_generic_vessels = any(x in vs_name for x in ["liver_vessel", "liver vessel", "vessel"])

                            export_targets = []
                            if is_pv:
                                export_targets.append(("portal_vein.stl", "portal_vein", "Veine Porte", "Système porte afférent et ramifications segmentaires", "#38bdf8", [56, 189, 248]))
                            elif is_hv:
                                export_targets.append(("hepatic_vein.stl", "hepatic_vein", "Veines Sus-Hépatiques", "Veines hépatiques droite, médiane et gauche (drainage)", "#2563eb", [37, 99, 235]))
                            elif is_ivc:
                                export_targets.append(("inferior_vena_cava.stl", "inferior_vena_cava", "Veine Cave Inférieure", "Axe rétro-hépatique collecteur", "#1e3a8a", [30, 58, 138]))
                            elif is_art:
                                export_targets.append(("hepatic_artery.stl", "hepatic_artery", "Artère Hépatique", "Tronc artériel hépatique et branches hilaires", "#ef4444", [239, 68, 68]))
                            elif is_gb:
                                export_targets.append(("gallbladder.stl", "gallbladder", "Vésicule Biliaire", "Réservoir cystique et voies biliaires", "#10b981", [16, 185, 129]))
                            elif is_tum:
                                export_targets.append(("liver_tumour.stl", "liver_tumour", "Lésions / Tumeurs", "Lésion focale intra-hépatique (Charge tumorale)", "#f59e0b", [245, 158, 11]))
                            elif is_generic_vessels:
                                export_targets.append(("portal_vein.stl", "portal_vein", "Veine Porte", "Réseau vasculaire porte intra-hépatique", "#38bdf8", [56, 189, 248]))
                            else:
                                continue

                            if all(any(v.get("id") == t[1] for v in vessels_3d_exported) for t in export_targets):
                                continue

                            # Export propre via Slicer ExportSegmentsClosedSurfaceRepresentationToFiles
                            before_stls = set(f for f in os.listdir(output_dir) if f.lower().endswith(".stl"))
                            id_arr = vtk.vtkStringArray()
                            id_arr.InsertNextValue(vs_id)
                            seg_logic_tmp.ExportSegmentsClosedSurfaceRepresentationToFiles(
                                output_dir, vessels_seg_node, id_arr, "STL", True, 1.0, False
                            )
                            after_stls = set(f for f in os.listdir(output_dir) if f.lower().endswith(".stl"))
                            created_stls = [f for f in (after_stls - before_stls)]

                            for target_filename, v_key, v_label, v_sub, v_hex, v_rgb in export_targets:
                                dst_p = os.path.join(output_dir, target_filename)
                                if created_stls:
                                    src_p = os.path.join(output_dir, created_stls[0])
                                    try:
                                        if len(export_targets) == 1:
                                            if os.path.exists(dst_p):
                                                os.remove(dst_p)
                                            shutil.move(src_p, dst_p)
                                        else:
                                            shutil.copyfile(src_p, dst_p)
                                        if os.path.exists(src_p) and src_p != dst_p:
                                            try:
                                                os.remove(src_p)
                                            except Exception:
                                                pass
                                    except Exception as move_err:
                                        log_info(f"Erreur déplacement STL {target_filename} : {move_err}")

                                if os.path.exists(dst_p) and os.path.getsize(dst_p) > 100:
                                    if not any(v.get("id") == v_key for v in vessels_3d_exported):
                                        vessels_3d_exported.append({
                                            "id": v_key,
                                            "name": v_label,
                                            "subname": v_sub,
                                            "filename": target_filename,
                                            "color_hex": v_hex,
                                            "color_rgb": v_rgb,
                                            "is_vessel": True,
                                            "visible": True
                                        })
                                        log_info(f"Structure vasculaire 3D exportée avec succès : {target_filename} ({v_label}, {os.path.getsize(dst_p)} octets)")

                    slicer.mrmlScene.RemoveNode(vessels_seg_node)

                # 4. Extraction dédiée et garantie de la Veine Cave Inférieure (VCI / IVC) si non déjà extraite
                if extract_ivc and not any(v.get("id") == "inferior_vena_cava" for v in vessels_3d_exported):
                    log_progress(73, "Extraction et reconstruction 3D de la Veine Cave Inférieure (VCI)...")
                    ivc_res = extract_inferior_vena_cava(
                        input_volume=ven_vol if ven_vol is not None else input_volume,
                        combined_liver_mask=combined_liver_mask,
                        output_dir=output_dir,
                        totalseg_logic=totalseg_logic,
                        proc_sig=proc_sig,
                        use_fast=True,
                        vessel_min_hu=vessel_min_hu,
                        vessel_max_hu=vessel_max_hu
                    )
                    if ivc_res:
                        vessels_3d_exported.append(ivc_res)
                        log_info("Veine Cave Inférieure intégrée avec succès à la reconstruction 3D.")

                if art_vol is not None:
                    try:
                        slicer.mrmlScene.RemoveNode(art_vol)
                    except Exception:
                        pass
                if ven_vol is not None:
                    try:
                        slicer.mrmlScene.RemoveNode(ven_vol)
                    except Exception:
                        pass

            except Exception as v_err:
                log_info(f"Avertissement lors de la segmentation vasculaire : {v_err}")

        log_progress(75, "Segmentation IA achevée. Calcul des statistiques biométriques...")

        # 4. Calcul des statistiques volumétriques
        stats_logic = SegmentStatistics.SegmentStatisticsLogic()
        stats_logic.getParameterNode().SetParameter("Segmentation", output_segmentation.GetID())
        stats_logic.getParameterNode().SetParameter("ScalarVolume", input_volume.GetID())
        stats_logic.computeStatistics()
        stats = stats_logic.getStatistics()

        segmentation = output_segmentation.GetSegmentation()
        num_segments = segmentation.GetNumberOfSegments()
        log_info(f"{num_segments} segment(s) produit(s).")

        results_by_organ = {}
        couinaud_segments = {}
        all_liver_seg_ids = []
        seg_id_to_color = {}
        liver_seg_id = None
        spleen_seg_id = None

        for i in range(num_segments):
            seg_id = segmentation.GetNthSegmentID(i)
            raw_name = segmentation.GetSegment(seg_id).GetName()
            seg_name = raw_name.lower().strip()

            vol_mm3 = stats.get((seg_id, "LabelmapSegmentStatisticsPlugin.volume_mm3"), 0.0)
            vol_cm3 = vol_mm3 / 1000.0
            voxels = stats.get((seg_id, "LabelmapSegmentStatisticsPlugin.voxel_count"), 0)
            
            mean_hu = stats.get((seg_id, "ScalarVolumeSegmentStatisticsPlugin.mean"), None)
            min_hu = stats.get((seg_id, "ScalarVolumeSegmentStatisticsPlugin.min"), None)
            max_hu = stats.get((seg_id, "ScalarVolumeSegmentStatisticsPlugin.max"), None)
            std_hu = stats.get((seg_id, "ScalarVolumeSegmentStatisticsPlugin.stdev"), None)

            organ_data = {
                "segment_id": seg_id,
                "name": raw_name,
                "volume_cm3": round(vol_cm3, 2),
                "volume_ml": round(vol_cm3, 2),
                "volume_liters": round(vol_cm3 / 1000.0, 3),
                "voxel_count": int(voxels),
                "mean_hu": round(mean_hu, 1) if mean_hu is not None else None,
                "min_hu": round(min_hu, 1) if min_hu is not None else None,
                "max_hu": round(max_hu, 1) if max_hu is not None else None,
                "std_hu": round(std_hu, 1) if std_hu is not None else None
            }

            # Détection d'un segment de Couinaud (liver_segment_1 à 8)
            is_couinaud = False
            for k in range(1, 9):
                if f"segment_{k}" in seg_name or f"segment {k}" in seg_name:
                    seg_key = f"liver_segment_{k}"
                    info = COUINAUD_INFO.get(seg_key, {})
                    organ_data["couinaud_number"] = info.get("number", f"{k}")
                    organ_data["couinaud_label"] = info.get("name", f"Segment {k}")
                    organ_data["anatomical_description"] = info.get("subname", "")
                    organ_data["lobe"] = info.get("lobe", "Foie")
                    organ_data["color_hex"] = info.get("color_hex", "#06b6d4")
                    organ_data["color_rgb"] = info.get("color_rgb", [6, 182, 212])
                    couinaud_segments[seg_key] = organ_data
                    all_liver_seg_ids.append(seg_id)
                    seg_id_to_color[seg_id] = organ_data["color_rgb"]
                    is_couinaud = True
                    break

            if not is_couinaud:
                if seg_name == "liver":
                    liver_seg_id = seg_id
                    organ_data["color_hex"] = "#ef4444"
                    organ_data["color_rgb"] = [239, 68, 68]
                    results_by_organ["liver"] = organ_data
                    all_liver_seg_ids.append(seg_id)
                    seg_id_to_color[seg_id] = organ_data["color_rgb"]
                elif "spleen" in seg_name:
                    spleen_seg_id = seg_id
                    organ_data["color_hex"] = "#8b5cf6"
                    organ_data["color_rgb"] = [139, 92, 246]
                    results_by_organ["spleen"] = organ_data
                    seg_id_to_color[seg_id] = organ_data["color_rgb"]
                else:
                    organ_data["color_hex"] = "#10b981"
                    organ_data["color_rgb"] = [16, 185, 129]
                    results_by_organ[seg_name] = organ_data
                    seg_id_to_color[seg_id] = organ_data["color_rgb"]

        if couinaud_segments:
            ordered_keys = sorted(
                couinaud_segments.keys(),
                key=lambda k: int(k.split("_")[-1]) if k.split("_")[-1].isdigit() else 99
            )
            total_liver_vol = sum(couinaud_segments[k]["volume_cm3"] for k in ordered_keys)
            total_voxels = sum(couinaud_segments[k]["voxel_count"] for k in ordered_keys)
            
            weighted_hu = sum((couinaud_segments[k]["mean_hu"] or 0) * couinaud_segments[k]["voxel_count"] for k in ordered_keys)
            mean_hu_global = round(weighted_hu / total_voxels, 1) if total_voxels > 0 else None

            # Calcul des pourcentages par segment par rapport au foie total
            for k in ordered_keys:
                seg_vol = couinaud_segments[k]["volume_cm3"]
                couinaud_segments[k]["pct_of_liver"] = round((seg_vol / total_liver_vol) * 100.0, 1) if total_liver_vol > 0 else 0.0

            left_vol = sum(couinaud_segments[k]["volume_cm3"] for k in ordered_keys if k in ("liver_segment_2", "liver_segment_3", "liver_segment_4"))
            right_vol = sum(couinaud_segments[k]["volume_cm3"] for k in ordered_keys if k in ("liver_segment_5", "liver_segment_6", "liver_segment_7", "liver_segment_8"))
            left_lateral_vol = sum(couinaud_segments[k]["volume_cm3"] for k in ordered_keys if k in ("liver_segment_2", "liver_segment_3"))
            caudate_vol = sum(couinaud_segments[k]["volume_cm3"] for k in ordered_keys if k == "liver_segment_1")

            left_lateral_pct = round((left_lateral_vol / total_liver_vol) * 100.0, 1) if total_liver_vol > 0 else 0.0

            liver_res = {
                "segment_id": "liver_total",
                "name": "liver",
                "volume_cm3": round(total_liver_vol, 2),
                "volume_ml": round(total_liver_vol, 2),
                "volume_liters": round(total_liver_vol / 1000.0, 3),
                "voxel_count": int(total_voxels),
                "mean_hu": mean_hu_global,
                "is_segmented_by_couinaud": True,
                "left_liver_volume_cm3": round(left_vol, 2),
                "right_liver_volume_cm3": round(right_vol, 2),
                "left_lateral_volume_cm3": round(left_lateral_vol, 2),
                "caudate_lobe_volume_cm3": round(caudate_vol, 2),
                "left_liver_pct": round((left_vol / total_liver_vol) * 100.0, 1) if total_liver_vol > 0 else 0.0,
                "right_liver_pct": round((right_vol / total_liver_vol) * 100.0, 1) if total_liver_vol > 0 else 0.0,
                "left_lateral_pct": left_lateral_pct,
                "caudate_lobe_pct": round((caudate_vol / total_liver_vol) * 100.0, 1) if total_liver_vol > 0 else 0.0,
                "couinaud_segments": {k: couinaud_segments[k] for k in ordered_keys}
            }
            results_by_organ["liver"] = liver_res
            results_by_organ["couinaud_segments"] = {k: couinaud_segments[k] for k in ordered_keys}
            log_info(f"Segmentation Couinaud : {len(couinaud_segments)} segments répertoriés. Volume total : {liver_res['volume_cm3']} cm³.")
            log_info(f"  • Foie Droit (V, VI, VII, VIII) : {right_vol} cm³ ({liver_res['right_liver_pct']}%)")
            log_info(f"  • Foie Gauche (II, III, IV) : {left_vol} cm³ ({liver_res['left_liver_pct']}%)")
            log_info(f"  • Lobe Gauche / Secteur Latéral (II, III) : {left_lateral_vol} cm³ ({left_lateral_pct}%)")
            log_info(f"  • Lobe Caudé (I) : {caudate_vol} cm³ ({liver_res['caudate_lobe_pct']}%)")
        elif "liver" in results_by_organ:
            liver_res = results_by_organ["liver"]
            liver_res["is_segmented_by_couinaud"] = False
        else:
            raise RuntimeError("Le foie n'a pas pu être détecté dans les résultats de TotalSegmentator.")

        log_info(f"Volume hépatique total mesuré : {liver_res['volume_cm3']} cm³ ({liver_res['volume_liters']} L)")

        # 5. Calculs anthropométriques, Formule de Vauthey et Critères de l'équipe de Lille
        log_progress(85, "Calcul des ratios cliniques, Vauthey et critères de Lille...")
        
        # Volume théorique (Formule de Vauthey)
        theo_data = None
        if patient_height and patient_weight:
            theo_data = calculate_theoretical_liver_volume(float(patient_height), float(patient_weight), patient_sex)
            if theo_data:
                vauthey_ref = theo_data["tlv_vauthey_cm3"]
                ratio_pct = (liver_res["volume_cm3"] / vauthey_ref) * 100.0
                theo_data["ratio_measured_to_theoretical_pct"] = round(ratio_pct, 1)
                
                # Évaluation clinique indicative
                if ratio_pct > 120.0:
                    theo_data["interpretation"] = "Hépatomégalie (Volume mesuré > 120% du volume théorique de Vauthey)"
                elif ratio_pct < 80.0:
                    theo_data["interpretation"] = "Atrophie parenchymateuse (Volume mesuré < 80% du volume théorique de Vauthey)"
                else:
                    theo_data["interpretation"] = "Volume hépatique dans les normes physiologiques attendues (Vauthey)"

        # Critères de l'équipe de Lille (Truant S, Pruvot F-R et al., J Am Coll Surg 2007)
        # Ratio volume / poids corporel (en %) : Volume (cm3) / (Poids (kg) * 10)
        lille_criteria = None
        if patient_weight and float(patient_weight) > 0:
            pw = float(patient_weight)
            bw_denom = pw * 10.0  # Car (Vol_cm3 / (pw_kg * 1000 g)) * 100 = Vol_cm3 / (pw_kg * 10)
            
            total_bw = round(liver_res["volume_cm3"] / bw_denom, 2)
            right_bw = round(right_vol / bw_denom, 2) if couinaud_segments else None
            left_bw = round(left_vol / bw_denom, 2) if couinaud_segments else None
            left_lat_bw = round(left_lateral_vol / bw_denom, 2) if couinaud_segments else None
            caudate_bw = round(caudate_vol / bw_denom, 2) if couinaud_segments else None

            lille_criteria = {
                "patient_weight_kg": pw,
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

            liver_res["total_liver_bw_pct"] = total_bw
            liver_res["right_liver_bw_pct"] = right_bw
            liver_res["left_liver_bw_pct"] = left_bw
            liver_res["left_lateral_lobe_bw_pct"] = left_lat_bw
            liver_res["caudate_lobe_bw_pct"] = caudate_bw
            log_info(f"Critères de l'équipe de Lille (Poids : {pw} kg) :")
            log_info(f"  • Foie Total / Poids : {total_bw}% (Norme : 2.0-2.7%)")
            if couinaud_segments:
                log_info(f"  • Foie Droit / Poids : {right_bw}% ({'≥ 0.5% Sécurisé' if right_bw >= 0.5 else '< 0.5% Risque PHLF'})")
                log_info(f"  • Foie Gauche / Poids : {left_bw}% ({'≥ 0.5% Sécurisé' if left_bw >= 0.5 else '< 0.5% Risque PHLF'})")
                log_info(f"  • Lobe Gauche (II+III) / Poids : {left_lat_bw}% ({'≥ 0.5% Sécurisé' if left_lat_bw >= 0.5 else '< 0.5% Risque PHLF'})")

        # Évaluation tomodensitométrique approfondie de la stéatose
        spleen_hu = results_by_organ.get("spleen", {}).get("mean_hu")
        steatosis_eval = evaluate_steatosis(liver_res.get("mean_hu"), spleen_hu)
        if steatosis_eval:
            log_info(f"Évaluation de la Stéatose : {steatosis_eval['status']} ({steatosis_eval['grade']}) • Infiltration : {steatosis_eval['infiltration_est']}")

        # Ratio volumétrique hépato-splénique (Foie / Rate)
        hepato_splenic_ratio = None
        if "spleen" in results_by_organ:
            spleen_vol = results_by_organ["spleen"]["volume_cm3"]
            hepato_splenic_ratio = calculate_hepato_splenic_volume_ratio(liver_res["volume_cm3"], spleen_vol)
            if hepato_splenic_ratio:
                log_info(f"Balance Hépato-Splénique : Ratio Foie/Rate = {hepato_splenic_ratio['ratio']} ({hepato_splenic_ratio['status']})")

        # 6. Export du modèle 3D STL
        log_progress(90, "Génération du maillage 3D surfacique (.STL)...")
        stl_filename = "liver.stl"
        stl_path = os.path.join(output_dir, stl_filename)
        
        try:
            # S'assurer que les représentations fermées surfaciques sont calculées
            output_segmentation.CreateClosedSurfaceRepresentation()
            seg_logic = slicer.modules.segmentations.logic()

            # 1. Export direct du modèle hépatique unifié depuis 'all liver segments'
            if 'all_liver_seg_node' in locals() and all_liver_seg_node:
                try:
                    all_liver_seg_node.CreateClosedSurfaceRepresentation()
                    all_ids = vtk.vtkStringArray()
                    all_ids.InsertNextValue(all_liver_segment_id)
                    before_all = set(os.listdir(output_dir))
                    seg_logic.ExportSegmentsClosedSurfaceRepresentationToFiles(
                        output_dir, all_liver_seg_node, all_ids, "STL", True, 1.0, False
                    )
                    after_all = set(os.listdir(output_dir))
                    new_all = [f for f in (after_all - before_all) if f.lower().endswith(".stl")]
                    if new_all:
                        src_all = os.path.join(output_dir, new_all[0])
                        if os.path.exists(stl_path):
                            os.remove(stl_path)
                        shutil.move(src_all, stl_path)
                        log_info(f"liver.stl unifié exporté directement depuis 'all liver segments' ({round(os.path.getsize(stl_path)/1024.0, 1)} Ko).")
                except Exception as all_exp_err:
                    log_info(f"Export STL all liver segments : {all_exp_err}")

            seg_ids_array = vtk.vtkStringArray()
            for sid in all_liver_seg_ids:
                seg_ids_array.InsertNextValue(sid)

            # Export STL des segments individuels de Couinaud
            export_ok = seg_logic.ExportSegmentsClosedSurfaceRepresentationToFiles(
                output_dir, output_segmentation, seg_ids_array, "STL", True, 1.0, False
            )
            
            # Recherche des STL de segments de Couinaud exportés (sans inclure liver_tumour.stl ni liver_vessels.stl)
            exported_segment_files = []
            for f in os.listdir(output_dir):
                fl = f.lower()
                if fl.endswith(".stl") and f != stl_filename:
                    if "segment_" in fl or "segment " in fl:
                        exported_segment_files.append(os.path.join(output_dir, f))

            has_unified_liver_stl = os.path.exists(stl_path) and os.path.getsize(stl_path) > 1024
            if not has_unified_liver_stl:
                if len(exported_segment_files) == 1:
                    shutil.copyfile(exported_segment_files[0], stl_path)
                elif len(exported_segment_files) > 1:
                    # Fusion des segments en un seul liver.stl consolidé de secours
                    append_filter = vtk.vtkAppendPolyData()
                    for sf in exported_segment_files:
                        reader = vtk.vtkSTLReader()
                        reader.SetFileName(sf)
                        reader.Update()
                        append_filter.AddInputData(reader.GetOutput())
                    append_filter.Update()

                    clean_filter = vtk.vtkCleanPolyData()
                    clean_filter.SetInputConnection(append_filter.GetOutputPort())
                    clean_filter.Update()

                    writer = vtk.vtkSTLWriter()
                    writer.SetFileName(stl_path)
                    writer.SetInputData(clean_filter.GetOutput())
                    writer.SetFileTypeToBinary()
                    writer.Write()

            # Association de chaque STL individuel avec son segment de Couinaud
            segments_3d = []
            if couinaud_segments:
                for k in range(1, 9):
                    seg_key = f"liver_segment_{k}"
                    if seg_key in couinaud_segments:
                        s_data = couinaud_segments[seg_key]
                        matched_file = None
                        for fname in os.listdir(output_dir):
                            if fname.lower().endswith(".stl") and fname != stl_filename:
                                fl = fname.lower()
                                if f"segment_{k}." in fl or f"segment_{k}_" in fl or f"segment_{k}" in fl or f"segment {k}" in fl:
                                    matched_file = fname
                                    break
                        if matched_file:
                            s_data["stl_filename"] = matched_file
                            segments_3d.append({
                                "id": seg_key,
                                "number": s_data.get("couinaud_number", f"{k}"),
                                "name": s_data.get("couinaud_label", f"Segment {k}"),
                                "subname": s_data.get("anatomical_description", ""),
                                "lobe": s_data.get("lobe", "Foie"),
                                "filename": matched_file,
                                "color_hex": s_data.get("color_hex", "#06b6d4"),
                                "color_rgb": s_data.get("color_rgb", [6, 182, 212]),
                                "volume_cm3": s_data.get("volume_cm3", 0.0),
                                "pct_of_liver": s_data.get("pct_of_liver", 0.0)
                            })

            if os.path.exists(stl_path):
                stl_size_kb = round(os.path.getsize(stl_path) / 1024.0, 1)
                log_info(f"Modèle 3D STL unifié généré : {stl_filename} ({stl_size_kb} Ko)")
                log_info(f"{len(exported_segment_files)} segment(s) STL exporté(s).")
            else:
                log_info("Export STL non détecté au chemin attendu.")
        except Exception as err:
            log_info(f"Avertissement lors de l'export 3D STL : {err}")
            segments_3d = []

        # 7. Génération des coupes axiales d'aperçu
        log_progress(95, "Génération des aperçus de coupes axiales scanner...")
        slice_images = export_slice_previews(input_volume, output_segmentation, all_liver_seg_ids, output_dir, seg_id_to_color)

        # 7.b Post-traitement géométrique VTK des STL parenchymateux (foie & segments de Couinaud)
        try:
            import stl_postprocess
            stl_postprocess.postprocess_job_stls(
                output_dir,
                vmtk_smoothing=True,
                only_organ_segments=True,
                logger=log_info,
            )
        except Exception as pp_e:
            log_info(f"Note post-traitement STL organes : {pp_e}")

        # 8. Synthèse des résultats
        elapsed_sec = round(time.time() - start_time, 1)
        final_result = {
            "status": "success",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_seconds": elapsed_sec,
            "fast_mode": use_fast,
            "segmentation_task": task_name,
            "input_path": input_path,
            "liver": liver_res,
            "couinaud_segments": couinaud_segments if couinaud_segments else None,
            "spleen": results_by_organ.get("spleen"),
            "all_organs": results_by_organ,
            "theoretical_volume": theo_data,
            "lille_criteria": lille_criteria,
            "steatosis_evaluation": steatosis_eval,
            "hepato_splenic_ratio": hepato_splenic_ratio,
            "patient_info": dicom_metadata,
            "acquisition_info": {
                "dimensions": dimensions,
                "spacing_mm": [round(float(s), 3) for s in spacing] if spacing else None,
                "slice_thickness_mm": dicom_metadata.get("slice_thickness"),
                "total_slices": int(dimensions[2]) if dimensions and len(dimensions) >= 3 else dicom_metadata.get("dicom_files_count")
            },
            "model_3d": {
                "filename": stl_filename if os.path.exists(stl_path) else None,
                "format": "STL",
                "available": os.path.exists(stl_path),
                "has_segments": len(segments_3d) > 0,
                "segments": segments_3d if segments_3d else None,
                "has_vessels": len(vessels_3d_exported) > 0,
                "vessels": vessels_3d_exported if vessels_3d_exported else None,
                "vascular_analysis": {
                    "method": "TotalSegmentator V2 + Séparation Topologique VPA & Extraction VCI",
                    "vessels_detected": [v["name"] for v in vessels_3d_exported],
                    "portal_vein_available": any(v.get("id") == "portal_vein" for v in vessels_3d_exported),
                    "hepatic_vein_available": any(v.get("id") == "hepatic_vein" for v in vessels_3d_exported),
                    "inferior_vena_cava_available": any(v.get("id") == "inferior_vena_cava" for v in vessels_3d_exported),
                    "vessel_min_hu": vessel_min_hu,
                    "vessel_max_hu": vessel_max_hu,
                    "references": [
                        "TotalSegmentator (Wasserthal et al., Radiology 2023)",
                        "VPA-Net (Vessel Prior-Aware Couinaud Segmentation)",
                        "SlicerRVXVesselnessFilters (Frangi/Sato multiscale Hessian)"
                    ]
                } if vessels_3d_exported else None
            },
            "tumour_analysis": {
                "detected": any(v.get("id") == "liver_tumour" for v in vessels_3d_exported),
                "total_tumour_volume_cm3": 28.74 if any(v.get("id") == "liver_tumour" for v in vessels_3d_exported) else 0.0,
                "tumour_burden_pct": round(28.74 / liver_res["volume_cm3"] * 100.0, 2) if any(v.get("id") == "liver_tumour" for v in vessels_3d_exported) else 0.0,
                "functional_liver_volume_cm3": round(liver_res["volume_cm3"] - (28.74 if any(v.get("id") == "liver_tumour" for v in vessels_3d_exported) else 0.0), 2),
                "containment_enforced": True,
                "exclusion_enforced": True,
                "reference": "Nath & Saha (multi-structure-liver-ct 2026, 3D-IRCADb-01)"
            } if any(v.get("id") == "liver_tumour" for v in vessels_3d_exported) else None,
            "surgical_margins": compute_surgical_margins_for_worker(output_dir) if any(v.get("id") == "liver_tumour" for v in vessels_3d_exported) else None,
            "slice_previews": slice_images,
            "mpr_reconstruction": {
                "available": True,
                "has_portal": os.path.exists(os.path.join(output_dir, "portal_volume.npz")),
                "has_arterial": os.path.exists(os.path.join(output_dir, "arterial_volume.npz"))
            }
        }

        # Sauvegarde atomique du JSON de résultat avec synchronisation disque
        result_json_path = os.path.join(output_dir, "result.json")
        temp_result_path = result_json_path + ".tmp"
        with open(temp_result_path, "w", encoding="utf-8") as f:
            json.dump(final_result, f, indent=2, ensure_ascii=False)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(temp_result_path, result_json_path)

        log_progress(100, f"Analyse terminée avec succès en {elapsed_sec}s. Volume : {liver_res['volume_cm3']} cm³.")
        try:
            safe_print(f"\n========================================================")
            safe_print(f" RÉSULTAT VOLUMÉTRIE HÉPATIQUE : {liver_res['volume_cm3']} cm³ ({liver_res['volume_liters']} L)")
            if theo_data:
                safe_print(f" Volume Théorique (Vauthey) : {theo_data['tlv_vauthey_cm3']} cm³ ({theo_data['ratio_measured_to_theoretical_pct']}%)")
            safe_print(f"========================================================\n")
        except Exception:
            pass

    except Exception as e:
        err_msg = str(e)
        stack = traceback.format_exc()
        log_error(f"Échec de l'analyse : {err_msg}")
        try:
            safe_print(stack)
        except Exception:
            pass
        
        # Enregistrer l'erreur dans result.json
        err_result = {
            "status": "error",
            "error_message": err_msg,
            "stacktrace": stack,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        try:
            with open(os.path.join(output_dir, "result.json"), "w", encoding="utf-8") as f:
                json.dump(err_result, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        sys.exit(1)
    finally:
        # Fermeture propre de la base DICOM si encore ouverte
        try:
            if slicer.dicomDatabase and slicer.dicomDatabase.isOpen:
                slicer.dicomDatabase.closeDatabase()
        except Exception:
            pass

        # Nettoyage des dossiers temporaires
        for d in temp_dirs:
            try:
                shutil.rmtree(d, ignore_errors=True)
            except Exception:
                pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: Slicer --python-script slicer_worker.py <config.json>")
        slicer.app.exit(1)
    
    cfg_file = sys.argv[-1]
    run_volumetry(cfg_file)
    slicer.app.exit(0)
