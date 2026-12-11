#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mlx_engine.py
-------------
Moteur d'accélération native Apple Silicon (GPU Metal / Framework Apple MLX)
basé sur `MedMLX/nnunet-mlx` (https://github.com/MedMLX/nnunet-mlx) et
`MedMLX/totalsegmentator-mlx`.

Pourquoi ce module est décisif sur Mac Apple Silicon (M1/M2/M3/M4) :
- Le binaire `PythonSlicer` embarqué dans 3D Slicer sur macOS est compilé en `x86_64`
  et s'exécute via l'émulation Rosetta 2 uniquement sur le CPU (sans accès au GPU Metal).
- Ce moteur `mlx_engine.py` s'exécute avec l'interpréteur Python 3.13 natif `arm64` du Mac
  (ou est appelé en sous-processus `arm64` depuis `slicer_worker.py` / `openpvhv_engine.py`),
  ce qui permet d'exécuter les modèles `nnU-Net v2` (OpenPVHV, Segments de Couinaud,
  Vaisseaux & Tumeurs hépatiques, MedMLX/nnunet-liver-mlx, MedMLX/totalsegmentator-mlx)
  directement sur le GPU Metal de la puce Apple Silicon via `nnunet-mlx` (.safetensors).
"""

import os
import sys
import json
import time
import shutil
import platform
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
MLX_MODELS_DIR = os.path.join(MODELS_DIR, "mlx")
OPENPVHV_PT_DIR = os.path.join(MODELS_DIR, "openpvhv")

# Dossiers de sortie des modèles convertis en .safetensors pour nnunet-mlx
MLX_OPENPVHV_DIR = os.path.join(MLX_MODELS_DIR, "openpvhv_mlx")
MLX_LIVER_TUMOR_DIR = os.path.join(MLX_MODELS_DIR, "nnunet_liver_mlx")
MLX_TOTALSEG_DIR = os.path.join(MLX_MODELS_DIR, "totalsegmentator_mlx")
MLX_COUINAUD_DIR = os.path.join(MLX_MODELS_DIR, "couinaud_segments_mlx")
MLX_LIVER_VESSELS_DIR = os.path.join(MLX_MODELS_DIR, "liver_vessels_mlx")
MLX_MEDSAM2_DIR = os.path.join(MLX_MODELS_DIR, "medsam2_ct_lesion_mlx")


def find_arm64_mlx_python() -> Optional[str]:
    """
    Identifie l'interpréteur Python 3 `arm64` natif disposant de `mlx` et `nnunet_mlx`.
    Fonctionne même lorsqu'il est appelé depuis le processus `x86_64` (Rosetta) de 3D Slicer.
    """
    candidates = [
        "/opt/miniconda3/bin/python3",
        "/opt/homebrew/bin/python3.13",
        "/opt/homebrew/bin/python3",
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3",
        sys.executable,
    ]
    seen = set()
    for cand in candidates:
        if not cand or cand in seen or not os.path.exists(cand):
            continue
        seen.add(cand)
        try:
            # Si le processus courant est déjà cet interpréteur en arm64, vérification directe
            if os.path.abspath(cand) == os.path.abspath(sys.executable) and platform.machine() == "arm64":
                import importlib.util
                if importlib.util.find_spec("nnunet_mlx") is not None and importlib.util.find_spec("mlx") is not None:
                    return cand
            # Sinon, vérification via sous-processus arm64
            cmd = [cand, "-c", "import platform, mlx.core, nnunet_mlx; assert platform.machine() == 'arm64'"]
            if os.path.exists("/usr/bin/arch"):
                cmd = ["/usr/bin/arch", "-arm64"] + cmd
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            if res.returncode == 0:
                return cand
        except Exception:
            continue
    return None


def is_current_process_arm64_mlx() -> bool:
    """Retourne True si le processus Python actuel est en arm64 et possède `nnunet_mlx`."""
    if platform.machine() != "arm64":
        return False
    try:
        import importlib.util
        return (
            importlib.util.find_spec("mlx") is not None
            and importlib.util.find_spec("nnunet_mlx") is not None
        )
    except Exception:
        return False


def _has_converted_safetensors(folder: str) -> bool:
    """Vérifie si un dossier contient un bundle `nnunet-mlx` converti (.safetensors + manifest/plans)."""
    if not folder or not os.path.isdir(folder):
        return False
    for root, _, files in os.walk(folder):
        if any(f.endswith(".safetensors") for f in files):
            return True
    return False


def find_pytorch_nnunet_trainer_dir(root_dir: str) -> Optional[str]:
    """
    Trouve le sous-dossier d'entraînement PyTorch nnU-Net v2 contenant `dataset.json`,
    `plans.json` et au moins un `fold_*/checkpoint_*.pth`.
    """
    if not root_dir or not os.path.isdir(root_dir):
        return None
    for dirpath, _, filenames in os.walk(root_dir):
        if "dataset.json" in filenames and "plans.json" in filenames:
            for sub in os.listdir(dirpath):
                sub_p = os.path.join(dirpath, sub)
                if os.path.isdir(sub_p) and sub.startswith("fold_"):
                    if any(f.endswith(".pth") for f in os.listdir(sub_p)):
                        return dirpath
    return None


def convert_pytorch_nnunet_to_mlx(
    source_trainer_dir: str,
    target_mlx_dir: str,
    folds: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Convertit un modèle PyTorch nnU-Net v2 (`checkpoint_final.pth` ou `checkpoint_best.pth`)
    en bundle natif Apple Silicon MLX (`.safetensors`) via `nnunet_mlx.convert_trained_model`.
    """
    if _has_converted_safetensors(target_mlx_dir):
        return {
            "status": "already_converted",
            "source": source_trainer_dir,
            "destination": target_mlx_dir,
        }

    if not is_current_process_arm64_mlx():
        arm_py = find_arm64_mlx_python()
        if not arm_py:
            raise RuntimeError("Aucun interpréteur Python arm64 avec nnunet-mlx n'a été détecté.")
        cmd = [
            "/usr/bin/arch", "-arm64", arm_py, __file__,
            "--action", "convert",
            "--source", source_trainer_dir,
            "--dest", target_mlx_dir,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if res.returncode != 0:
            raise RuntimeError(f"Échec conversion nnunet-mlx : {res.stderr or res.stdout}")
        return json.loads(res.stdout.strip().splitlines()[-1])

    import nnunet_mlx

    # Détecter automatiquement les folds et le nom du checkpoint (.pth)
    detected_folds = []
    ckpt_name = "checkpoint_final.pth"
    for sub in sorted(os.listdir(source_trainer_dir)):
        sub_p = os.path.join(source_trainer_dir, sub)
        if os.path.isdir(sub_p) and sub.startswith("fold_"):
            raw_fold = sub.replace("fold_", "")
            if raw_fold == "all":
                fold_id = "all"
            elif raw_fold.isdigit():
                fold_id = int(raw_fold)
            else:
                continue
            pth_files = [f for f in os.listdir(sub_p) if f.endswith(".pth")]
            if pth_files:
                detected_folds.append(fold_id)
                if "checkpoint_final.pth" in pth_files:
                    ckpt_name = "checkpoint_final.pth"
                elif "checkpoint_best.pth" in pth_files:
                    ckpt_name = "checkpoint_best.pth"
                else:
                    ckpt_name = pth_files[0]

    use_folds = folds if folds is not None else (detected_folds if detected_folds else None)
    os.makedirs(os.path.dirname(target_mlx_dir), exist_ok=True)
    if os.path.exists(target_mlx_dir):
        shutil.rmtree(target_mlx_dir, ignore_errors=True)

    t0 = time.time()
    conv_res = nnunet_mlx.convert_trained_model(
        source=source_trainer_dir,
        destination=target_mlx_dir,
        folds=use_folds,
        checkpoint_name=ckpt_name,
    )
    elapsed = round(time.time() - t0, 2)
    return {
        "status": "converted",
        "source": source_trainer_dir,
        "destination": str(getattr(conv_res, "destination", target_mlx_dir)),
        "folds": use_folds,
        "checkpoint_name": ckpt_name,
        "elapsed_seconds": elapsed,
    }


def auto_convert_available_local_models() -> Dict[str, Any]:
    """
    Convertit automatiquement en `.safetensors` (Apple MLX) les modèles PyTorch nnU-Net v2
    déjà présents sur le disque :
    1. OpenPVHV (`Dataset950_HVM_PVHV` dans `models/openpvhv/`)
    2. Les modèles TotalSegmentator locaux (`~/.totalsegmentator/nnunet/results/`) :
       - `liver_segments` (Segments de Couinaud I à VIII)
       - `liver_vessels` (Vaisseaux hépatiques & Tumeurs)
    """
    os.makedirs(MLX_MODELS_DIR, exist_ok=True)
    report = {}

    # 1. OpenPVHV (Veine Porte + Veines Sus-Hépatiques)
    openpvhv_trainer = find_pytorch_nnunet_trainer_dir(OPENPVHV_PT_DIR)
    if openpvhv_trainer:
        try:
            report["openpvhv_mlx"] = convert_pytorch_nnunet_to_mlx(openpvhv_trainer, MLX_OPENPVHV_DIR)
        except Exception as e:
            report["openpvhv_mlx"] = {"status": "error", "error": str(e)}

    # 2. Modèles TotalSegmentator locaux dans ~/.totalsegmentator/nnunet/results
    ts_results_root = os.path.expanduser("~/.totalsegmentator/nnunet/results")
    if os.path.isdir(ts_results_root):
        for entry in sorted(os.listdir(ts_results_root)):
            entry_path = os.path.join(ts_results_root, entry)
            if not os.path.isdir(entry_path):
                continue
            low = entry.lower()
            trainer_dir = find_pytorch_nnunet_trainer_dir(entry_path)
            if not trainer_dir:
                continue
            label_names = set()
            ds_json_p = os.path.join(trainer_dir, "dataset.json")
            if os.path.exists(ds_json_p):
                try:
                    with open(ds_json_p, "r", encoding="utf-8") as f:
                        ds_meta = json.load(f)
                    raw_labels = ds_meta.get("labels", {})
                    if isinstance(raw_labels, dict):
                        label_names = {str(k).lower() for k in raw_labels.keys()} | {str(v).lower() for v in raw_labels.values()}
                except Exception:
                    pass

            if "liver_segment_1" in label_names or "liver_segments" in low:
                try:
                    report["couinaud_segments_mlx"] = convert_pytorch_nnunet_to_mlx(trainer_dir, MLX_COUINAUD_DIR)
                except Exception as e:
                    report["couinaud_segments_mlx"] = {"status": "error", "error": str(e), "entry": entry}
            elif "liver_vessels" in label_names or "liver_tumor" in label_names or "liver_vessels" in low or "258" in low:
                try:
                    report["liver_vessels_mlx"] = convert_pytorch_nnunet_to_mlx(trainer_dir, MLX_LIVER_VESSELS_DIR)
                except Exception as e:
                    report["liver_vessels_mlx"] = {"status": "error", "error": str(e), "entry": entry}
            elif "liver" in label_names and "spleen" in label_names:
                try:
                    report["totalsegmentator_mlx"] = convert_pytorch_nnunet_to_mlx(trainer_dir, MLX_TOTALSEG_DIR)
                except Exception as e:
                    report["totalsegmentator_mlx"] = {"status": "error", "error": str(e), "entry": entry}

    return report


def download_medmlx_huggingface_model(repo_id: str = "MedMLX/nnunet-liver-mlx", target_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    Télécharge un modèle natif `.safetensors` depuis la collection Hugging Face `MedMLX`
    (ex: `MedMLX/nnunet-liver-mlx` pour Foie + Tumeurs, ou `MedMLX/totalsegmentator-mlx`).
    """
    if target_dir is None:
        if "totalsegmentator" in repo_id.lower():
            target_dir = MLX_TOTALSEG_DIR
        else:
            target_dir = MLX_LIVER_TUMOR_DIR

    os.makedirs(target_dir, exist_ok=True)
    from huggingface_hub import snapshot_download
    t0 = time.time()
    local_path = snapshot_download(repo_id=repo_id, local_dir=target_dir)
    elapsed = round(time.time() - t0, 2)
    return {
        "status": "downloaded",
        "repo_id": repo_id,
        "local_dir": local_path,
        "elapsed_seconds": elapsed,
    }


def run_nnunet_mlx_inference(
    weights_dir: str,
    input_nifti_path: str,
    output_dir: str,
    step_fraction: float = 0.5,
    use_mirroring: bool = False,
) -> Dict[str, Any]:
    """
    Exécute l'inférence 3D `nnunet-mlx` sur le GPU Metal d'Apple Silicon (`arm64`).
    Si cette fonction est appelée depuis le processus `x86_64` de 3D Slicer, elle délègue
    automatiquement l'exécution au Python `arm64` natif du Mac en sous-processus.
    """
    if not os.path.exists(input_nifti_path):
        raise FileNotFoundError(f"Volume NIfTI introuvable : {input_nifti_path}")
    if not _has_converted_safetensors(weights_dir):
        raise FileNotFoundError(f"Aucun modèle MLX (.safetensors) trouvé dans : {weights_dir}")

    os.makedirs(output_dir, exist_ok=True)

    # Si on est dans 3D Slicer (x86_64 Rosetta), lancer en sous-processus arm64 natif !
    if not is_current_process_arm64_mlx():
        arm_py = find_arm64_mlx_python()
        if not arm_py:
            raise RuntimeError("Python arm64 avec nnunet-mlx non disponible.")
        cmd = [
            "/usr/bin/arch", "-arm64", arm_py, __file__,
            "--action", "predict",
            "--weights", weights_dir,
            "--input", input_nifti_path,
            "--output", output_dir,
            "--step-fraction", str(step_fraction),
        ]
        if use_mirroring:
            cmd.append("--mirroring")
        t0 = time.time()
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if res.returncode != 0:
            raise RuntimeError(f"Erreur inférence GPU nnunet-mlx : {res.stderr or res.stdout}")
        out_lines = [l.strip() for l in res.stdout.strip().splitlines() if l.strip()]
        return json.loads(out_lines[-1])

    import mlx.core as mx
    import nnunet_mlx

    # Détecter les folds disponibles dans le bundle MLX
    folds_found = None
    manifest_p = os.path.join(weights_dir, "conversion.json")
    if not os.path.exists(manifest_p):
        manifest_p = os.path.join(weights_dir, "conversion_manifest.json")
    if os.path.exists(manifest_p):
        try:
            with open(manifest_p, "r", encoding="utf-8") as f:
                mf = json.load(f)
            if mf.get("folds"):
                folds_found = [int(x) if str(x).isdigit() else x for x in mf["folds"]]
        except Exception:
            pass
    if not folds_found:
        folds_list = []
        for root, dirs, _ in os.walk(weights_dir):
            for d in dirs:
                if d.startswith("fold_"):
                    rf = d.replace("fold_", "")
                    if rf == "all":
                        folds_list.append("all")
                    elif rf.isdigit():
                        folds_list.append(int(rf))
        if folds_list:
            folds_found = sorted(list(set(folds_list)), key=lambda x: str(x))

    t0 = time.time()
    result = nnunet_mlx.run(
        weights_path=weights_dir,
        image_paths=[input_nifti_path],
        output_dir=output_dir,
        overwrite=True,
        folds=folds_found,
        step_fraction=step_fraction,
        use_mirroring=use_mirroring,
    )
    elapsed = round(time.time() - t0, 2)

    # Trouver le masque NIfTI généré dans output_dir
    mask_path = None
    if hasattr(result, "outputs") and isinstance(result.outputs, dict):
        mask_path = result.outputs.get("mask") or result.outputs.get("prediction")
    elif isinstance(result, dict) and "outputs" in result:
        outs = result["outputs"]
        if isinstance(outs, dict):
            mask_path = outs.get("mask") or outs.get("prediction")

    if not mask_path or not os.path.exists(str(mask_path)):
        for f in sorted(os.listdir(output_dir)):
            if f.endswith((".nii.gz", ".nii")):
                mask_path = os.path.join(output_dir, f)
                break

    return {
        "status": "success",
        "engine": "nnunet-mlx (Apple Silicon Metal GPU)",
        "device": str(mx.default_device()),
        "weights_dir": weights_dir,
        "mask_path": str(mask_path) if mask_path else None,
        "elapsed_seconds": elapsed,
    }


def predict_npy_array_with_mlx(
    ct_zyx: "np.ndarray",
    spacing_zyx: Tuple[float, float, float],
    model_key: str = "openpvhv_mlx",
    step_fraction: float = 0.5,
    use_mirroring: bool = False,
) -> Optional["np.ndarray"]:
    """
    Exécute un modèle `nnunet-mlx` (`.safetensors`) sur le GPU Metal d'Apple Silicon
    directement à partir d'un tableau NumPy 3D `(Z, Y, X)` et de son espacement `(sz, sy, sx)`.
    Retourne le tableau d'étiquettes entières `(Z, Y, X)` prédit.
    Fonctionne aussi bien depuis le serveur FastAPI (`arm64`) que depuis 3D Slicer (`x86_64`).
    """
    import tempfile
    import numpy as np

    model_dirs = {
        "openpvhv_mlx": MLX_OPENPVHV_DIR,
        "couinaud_segments_mlx": MLX_COUINAUD_DIR,
        "liver_vessels_mlx": MLX_LIVER_VESSELS_DIR,
        "nnunet_liver_mlx": MLX_LIVER_TUMOR_DIR,
        "totalsegmentator_mlx": MLX_TOTALSEG_DIR,
    }
    weights_dir = model_dirs.get(model_key, model_key)
    if not _has_converted_safetensors(weights_dir):
        auto_convert_available_local_models()
    if not _has_converted_safetensors(weights_dir):
        return None

    tmp_dir = tempfile.mkdtemp(prefix=f"hepavol_mlx_{model_key}_")
    try:
        in_nii = os.path.join(tmp_dir, "input_0000.nii.gz")
        out_dir = os.path.join(tmp_dir, "out")
        os.makedirs(out_dir, exist_ok=True)

        sz, sy, sx = float(spacing_zyx[0]), float(spacing_zyx[1]), float(spacing_zyx[2])

        # Écriture du volume NIfTI (SimpleITK ou nibabel)
        wrote_sitk = False
        try:
            import SimpleITK as sitk
            img = sitk.GetImageFromArray(np.ascontiguousarray(ct_zyx, dtype=np.float32))
            img.SetSpacing((sx, sy, sz))
            sitk.WriteImage(img, in_nii)
            wrote_sitk = True
        except Exception:
            import nibabel as nib
            # nibabel attend (X, Y, Z)
            arr_xyz = np.ascontiguousarray(np.transpose(ct_zyx, (2, 1, 0)), dtype=np.float32)
            aff = np.diag([sx, sy, sz, 1.0])
            nib.save(nib.Nifti1Image(arr_xyz, aff), in_nii)

        res = run_nnunet_mlx_inference(
            weights_dir=weights_dir,
            input_nifti_path=in_nii,
            output_dir=out_dir,
            step_fraction=step_fraction,
            use_mirroring=use_mirroring,
        )
        mask_p = res.get("mask_path")
        if not mask_p or not os.path.exists(mask_p):
            return None

        if wrote_sitk:
            try:
                import SimpleITK as sitk
                seg_img = sitk.ReadImage(mask_p)
                seg_zyx = sitk.GetArrayFromImage(seg_img).astype(np.uint8)
                return seg_zyx
            except Exception:
                pass

        import nibabel as nib
        seg_nib = nib.load(mask_p)
        seg_xyz = np.asarray(seg_nib.dataobj, dtype=np.uint8)
        seg_zyx = np.transpose(seg_xyz, (2, 1, 0))
        return seg_zyx
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def run_medsam2_mlx_3d(
    ct_zyx: "np.ndarray",
    spacing_zyx: Tuple[float, float, float],
    z_idx: int,
    x_px: int,
    y_px: int,
    box_px: Optional[List[int]] = None,
    hu_window: Tuple[float, float] = (-160.0, 240.0),
) -> Optional["np.ndarray"]:
    """
    Exécute `MedMLX/medsam2-mlx` (`MedSAM2_CTLesion.safetensors`) sur le GPU Metal d'Apple Silicon
    pour segmenter et propager en 3D une lésion / structure depuis un clic `(z_idx, x_px, y_px)`
    ou une boîte `box_px`. Retourne le masque booléen `(Z, Y, X)`.
    """
    import tempfile
    import numpy as np

    if not _has_converted_safetensors(MLX_MEDSAM2_DIR):
        return None

    Z, Y, X = ct_zyx.shape
    z_start = max(0, int(z_idx) - 55)
    z_end = min(Z, int(z_idx) + 56)
    sub_zyx = ct_zyx[z_start:z_end]
    frame_idx = int(z_idx) - z_start

    if not is_current_process_arm64_mlx():
        arm_py = find_arm64_mlx_python()
        if not arm_py:
            return None
        tmp_dir = tempfile.mkdtemp(prefix="hepavol_medsam2_mlx_")
        try:
            in_npz = os.path.join(tmp_dir, "sub_vol.npz")
            out_npz = os.path.join(tmp_dir, "out_mask.npz")
            np.savez(
                in_npz,
                ct_zyx=np.ascontiguousarray(sub_zyx, dtype=np.float32),
                spacing_zyx=np.array(spacing_zyx, dtype=np.float32),
            )
            cmd = [
                "/usr/bin/arch", "-arm64", arm_py, __file__,
                "--action", "medsam2",
                "--input", in_npz,
                "--output", out_npz,
                "--z-idx", str(frame_idx),
                "--x-px", str(int(x_px)),
                "--y-px", str(int(y_px)),
                "--hu-low", str(float(hu_window[0])),
                "--hu-high", str(float(hu_window[1])),
            ]
            if box_px and len(box_px) == 4:
                cmd.extend(["--box", ",".join(str(int(v)) for v in box_px)])
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if res.returncode != 0 or not os.path.exists(out_npz):
                return None
            sub_mask = np.load(out_npz)["mask"].astype(bool)
            full_mask = np.zeros((Z, Y, X), dtype=bool)
            full_mask[z_start:z_end] = sub_mask
            return full_mask
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    import medsam2_mlx
    import nibabel as nib

    tmp_dir = tempfile.mkdtemp(prefix="hepavol_medsam2_run_")
    try:
        in_nii = os.path.join(tmp_dir, "ct_sub.nii.gz")
        out_dir = os.path.join(tmp_dir, "out")
        os.makedirs(out_dir, exist_ok=True)

        sz, sy, sx = float(spacing_zyx[0]), float(spacing_zyx[1]), float(spacing_zyx[2])
        # medsam2_mlx lit les frames sur le 3e axe voxel, avec pixel x/y sur les axes 0/1 :
        # sub_zyx est (D, H=Y, W=X) -> transpose(2, 1, 0) donne (X, Y, D)
        arr_xyd = np.ascontiguousarray(np.transpose(sub_zyx, (2, 1, 0)), dtype=np.float32)
        nib.save(nib.Nifti1Image(arr_xyd, np.diag([sx, sy, sz, 1.0])), in_nii)

        kwargs = dict(
            image_path=in_nii,
            weights_path=MLX_MEDSAM2_DIR,
            checkpoint="MedSAM2_CTLesion.safetensors",
            output_dir=out_dir,
            frame_index=frame_idx,
            obj_id=1,
            hu_window=[float(hu_window[0]), float(hu_window[1])],
            propagation="both",
            stop_after_empty=6,
            apply_postprocessing=True,
            overwrite=True,
        )
        if box_px and len(box_px) == 4:
            kwargs["box_xyxy_pixels"] = [float(v) for v in box_px]
        else:
            kwargs["points_xy_pixels"] = [[float(x_px), float(y_px)]]
            kwargs["point_labels"] = [1]

        res = medsam2_mlx.run(**kwargs)
        mask_p = res.outputs.get("mask") if hasattr(res, "outputs") else os.path.join(out_dir, "mask.nii.gz")
        if not mask_p or not os.path.exists(str(mask_p)):
            return None

        seg_xyd = np.asarray(nib.load(str(mask_p)).dataobj) > 0
        sub_mask = np.transpose(seg_xyd, (2, 1, 0))
        full_mask = np.zeros((Z, Y, X), dtype=bool)
        full_mask[z_start:z_end] = sub_mask
        return full_mask
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)



def check_mlx_status() -> Dict[str, Any]:
    """
    Retourne l'état complet du moteur Apple Silicon `MedMLX / nnunet-mlx`
    ainsi que la liste des modèles `.safetensors` prêts sur le GPU Metal.
    """
    os.makedirs(MLX_MODELS_DIR, exist_ok=True)
    arm_py = find_arm64_mlx_python()

    mlx_ver = None
    nnunet_mlx_ver = None
    totalseg_mlx_ver = None
    metal_device = "Apple M1 Pro (Metal GPU)"

    if is_current_process_arm64_mlx():
        try:
            import mlx.core as mx
            import importlib.metadata as meta
            mlx_ver = meta.version("mlx")
            nnunet_mlx_ver = meta.version("nnunet-mlx")
            totalseg_mlx_ver = meta.version("totalsegmentator-mlx")
            metal_device = str(mx.default_device())
        except Exception:
            pass
    elif arm_py:
        try:
            cmd = [
                "/usr/bin/arch", "-arm64", arm_py, "-c",
                "import json, mlx.core as mx, importlib.metadata as m; "
                "print(json.dumps({'mlx': m.version('mlx'), 'nnunet_mlx': m.version('nnunet-mlx'), "
                "'totalseg_mlx': m.version('totalsegmentator-mlx'), 'device': str(mx.default_device())}))"
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            if res.returncode == 0:
                info = json.loads(res.stdout.strip().splitlines()[-1])
                mlx_ver = info.get("mlx")
                nnunet_mlx_ver = info.get("nnunet_mlx")
                totalseg_mlx_ver = info.get("totalseg_mlx")
                metal_device = info.get("device", metal_device)
        except Exception:
            pass

    openpvhv_ready = _has_converted_safetensors(MLX_OPENPVHV_DIR)
    liver_tumor_ready = _has_converted_safetensors(MLX_LIVER_TUMOR_DIR)
    couinaud_ready = _has_converted_safetensors(MLX_COUINAUD_DIR)
    liver_vessels_ready = _has_converted_safetensors(MLX_LIVER_VESSELS_DIR)
    totalseg_ready = _has_converted_safetensors(MLX_TOTALSEG_DIR)
    medsam2_ready = _has_converted_safetensors(MLX_MEDSAM2_DIR)

    return {
        "available": arm_py is not None,
        "arm64_python": arm_py,
        "mlx_version": mlx_ver,
        "nnunet_mlx_version": nnunet_mlx_ver,
        "totalsegmentator_mlx_version": totalseg_mlx_ver,
        "metal_device": metal_device,
        "models": {
            "openpvhv_mlx": {
                "name": "OpenPVHV-MLX (Veine Porte & Veines Sus-Hépatiques)",
                "ready": openpvhv_ready,
                "path": MLX_OPENPVHV_DIR,
            },
            "couinaud_segments_mlx": {
                "name": "TotalSegmentator Couinaud I–VIII (MLX .safetensors)",
                "ready": couinaud_ready,
                "path": MLX_COUINAUD_DIR,
            },
            "liver_vessels_mlx": {
                "name": "TotalSegmentator Vaisseaux & Tumeurs (MLX .safetensors)",
                "ready": liver_vessels_ready,
                "path": MLX_LIVER_VESSELS_DIR,
            },
            "nnunet_liver_mlx": {
                "name": "MedMLX/nnunet-liver-mlx (Foie + Tumeurs MSD Task03)",
                "ready": liver_tumor_ready,
                "path": MLX_LIVER_TUMOR_DIR,
                "hf_repo": "MedMLX/nnunet-liver-mlx",
            },
            "totalsegmentator_mlx": {
                "name": "MedMLX/totalsegmentator-mlx (Multi-Organes CT)",
                "ready": totalseg_ready,
                "path": MLX_TOTALSEG_DIR,
                "hf_repo": "MedMLX/totalsegmentator-mlx",
            },
            "medsam2_mlx": {
                "name": "MedMLX/medsam2-ct-lesion-mlx (MedSAM2 GPU Metal)",
                "ready": medsam2_ready,
                "path": MLX_MEDSAM2_DIR,
                "hf_repo": "MedMLX/medsam2-ct-lesion-mlx",
            },
        },
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Moteur Apple Silicon MedMLX / nnunet-mlx pour HepaVol")
    parser.add_argument("--action", choices=["status", "auto-convert", "convert", "download-hf", "predict", "medsam2"], default="status")
    parser.add_argument("--source", help="Dossier source du modèle PyTorch nnU-Net v2")
    parser.add_argument("--dest", help="Dossier de destination du bundle MLX (.safetensors)")
    parser.add_argument("--repo", default="MedMLX/nnunet-liver-mlx", help="Dépôt Hugging Face MedMLX")
    parser.add_argument("--weights", help="Dossier du modèle MLX pour l'inférence")
    parser.add_argument("--input", help="Fichier NIfTI (.nii.gz) d'entrée")
    parser.add_argument("--output", help="Dossier de sortie de la prédiction")
    parser.add_argument("--step-fraction", type=float, default=0.5)
    parser.add_argument("--mirroring", action="store_true")
    parser.add_argument("--z-idx", type=int, default=0)
    parser.add_argument("--x-px", type=int, default=256)
    parser.add_argument("--y-px", type=int, default=256)
    parser.add_argument("--hu-low", type=float, default=-160.0)
    parser.add_argument("--hu-high", type=float, default=240.0)
    parser.add_argument("--box", help="Boîte x0,y0,x1,y1")
    args = parser.parse_args()

    if args.action == "status":
        print(json.dumps(check_mlx_status(), indent=2, ensure_ascii=False))
    elif args.action == "auto-convert":
        res = auto_convert_available_local_models()
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.action == "convert":
        res = convert_pytorch_nnunet_to_mlx(args.source, args.dest)
        print(json.dumps(res, ensure_ascii=False))
    elif args.action == "download-hf":
        res = download_medmlx_huggingface_model(args.repo, args.dest)
        print(json.dumps(res, ensure_ascii=False))
    elif args.action == "predict":
        res = run_nnunet_mlx_inference(
            weights_dir=args.weights,
            input_nifti_path=args.input,
            output_dir=args.output,
            step_fraction=args.step_fraction,
            use_mirroring=args.mirroring,
        )
        print(json.dumps(res, ensure_ascii=False))
    elif args.action == "medsam2":
        import numpy as np
        d_in = np.load(args.input)
        box_list = [int(v) for v in args.box.split(",")] if args.box else None
        full_m = run_medsam2_mlx_3d(
            ct_zyx=d_in["ct_zyx"],
            spacing_zyx=tuple(float(v) for v in d_in["spacing_zyx"]),
            z_idx=args.z_idx,
            x_px=args.x_px,
            y_px=args.y_px,
            box_px=box_list,
            hu_window=(args.hu_low, args.hu_high),
        )
        if full_m is not None:
            np.savez_compressed(args.output, mask=full_m.astype(np.uint8))
            print(json.dumps({"status": "success", "voxels": int(np.sum(full_m))}))
        else:
            print(json.dumps({"status": "error"}))
