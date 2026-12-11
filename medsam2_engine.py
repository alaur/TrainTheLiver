#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
medsam2_engine.py
-----------------
Intégration du moteur MedSAM2 (bowang-lab/MedSAM2 — Streaming Memory 3D Segmentation)
pour la segmentation tumorale 3D en 1 clic (ou boîte) directement depuis la coupe CT Web :
1. Si le package `sam2` / `medsam2` et ses poids (`models/medsam2/MedSAM2_latest.pt`) sont installés,
   exécute l'inférence MedSAM2 native.
2. Sinon (mode temps réel intégré sans attente), exécute le moteur de propagation 3D
   streaming coupe-à-coupe (Gradient d'intensité géodésique 2D + Mémoire de centroïde/aire
   sur les coupes supérieures et inférieures) puis génère directement le maillage STL lissé
   en repère LPS (`liver_tumour.stl`) et met à jour les marges R0 (Onglet 5).
"""

import os
import json
import time
import struct
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
from scipy import ndimage

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEDSAM2_MODELS_DIR = os.path.join(BASE_DIR, "models", "medsam2")


def check_medsam2_status() -> Dict[str, Any]:
    os.makedirs(MEDSAM2_MODELS_DIR, exist_ok=True)
    ckpt = None
    for f in os.listdir(MEDSAM2_MODELS_DIR):
        if f.endswith((".pt", ".pth", ".safetensors")):
            ckpt = os.path.join(MEDSAM2_MODELS_DIR, f)
            break

    sam2_pkg = False
    try:
        import importlib.util
        sam2_pkg = importlib.util.find_spec("sam2") is not None
    except Exception:
        pass

    return {
        "engine": "MedSAM2 (3D Streaming Tumor Segmentation)",
        "github_url": "https://github.com/bowang-lab/MedSAM2",
        "native_sam2_installed": sam2_pkg,
        "weights_installed": ckpt is not None,
        "weights_path": ckpt or MEDSAM2_MODELS_DIR,
        "streaming_3d_contour_ready": True
    }


def _segment_2d_lesion_slice(
    slice_hu: np.ndarray,
    seed_y: int,
    seed_x: int,
    box_px: Optional[List[int]] = None,
    ref_mu: Optional[float] = None,
    ref_par: Optional[float] = None
) -> Tuple[np.ndarray, float, float]:
    """
    Segmente une lésion focale sur une coupe axiale 2D autour du clic `(seed_y, seed_x)`
    par contour adaptatif d'intensité & gradient (Chan-Vese local).
    """
    H, W = slice_hu.shape
    sy = int(np.clip(seed_y, 0, H - 1))
    sx = int(np.clip(seed_x, 0, W - 1))

    # Fenêtre locale d'analyse (rayon ~48 px ou boîte utilisateur)
    if box_px and len(box_px) == 4:
        x0, y0, x1, y1 = [int(v) for v in box_px]
        y_min, y_max = max(0, min(y0, y1) - 6), min(H, max(y0, y1) + 6)
        x_min, x_max = max(0, min(x0, x1) - 6), min(W, max(x0, x1) + 6)
    else:
        r_roi = 48
        y_min, y_max = max(0, sy - r_roi), min(H, sy + r_roi + 1)
        x_min, x_max = max(0, sx - r_roi), min(W, sx + r_roi + 1)

    patch = slice_hu[y_min:y_max, x_min:x_max].astype(np.float32)
    ly, lx = sy - y_min, sx - x_min

    # Lissage léger pour stabiliser le gradient CT
    smooth = ndimage.gaussian_filter(patch, sigma=1.0)
    yy, xx = np.ogrid[:patch.shape[0], :patch.shape[1]]
    dist_center = np.sqrt((yy - ly) ** 2 + (xx - lx) ** 2)

    core_vals = smooth[dist_center <= 3.5]
    mu_core = float(np.median(core_vals)) if ref_mu is None else (0.65 * float(np.median(core_vals)) + 0.35 * ref_mu)

    ring_vals = smooth[(dist_center >= 18.0) & (dist_center <= 36.0)]
    if len(ring_vals) > 10:
        mu_par = float(np.median(ring_vals)) if ref_par is None else (0.5 * float(np.median(ring_vals)) + 0.5 * ref_par)
    else:
        mu_par = ref_par if ref_par is not None else (mu_core + 35.0)

    # Seuil adaptatif entre le cœur tumoral et le parenchyme sain environnant
    diff = mu_par - mu_core
    if abs(diff) < 12.0:
        # Lésion iso-dense : tolérance +/- 22 HU autour du cœur
        tol = 22.0
        cand = np.abs(smooth - mu_core) <= tol
    elif diff > 0:
        # Lésion hypodense (ex. métastase / cholangiocarcinome)
        thresh = mu_core + 0.52 * diff
        cand = (smooth <= thresh) & (smooth >= max(-20.0, mu_core - 45.0))
    else:
        # Lésion hypervasculaire (ex. CHC en phase artérielle)
        thresh = mu_core + 0.52 * diff
        cand = (smooth >= thresh) & (smooth <= min(450.0, mu_core + 55.0))

    # Garder uniquement la composante connexe contenant le point de graine (ou la plus proche)
    cand = ndimage.binary_opening(cand, iterations=1)
    cand = ndimage.binary_fill_holes(cand)
    lbl, n_c = ndimage.label(cand)
    out_patch = np.zeros_like(cand, dtype=bool)
    if n_c > 0:
        c_id = int(lbl[ly, lx])
        if c_id == 0:
            # Chercher dans un petit rayon de 4 px
            sub_l = lbl[max(0, ly - 4):ly + 5, max(0, lx - 4):lx + 5]
            nz = sub_l[sub_l > 0]
            if len(nz) > 0:
                c_id = int(nz[0])
        if c_id > 0:
            out_patch = (lbl == c_id)
            out_patch = ndimage.binary_closing(out_patch, iterations=1)

    full_mask = np.zeros_like(slice_hu, dtype=bool)
    full_mask[y_min:y_max, x_min:x_max] = out_patch
    return full_mask, mu_core, mu_par


def _bbox_3d(mask_zyx: np.ndarray, margin: int = 2) -> Optional[Tuple[int, int, int, int, int, int]]:
    """Retourne la boîte englobante 3D (z0, z1, y0, y1, x0, x1) d'un masque booléen en O(Z+Y+X)."""
    Z, Y, X = mask_zyx.shape
    z_any = np.flatnonzero(np.any(mask_zyx, axis=(1, 2)))
    if len(z_any) == 0:
        return None
    y_any = np.flatnonzero(np.any(mask_zyx[z_any[0]:z_any[-1] + 1], axis=(0, 2)))
    x_any = np.flatnonzero(np.any(mask_zyx[z_any[0]:z_any[-1] + 1], axis=(0, 1)))
    if len(y_any) == 0 or len(x_any) == 0:
        return None
    z0 = max(0, int(z_any[0]) - margin)
    z1 = min(Z, int(z_any[-1]) + 1 + margin)
    y0 = max(0, int(y_any[0]) - margin)
    y1 = min(Y, int(y_any[-1]) + 1 + margin)
    x0 = max(0, int(x_any[0]) - margin)
    x1 = min(X, int(x_any[-1]) + 1 + margin)
    return z0, z1, y0, y1, x0, x1


_NPZ_VOL_CACHE: Dict[str, Dict[str, Any]] = {}


def _load_job_volume_cached(job_dir: str, phase: str = "portal") -> Tuple[np.ndarray, np.ndarray, bool, np.ndarray]:
    """Charge et met en cache le volume CT (.npz), son espacement et sa matrice IJK->LPS."""
    npz_name = "arterial_volume.npz" if phase == "arterial" else "portal_volume.npz"
    npz_path = os.path.join(job_dir, npz_name)
    if not os.path.exists(npz_path):
        npz_path = os.path.join(job_dir, "portal_volume.npz")
    if not os.path.exists(npz_path):
        raise FileNotFoundError("Aucun volume CT (.npz) trouvé pour cette analyse.")

    mtime = os.path.getmtime(npz_path)
    cached = _NPZ_VOL_CACHE.get(npz_path)
    if cached and cached.get("mtime") == mtime:
        return cached["vol"], cached["spacing"], cached["has_ijk_lps"], cached["ijk_lps"]

    data = np.load(npz_path)
    vol = data["volume"]
    spacing = data.get("spacing", np.array([0.8, 0.8, 1.5]))
    has_ijk_lps = "ijk_lps" in data
    ijk_lps = _estimate_ijk_lps_matrix(job_dir, vol.shape, spacing, data)

    if len(_NPZ_VOL_CACHE) >= 2:
        oldest = next(iter(_NPZ_VOL_CACHE))
        _NPZ_VOL_CACHE.pop(oldest, None)
    _NPZ_VOL_CACHE[npz_path] = {
        "mtime": mtime,
        "vol": vol,
        "spacing": spacing,
        "has_ijk_lps": has_ijk_lps,
        "ijk_lps": ijk_lps,
    }
    return vol, spacing, has_ijk_lps, ijk_lps


def _mask_to_smoothed_stl_lps(
    mask_zyx: np.ndarray,
    ijk_lps: np.ndarray,
    out_path: str,
    append_existing: bool = True,
    upsample_z: bool = False,
    taubin_iters: int = 22,
) -> int:
    """
    Convertit un masque binaire 3D [Z, Y, X] en maillage STL lissé en repère LPS
    (extraction sur boîte englobante 3D + lissage de Taubin sans retrait) et l'écrit dans `out_path`.
    """
    bbox = _bbox_3d(mask_zyx, margin=2)
    if bbox is None:
        return 0
    z0, z1, y0, y1, x0, x1 = bbox
    sub_mask = mask_zyx[z0:z1, y0:y1, x0:x1]

    # Sur-échantillonnage Z + lissage gaussien 3D anti-escalier pour un maillage organique lisse
    z_scale = 1.0
    try:
        if upsample_z and sub_mask.shape[0] >= 3 and sub_mask.shape[0] <= 180:
            up = ndimage.zoom(sub_mask.astype(np.float32), (2.0, 1.0, 1.0), order=1)
            smooth_f = ndimage.gaussian_filter(up, sigma=(1.15, 0.95, 0.95))
            sub_mask_smooth = smooth_f >= 0.45
            if np.any(sub_mask_smooth):
                sub_mask = sub_mask_smooth
                z_scale = 2.0
        else:
            smooth_f = ndimage.gaussian_filter(sub_mask.astype(np.float32), sigma=0.72)
            sub_mask_smooth = smooth_f >= 0.44
            if np.any(sub_mask_smooth):
                sub_mask = sub_mask_smooth
    except Exception:
        pass

    sZ, sY, sX = sub_mask.shape

    # Pour chaque direction (+/- z, +/- y, +/- x), trouver les voxels de surface dans la sous-boîte
    dirs = [
        ((1, 0, 0), [(0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (0.5, 0.5, 0.5), (0.5, -0.5, 0.5)]),
        ((-1, 0, 0), [(-0.5, -0.5, -0.5), (-0.5, -0.5, 0.5), (-0.5, 0.5, 0.5), (-0.5, 0.5, -0.5)]),
        ((0, 1, 0), [(-0.5, 0.5, -0.5), (-0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5)]),
        ((0, -1, 0), [(-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (-0.5, -0.5, 0.5)]),
        ((0, 0, 1), [(-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5)]),
        ((0, 0, -1), [(-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5), (0.5, -0.5, -0.5)]),
    ]

    padded = np.pad(sub_mask, 1, mode="constant", constant_values=False)
    offset_zyx = np.array([z0, y0, x0], dtype=np.float32)
    tris_ijk = []
    for (dz, dy, dx), quad in dirs:
        shifted = padded[1 + dz:1 + dz + sZ, 1 + dy:1 + dy + sY, 1 + dx:1 + dx + sX]
        surf = sub_mask & (~shifted)
        pts = np.argwhere(surf)  # (N, 3) en [z, y, x] locaux
        if len(pts) == 0:
            continue
        pts_global = pts.astype(np.float32)
        if z_scale != 1.0:
            pts_global[:, 0] = pts_global[:, 0] / float(z_scale)
        pts_global = pts_global + offset_zyx
        q = np.asarray(quad, dtype=np.float32)  # (4, 3) en [dz, dy, dx]
        if z_scale != 1.0:
            q[:, 0] = q[:, 0] / float(z_scale)
        # 2 triangles par quad : (0, 1, 2) et (0, 2, 3)
        v0 = pts_global[:, None, :] + q[0][None, None, :]
        v1 = pts_global[:, None, :] + q[1][None, None, :]
        v2 = pts_global[:, None, :] + q[2][None, None, :]
        v3 = pts_global[:, None, :] + q[3][None, None, :]
        t1 = np.concatenate([v0, v1, v2], axis=1)  # (N, 3, 3)
        t2 = np.concatenate([v0, v2, v3], axis=1)
        tris_ijk.append(t1)
        tris_ijk.append(t2)

    if not tris_ijk:
        return 0

    tris = np.concatenate(tris_ijk, axis=0)  # (M, 3, 3) en [z, y, x]
    # Passage [z, y, x] -> [x, y, z, 1] pour multiplication par ijk_lps
    pts_flat = tris.reshape(-1, 3)
    ijk_hom = np.column_stack([pts_flat[:, 2], pts_flat[:, 1], pts_flat[:, 0], np.ones(len(pts_flat), dtype=np.float32)])
    lps_flat = (ijk_hom @ ijk_lps.T)[:, :3].astype(np.float32)

    # Lissage organique de Taubin sans retrait en pur NumPy (soudure 1D + bincount ultra-rapide)
    try:
        q = np.rint((lps_flat - lps_flat.min(axis=0)) * 20.0).astype(np.int64)
        keys = (q[:, 0] << 40) | (q[:, 1] << 20) | q[:, 2]
        _, idx_first, inv = np.unique(keys, return_index=True, return_inverse=True)
        V = lps_flat[idx_first].astype(np.float64)
        F = inv.reshape(-1, 3)
        u = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
        w = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
        nv = len(V)
        deg = np.maximum(np.bincount(u, minlength=nv).astype(np.float64), 1.0)
        for _ in range(int(taubin_iters)):
            for step_factor in (0.60, -0.62):
                Vw = V[w]
                ax = np.bincount(u, weights=Vw[:, 0], minlength=nv) / deg
                ay = np.bincount(u, weights=Vw[:, 1], minlength=nv) / deg
                az = np.bincount(u, weights=Vw[:, 2], minlength=nv) / deg
                V[:, 0] += step_factor * (ax - V[:, 0])
                V[:, 1] += step_factor * (ay - V[:, 1])
                V[:, 2] += step_factor * (az - V[:, 2])
        lps_tris = V.astype(np.float32)[F]
    except Exception:
        lps_tris = lps_flat.reshape(-1, 3, 3)

    # Calcul des normales
    e1 = lps_tris[:, 1] - lps_tris[:, 0]
    e2 = lps_tris[:, 2] - lps_tris[:, 0]
    norms = np.cross(e1, e2)
    n_len = np.linalg.norm(norms, axis=1, keepdims=True)
    norms = (norms / np.maximum(n_len, 1e-6)).astype(np.float32)

    dt = np.dtype([
        ("norm", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2")
    ])
    new_data = np.zeros(len(lps_tris), dtype=dt)
    new_data["norm"] = norms
    new_data["v1"] = lps_tris[:, 0]
    new_data["v2"] = lps_tris[:, 1]
    new_data["v3"] = lps_tris[:, 2]

    if append_existing and os.path.exists(out_path) and os.path.getsize(out_path) > 84:
        with open(out_path, "rb") as f:
            f.seek(80)
            old_n = struct.unpack("<I", f.read(4))[0]
            old_data = np.frombuffer(f.read(old_n * 50), dtype=dt).copy()
        if len(old_data) > 0:
            new_data = np.concatenate([old_data, new_data])

    with open(out_path, "wb") as f:
        f.write("MedSAM2 3D Tumor LPS".encode("ascii")[:80].ljust(80, b"\x00"))
        f.write(struct.pack("<I", len(new_data)))
        f.write(new_data.tobytes())

    return int(len(new_data))


def _estimate_ijk_lps_matrix(job_dir: str, vol_shape: Tuple[int, int, int], spacing: np.ndarray, npz_data: Any) -> np.ndarray:
    """
    Récupère la matrice affine IJK->LPS exacte depuis `portal_volume.npz` si présente,
    sinon la calibre automatiquement sur le bounding box de `liver.stl` (LPS).
    """
    if "ijk_lps" in npz_data:
        return np.asarray(npz_data["ijk_lps"], dtype=np.float64)

    sx, sy, sz = float(spacing[0]), float(spacing[1]), float(spacing[2])
    Z, Y, X = vol_shape
    # Fallback calibré sur le centre de liver.stl
    cx_lps, cy_lps, cz_lps = -40.0, -170.0, 1480.0
    liver_stl = os.path.join(job_dir, "liver.stl")
    if os.path.exists(liver_stl) and os.path.getsize(liver_stl) > 84:
        dt = np.dtype([("norm", "<f4", (3,)), ("v1", "<f4", (3,)), ("v2", "<f4", (3,)), ("v3", "<f4", (3,)), ("attr", "<u2")])
        with open(liver_stl, "rb") as f:
            f.seek(80)
            n = struct.unpack("<I", f.read(4))[0]
            m = np.frombuffer(f.read(n * 50), dtype=dt)
        pts = m["v1"][::max(1, len(m) // 3000)]
        cx_lps, cy_lps, cz_lps = [float(v) for v in np.mean(pts, axis=0)]

    ijk_lps = np.array([
        [sx, 0.0, 0.0, cx_lps - (X / 2.0) * sx],
        [0.0, sy, 0.0, cy_lps - (Y / 2.0) * sy],
        [0.0, 0.0, sz, cz_lps - (Z / 2.0) * sz],
        [0.0, 0.0, 0.0, 1.0]
    ], dtype=np.float64)
    return ijk_lps


def segment_tumor_3d_from_click(
    job_dir: str,
    z_idx: int,
    x_px: int,
    y_px: int,
    phase: str = "portal",
    box_px: Optional[List[int]] = None,
    append_existing: bool = True
) -> Dict[str, Any]:
    """
    Option 2 : Segmentation tumorale 3D en 1 clic depuis la coupe CT axiale (MedSAM2 / Streaming 3D).
    Exporte le maillage résultant dans `liver_tumour.stl` et met à jour les marges R0 (Onglet 5).
    """
    t0 = time.time()
    vol, spacing, has_ijk_lps, ijk_lps = _load_job_volume_cached(job_dir, phase)
    Z, Y, X = vol.shape

    z0 = int(np.clip(z_idx, 0, Z - 1))
    x0 = int(np.clip(x_px, 0, X - 1))
    y0 = int(np.clip(y_px, 0, Y - 1))

    # 1. Priorité 1 : Inférence GPU Metal Apple Silicon via MedMLX/medsam2-mlx (MedSAM2_CTLesion.safetensors)
    mask_3d = None
    engine_used = "MedSAM2-Streaming-3D"
    try:
        import mlx_engine
        sp_zyx = (float(spacing[2]), float(spacing[1]), float(spacing[0]))
        mlx_mask = mlx_engine.run_medsam2_mlx_3d(
            ct_zyx=vol,
            spacing_zyx=sp_zyx,
            z_idx=z0,
            x_px=x0,
            y_px=y0,
            box_px=box_px,
            hu_window=(-160.0, 240.0),
        )
        if mlx_mask is not None and np.any(mlx_mask):
            mask_3d = mlx_mask
            engine_used = "MedSAM2-MLX (Apple Silicon GPU Metal)"
    except Exception as _mlx_err:
        print(f"[MedSAM2-MLX] Repli sur tracker 3D local : {_mlx_err}")

    # 2. Repli : Segmentation 2D initiale + Propagation Streaming 3D HU
    if mask_3d is None:
        mask_3d = np.zeros((Z, Y, X), dtype=bool)
        m0, mu_core, mu_par = _segment_2d_lesion_slice(vol[z0], y0, x0, box_px=box_px)
        area0 = int(np.sum(m0))
        if area0 < 6:
            # Fallback petite sphère 6mm autour du clic si contraste très faible
            yy, xx = np.ogrid[:Y, :X]
            m0 = ((yy - y0) ** 2 + (xx - x0) ** 2) <= 36
            area0 = int(np.sum(m0))
        mask_3d[z0] = m0

        for direction in (1, -1):
            prev_mask = m0
            prev_area = area0
            z_cur = z0 + direction
            steps = 0
            while 0 <= z_cur < Z and steps < 45:
                steps += 1
                pts = np.argwhere(prev_mask)
                if len(pts) < 6:
                    break
                cy, cx = int(round(np.mean(pts[:, 0]))), int(round(np.mean(pts[:, 1])))
                m_next, _, _ = _segment_2d_lesion_slice(vol[z_cur], cy, cx, ref_mu=mu_core, ref_par=mu_par)
                area_next = int(np.sum(m_next))
                overlap = int(np.sum(m_next & prev_mask))
                if area_next < 8 or overlap < 4 or area_next > prev_area * 2.4 or area_next > area0 * 3.0:
                    break
                mask_3d[z_cur] = m_next
                prev_mask = m_next
                prev_area = area_next
                z_cur += direction

    # Lissage 3D morphologique limité à la boîte englobante 3D de la lésion
    bbox = _bbox_3d(mask_3d, margin=2)
    if bbox is not None:
        bz0, bz1, by0, by1, bx0, bx1 = bbox
        mask_3d[bz0:bz1, by0:by1, bx0:bx1] = ndimage.binary_closing(
            mask_3d[bz0:bz1, by0:by1, bx0:bx1], iterations=1
        )
    sx, sy, sz = float(spacing[0]), float(spacing[1]), float(spacing[2])

    # Note : `portal_volume.npz` a été flippé sur l'axe Z (np.flipud(portal_arr)) lors de l'export,
    # donc l'indice Z original Slicer est `(Z - 1 - z)`. On dé-flippe avant l'application de ijk_lps !
    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d

    # Sauvegarde du masque cumulé et soustraction des vaisseaux (évite que la tumeur soit prise pour un vaisseau)
    cum_mask = _save_and_accumulate_tumor_mask(job_dir, mask_orig_z, append_existing=append_existing)
    tumour_stl = os.path.join(job_dir, "liver_tumour.stl")
    n_tris = _mask_to_smoothed_stl_lps(cum_mask, ijk_lps, tumour_stl, append_existing=False, upsample_z=True, taubin_iters=32)
    removed_tris = _subtract_tumor_mask_from_vessel_stls(job_dir, cum_mask, ijk_lps, safety_iters=2)

    voxels_total = int(np.sum(cum_mask))
    return {
        "status": "success",
        "engine": engine_used,
        "voxels": voxels_total,
        "volume_ml": round((voxels_total * sx * sy * sz) / 1000.0, 2),
        "triangles": n_tris,
        "vessel_triangles_removed": removed_tris,
        "slices_spanned": int(np.sum(np.any(cum_mask, axis=(1, 2)))),
        "elapsed_sec": round(time.time() - t0, 2)
    }


def _rasterize_polygon_2d(H: int, W: int, polygon_px: List[List[float]]) -> np.ndarray:
    """
    Remplit un polygone 2D fermé `polygon_px = [[x0, y0], [x1, y1], ...]`
    dans une grille booléenne `(H, W)` via l'algorithme even-odd vectorisé NumPy.
    """
    pts = np.asarray(polygon_px, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[0] < 3:
        return np.zeros((H, W), dtype=bool)

    xs = np.clip(pts[:, 0], 0, W - 1)
    ys = np.clip(pts[:, 1], 0, H - 1)
    x0 = max(0, int(np.floor(xs.min())) - 1)
    x1 = min(W, int(np.ceil(xs.max())) + 2)
    y0 = max(0, int(np.floor(ys.min())) - 1)
    y1 = min(H, int(np.ceil(ys.max())) + 2)

    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W), dtype=bool)

    grid_y, grid_x = np.mgrid[y0:y1, x0:x1]
    px = grid_x.astype(np.float64) + 0.5
    py = grid_y.astype(np.float64) + 0.5

    inside = np.zeros(px.shape, dtype=bool)
    n_verts = len(xs)
    j = n_verts - 1
    for i in range(n_verts):
        xi, yi = xs[i], ys[i]
        xj, yj = xs[j], ys[j]
        cond = ((yi > py) != (yj > py)) & (
            px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-12) + xi
        )
        inside ^= cond
        j = i

    mask = np.zeros((H, W), dtype=bool)
    mask[y0:y1, x0:x1] = inside
    return mask


def _save_and_accumulate_tumor_mask(job_dir: str, new_mask_orig_z: np.ndarray, append_existing: bool = True) -> np.ndarray:
    """Sauvegarde et cumule le masque 3D des découpages tumoraux dans `user_tumor_cutout.npz`."""
    cutout_npz = os.path.join(job_dir, "user_tumor_cutout.npz")
    cum_mask = new_mask_orig_z.astype(bool)
    if append_existing and os.path.exists(cutout_npz):
        try:
            old = np.load(cutout_npz)["mask"].astype(bool)
            if old.shape == cum_mask.shape:
                cum_mask = old | cum_mask
        except Exception:
            pass
    try:
        np.savez_compressed(cutout_npz, mask=cum_mask.astype(np.uint8))
    except Exception:
        pass
    return cum_mask


def _subtract_tumor_mask_from_vessel_stls(
    job_dir: str,
    tumor_mask_orig_z: np.ndarray,
    ijk_lps: np.ndarray,
    safety_iters: int = 2
) -> int:
    """
    Soustrait (découpe) tous les triangles des maillages STL vasculaires qui tombent
    à l'intérieur du masque tumoral 3D dilaté (`tumor_mask_orig_z`), afin que la tumeur
    ne soit jamais représentée comme un vaisseau.
    Sauvegarde une copie `<vessel>.orig.stl` avant le premier découpage pour permettre la restauration.
    """
    import shutil

    if tumor_mask_orig_z is None:
        return 0
    bbox = _bbox_3d(tumor_mask_orig_z, margin=max(2, safety_iters + 2))
    if bbox is None:
        return 0
    bz0, bz1, by0, by1, bx0, bx1 = bbox

    try:
        lps_to_ijk = np.linalg.inv(ijk_lps)
    except Exception:
        return 0

    sub_mask = tumor_mask_orig_z[bz0:bz1, by0:by1, bx0:bx1]
    if safety_iters > 0:
        sub_mask = ndimage.binary_dilation(sub_mask, iterations=safety_iters)

    vessel_files = [
        "portal_vein.stl",
        "portal_vein_right.stl",
        "portal_vein_left.stl",
        "hepatic_vein.stl",
        "hepatic_vein_right.stl",
        "hepatic_vein_middle.stl",
        "hepatic_vein_left.stl",
        "hepatic_artery.stl",
        "liver_vessels.stl",
    ]

    dt = np.dtype([
        ("norm", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2")
    ])

    total_removed = 0
    for fname in vessel_files:
        stl_path = os.path.join(job_dir, fname)
        if not os.path.exists(stl_path) or os.path.getsize(stl_path) <= 84:
            continue

        orig_backup = stl_path + ".orig.stl"
        if not os.path.exists(orig_backup):
            try:
                shutil.copyfile(stl_path, orig_backup)
            except Exception:
                pass

        # Toujours lire le maillage actuel (`stl_path`) afin de ne jamais perdre
        # les renommages ou retouches au pinceau/ciseau effectués précédemment.
        src_read = stl_path
        try:
            with open(src_read, "rb") as f:
                header = f.read(80)
                n_tris = struct.unpack("<I", f.read(4))[0]
                tri_data = np.frombuffer(f.read(n_tris * 50), dtype=dt).copy()
        except Exception:
            continue

        if len(tri_data) == 0:
            continue

        # Vérifie le centroïde + les 3 sommets de chaque triangle en coordonnées voxel IJK (filtrés par la sous-boîte)
        c_lps = (tri_data["v1"] + tri_data["v2"] + tri_data["v3"]) / 3.0
        inside_any = np.zeros(len(tri_data), dtype=bool)
        for pts_lps in (c_lps, tri_data["v1"], tri_data["v2"], tri_data["v3"]):
            hom = np.column_stack([pts_lps, np.ones(len(pts_lps), dtype=np.float32)])
            ijk = hom @ lps_to_ijk.T
            ix = np.rint(ijk[:, 0]).astype(np.int32)
            iy = np.rint(ijk[:, 1]).astype(np.int32)
            iz = np.rint(ijk[:, 2]).astype(np.int32)
            in_box = (
                (ix >= bx0) & (ix < bx1) &
                (iy >= by0) & (iy < by1) &
                (iz >= bz0) & (iz < bz1)
            )
            if np.any(in_box):
                inside_any[in_box] |= sub_mask[
                    iz[in_box] - bz0,
                    iy[in_box] - by0,
                    ix[in_box] - bx0
                ]

        keep = ~inside_any
        removed = int(np.sum(inside_any))
        if removed > 0:
            kept_data = tri_data[keep]
            with open(stl_path, "wb") as f:
                f.write(header[:80].ljust(80, b"\x00"))
                f.write(struct.pack("<I", len(kept_data)))
                f.write(kept_data.tobytes())
            total_removed += removed

    return total_removed


def cutout_tumor_3d_from_polygon(
    job_dir: str,
    z_idx: int,
    polygon_px: List[List[float]],
    half_depth_slices: Optional[int] = None,
    cutout_mode: str = "ellipsoid",
    safety_margin_voxels: int = 2,
    phase: str = "portal",
    append_existing: bool = True
) -> Dict[str, Any]:
    """
    Découpe une tumeur en 3D à partir d'un contour polygonal/lasso dessiné par l'utilisateur
    sur la coupe axiale `z_idx`, génère `liver_tumour.stl` et soustrait immédiatement ce
    volume de tous les maillages vasculaires (`hepatic_vein.stl`, `portal_vein.stl`, etc.).
    """
    t0 = time.time()
    vol, spacing, has_ijk_lps, ijk_lps = _load_job_volume_cached(job_dir, phase)
    Z, Y, X = vol.shape
    sx, sy, sz = float(spacing[0]), float(spacing[1]), float(spacing[2])

    z0 = int(np.clip(z_idx, 0, Z - 1))
    poly_2d = _rasterize_polygon_2d(Y, X, polygon_px)
    area0 = int(np.sum(poly_2d))
    if area0 < 10:
        raise ValueError("Le contour dessiné est trop petit. Tracez une boucle autour de la tumeur.")

    # Boîte englobante 2D du polygone pour accélérer distance_transform_edt et binary_closing
    py_idx = np.flatnonzero(np.any(poly_2d, axis=1))
    px_idx = np.flatnonzero(np.any(poly_2d, axis=0))
    by0 = max(0, int(py_idx[0]) - 3)
    by1 = min(Y, int(py_idx[-1]) + 4)
    bx0 = max(0, int(px_idx[0]) - 3)
    bx1 = min(X, int(px_idx[-1]) + 4)

    poly_sub = poly_2d[by0:by1, bx0:bx1]
    edt_sub = ndimage.distance_transform_edt(poly_sub)
    r_max_px = float(np.max(edt_sub))

    # Demi-profondeur 3D en nombre de coupes (automatique selon le diamètre physique ou fixée par le slider)
    if half_depth_slices is not None and int(half_depth_slices) > 0:
        dz_max = int(half_depth_slices)
    else:
        r_phys_mm = r_max_px * ((sx + sy) * 0.5)
        dz_max = max(4, min(60, int(round(r_phys_mm / max(0.5, sz)))))

    # Densité médiane au cœur du contour et anneau parenchymateux pour suivi adaptatif 3D
    core_hu = vol[z0, by0:by1, bx0:bx1][poly_sub]
    mu_core = float(np.median(core_hu))
    q10, q90 = float(np.percentile(core_hu, 10)), float(np.percentile(core_hu, 90))
    iqr = max(18.0, q90 - q10)
    hu_low = min(mu_core - max(32.0, 0.75 * iqr), q10 - 14.0)
    hu_high = max(mu_core + max(36.0, 0.75 * iqr), q90 + 14.0)

    ring_mask = ndimage.binary_dilation(poly_sub, iterations=5) & ~ndimage.binary_dilation(poly_sub, iterations=1)
    has_contrast = False
    if np.any(ring_mask):
        mu_ring = float(np.median(vol[z0, by0:by1, bx0:bx1][ring_mask]))
        if abs(mu_core - mu_ring) >= 12.0:
            has_contrast = True

    bz0 = max(0, z0 - dz_max - 1)
    bz1 = min(Z, z0 + dz_max + 2)
    mask_3d = np.zeros((Z, Y, X), dtype=bool)
    mask_3d[z0, by0:by1, bx0:bx1] = poly_sub

    auto_depth = not (half_depth_slices is not None and int(half_depth_slices) > 0)
    for sign_dir in (-1, 1):
        prev_slice = poly_sub.copy()
        for step in range(1, dz_max + 1):
            zc = z0 + sign_dir * step
            if zc < 0 or zc >= Z:
                break
            frac = step / float(dz_max + 0.5)
            scale_r = np.sqrt(max(0.0, 1.0 - frac * frac))
            min_edt = r_max_px * (1.0 - scale_r) * 0.85
            slice_shell = edt_sub >= min_edt

            if cutout_mode == "strict_cylinder":
                mask_3d[zc, by0:by1, bx0:bx1] = poly_sub
            elif cutout_mode == "adaptive_hu" or (cutout_mode == "ellipsoid" and has_contrast):
                hu_slice = ndimage.gaussian_filter(vol[zc, by0:by1, bx0:bx1].astype(np.float32), sigma=0.75)
                envelope = ndimage.binary_dilation(prev_slice, iterations=2) & ndimage.binary_dilation(poly_sub, iterations=1)
                hu_match = (hu_slice >= hu_low) & (hu_slice <= hu_high) & envelope
                # Garder la composante connexe chevauchant le cœur de la coupe précédente
                labeled_c, n_c = ndimage.label(hu_match)
                if n_c > 0:
                    overlap_lbls = set(np.unique(labeled_c[prev_slice])) - {0}
                    if overlap_lbls:
                        hu_match = np.isin(labeled_c, list(overlap_lbls))
                    else:
                        hu_match = np.zeros_like(hu_match)
                core_guard = edt_sub >= max(1.0, r_max_px * (1.0 - scale_r * 0.55))
                combined = ndimage.binary_fill_holes(ndimage.binary_closing(hu_match | (slice_shell & core_guard), iterations=1))
                if auto_depth and np.sum(combined) < max(8, int(0.06 * area0)):
                    break
                mask_3d[zc, by0:by1, bx0:bx1] = combined
                prev_slice = combined
            else:
                mask_3d[zc, by0:by1, bx0:bx1] = slice_shell
                prev_slice = slice_shell

    mask_3d[bz0:bz1, by0:by1, bx0:bx1] = ndimage.binary_closing(
        mask_3d[bz0:bz1, by0:by1, bx0:bx1], iterations=1
    )
    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d

    cum_mask = _save_and_accumulate_tumor_mask(job_dir, mask_orig_z, append_existing=append_existing)

    tumour_stl = os.path.join(job_dir, "liver_tumour.stl")
    n_tris = _mask_to_smoothed_stl_lps(cum_mask, ijk_lps, tumour_stl, append_existing=False, upsample_z=True, taubin_iters=32)
    removed_tris = _subtract_tumor_mask_from_vessel_stls(
        job_dir,
        cum_mask,
        ijk_lps,
        safety_iters=max(1, int(safety_margin_voxels))
    )

    voxels_count = int(np.sum(cum_mask))
    volume_ml = round((voxels_count * sx * sy * sz) / 1000.0, 2)

    return {
        "status": "success",
        "voxels": voxels_count,
        "volume_ml": volume_ml,
        "triangles": n_tris,
        "vessel_triangles_removed": removed_tris,
        "slices_spanned": int(np.sum(np.any(cum_mask, axis=(1, 2)))),
        "half_depth_slices": dz_max,
        "elapsed_sec": round(time.time() - t0, 2)
    }


def cutout_tumor_3d_from_multi_polygons(
    job_dir: str,
    slices_polygons: List[Dict[str, Any]],
    safety_margin_voxels: int = 2,
    phase: str = "portal",
    append_existing: bool = True,
) -> Dict[str, Any]:
    """
    Reconstruit le volume tumoral 3D par interpolation morphologique (distance signée)
    entre plusieurs contours dessinés aux ciseaux sur différentes coupes (ex: 4 coupes),
    génère `liver_tumour.stl` lissé et soustrait la tumeur des vaisseaux.
    """
    valid_slices = [
        sl for sl in (slices_polygons or [])
        if len(sl.get("polygon") or []) >= 3
    ]
    if not valid_slices:
        raise ValueError("Aucun contour tumoral valide détecté.")

    if len(valid_slices) == 1:
        sl0 = valid_slices[0]
        return cutout_tumor_3d_from_polygon(
            job_dir=job_dir,
            z_idx=int(sl0.get("z", 0)),
            polygon_px=sl0["polygon"],
            half_depth_slices=None,
            cutout_mode="ellipsoid",
            safety_margin_voxels=safety_margin_voxels,
            phase=phase,
            append_existing=append_existing,
        )

    t0 = time.time()
    vol, spacing, has_ijk_lps, ijk_lps = _load_job_volume_cached(job_dir, phase)
    Z, Y, X = vol.shape
    sx, sy, sz = float(spacing[0]), float(spacing[1]), float(spacing[2])

    # Rastériser et fusionner par index Z croissant
    per_z: Dict[int, np.ndarray] = {}
    for sl in valid_slices:
        z_k = int(np.clip(int(sl.get("z", 0)), 0, Z - 1))
        m2d = _rasterize_polygon_2d(Y, X, sl["polygon"])
        if np.sum(m2d) >= 6:
            if z_k in per_z:
                per_z[z_k] |= m2d
            else:
                per_z[z_k] = m2d

    if len(per_z) == 0:
        raise ValueError("Les contours tracés sont trop petits.")
    if len(per_z) == 1:
        only_z = next(iter(per_z.keys()))
        sl0 = [s for s in valid_slices if int(np.clip(int(s.get("z", 0)), 0, Z - 1)) == only_z][0]
        return cutout_tumor_3d_from_polygon(
            job_dir=job_dir,
            z_idx=only_z,
            polygon_px=sl0["polygon"],
            half_depth_slices=None,
            cutout_mode="ellipsoid",
            safety_margin_voxels=safety_margin_voxels,
            phase=phase,
            append_existing=append_existing,
        )

    z_sorted = sorted(per_z.keys())
    union_2d = np.zeros((Y, X), dtype=bool)
    for z_k in z_sorted:
        union_2d |= per_z[z_k]

    py_idx = np.flatnonzero(np.any(union_2d, axis=1))
    px_idx = np.flatnonzero(np.any(union_2d, axis=0))
    by0 = max(0, int(py_idx[0]) - 4)
    by1 = min(Y, int(py_idx[-1]) + 5)
    bx0 = max(0, int(px_idx[0]) - 4)
    bx1 = min(X, int(px_idx[-1]) + 5)

    mask_3d = np.zeros((Z, Y, X), dtype=bool)
    sdt_cache: Dict[int, np.ndarray] = {}
    for z_k in z_sorted:
        sub = per_z[z_k][by0:by1, bx0:bx1]
        mask_3d[z_k, by0:by1, bx0:bx1] = sub
        sdt_cache[z_k] = ndimage.distance_transform_edt(sub) - ndimage.distance_transform_edt(~sub)

    # Interpolation morphologique entre chaque paire de coupes entourées
    for idx in range(len(z_sorted) - 1):
        za = z_sorted[idx]
        zb = z_sorted[idx + 1]
        gap = zb - za
        if gap <= 1:
            continue
        sa = sdt_cache[za]
        sb = sdt_cache[zb]
        for zm in range(za + 1, zb):
            alpha = float(zm - za) / float(gap)
            interp = ((1.0 - alpha) * sa + alpha * sb) >= 0.0
            mask_3d[zm, by0:by1, bx0:bx1] = interp

    # Fermeture organique des deux pôles (±1 coupe érodée)
    z_min, z_max = z_sorted[0], z_sorted[-1]
    if z_min - 1 >= 0:
        cap_bot = ndimage.binary_erosion(per_z[z_min][by0:by1, bx0:bx1], iterations=2)
        if np.any(cap_bot):
            mask_3d[z_min - 1, by0:by1, bx0:bx1] = cap_bot
    if z_max + 1 < Z:
        cap_top = ndimage.binary_erosion(per_z[z_max][by0:by1, bx0:bx1], iterations=2)
        if np.any(cap_top):
            mask_3d[z_max + 1, by0:by1, bx0:bx1] = cap_top

    bz0 = max(0, z_min - 2)
    bz1 = min(Z, z_max + 3)
    mask_3d[bz0:bz1, by0:by1, bx0:bx1] = ndimage.binary_closing(
        mask_3d[bz0:bz1, by0:by1, bx0:bx1], iterations=1
    )

    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d
    cum_mask = _save_and_accumulate_tumor_mask(job_dir, mask_orig_z, append_existing=append_existing)

    tumour_stl = os.path.join(job_dir, "liver_tumour.stl")
    n_tris = _mask_to_smoothed_stl_lps(cum_mask, ijk_lps, tumour_stl, append_existing=False, upsample_z=True, taubin_iters=32)
    removed_tris = _subtract_tumor_mask_from_vessel_stls(
        job_dir,
        cum_mask,
        ijk_lps,
        safety_iters=max(1, int(safety_margin_voxels))
    )

    voxels_count = int(np.sum(cum_mask))
    volume_ml = round((voxels_count * sx * sy * sz) / 1000.0, 2)

    return {
        "status": "success",
        "voxels": voxels_count,
        "volume_ml": volume_ml,
        "triangles": n_tris,
        "vessel_triangles_removed": removed_tris,
        "slices_spanned": int(np.sum(np.any(cum_mask, axis=(1, 2)))),
        "input_contours": len(z_sorted),
        "elapsed_sec": round(time.time() - t0, 2)
    }


def reset_tumor_cutouts(job_dir: str) -> Dict[str, Any]:
    """
    Supprime les découpages tumoraux manuels (`user_tumor_cutout.npz`) et restaure
    les maillages vasculaires originaux (`*.orig.stl`).
    """
    import shutil

    cutout_npz = os.path.join(job_dir, "user_tumor_cutout.npz")
    if os.path.exists(cutout_npz):
        try:
            os.remove(cutout_npz)
        except Exception:
            pass

    restored = []
    for fname in os.listdir(job_dir):
        if fname.endswith(".orig.stl"):
            orig_p = os.path.join(job_dir, fname)
            dst_p = os.path.join(job_dir, fname[:-len(".orig.stl")])
            try:
                shutil.copyfile(orig_p, dst_p)
                restored.append(os.path.basename(dst_p))
            except Exception:
                pass

    tumour_stl = os.path.join(job_dir, "liver_tumour.stl")
    if os.path.exists(tumour_stl):
        try:
            os.remove(tumour_stl)
        except Exception:
            pass

    return {
        "status": "success",
        "restored_vessels": restored
    }


def reconstruct_vessels_from_seeds(
    job_dir: str,
    seeds: Dict[str, List[Dict[str, Any]]],
    vessel_min_hu: Optional[float] = None,
    vessel_max_hu: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Reconstruit en 3D les axes vasculaires (Artère Hépatique, Veine Porte, Veines Sus-Hépatiques)
    à partir des graines placées sur la coupe CT, en utilisant la phase dédiée à chaque axe :
    - `hepatic_artery` -> Phase Artérielle (`arterial_volume.npz` si disponible, sinon portale)
    - `portal_vein`    -> Phase Portale (`portal_volume.npz`)
    - `hepatic_vein`   -> Phase Tardive (`venous_volume.npz` si disponible, sinon portale)
    """
    t0 = time.time()
    portal_vol, portal_spacing, has_ijk_lps, portal_ijk_lps = _load_job_volume_cached(job_dir, "portal")
    Z, Y, X = portal_vol.shape

    phase_specs = [
        ("hepatic_artery", "arterial", "hepatic_artery.stl", "Artère Hépatique"),
        ("portal_vein", "portal", "portal_vein.stl", "Veine Porte"),
        ("hepatic_vein", "venous", "hepatic_vein.stl", "Veines Sus-Hépatiques"),
    ]

    def _stl_to_voxel_mask(stl_fname: str, dilate_iters: int = 1) -> Optional[np.ndarray]:
        stl_p = os.path.join(job_dir, stl_fname)
        if not os.path.exists(stl_p) or os.path.getsize(stl_p) <= 84:
            return None
        try:
            pts = _stl_sample_points(stl_p, max_points=8000)
            if pts is None or len(pts) == 0:
                return None
            lps_to_ijk = np.linalg.inv(portal_ijk_lps)
            hom = np.hstack([pts, np.ones((len(pts), 1), dtype=np.float32)])
            ijk_pts = np.round((hom @ lps_to_ijk.T)[:, :3]).astype(int)
            m = np.zeros((Z, Y, X), dtype=bool)
            valid = (
                (ijk_pts[:, 0] >= 0) & (ijk_pts[:, 0] < X) &
                (ijk_pts[:, 1] >= 0) & (ijk_pts[:, 1] < Y) &
                (ijk_pts[:, 2] >= 0) & (ijk_pts[:, 2] < Z)
            )
            ijk_v = ijk_pts[valid]
            m[ijk_v[:, 2], ijk_v[:, 1], ijk_v[:, 0]] = True
            if has_ijk_lps:
                m = np.flipud(m)
            if dilate_iters > 0:
                m = ndimage.binary_dilation(m, iterations=dilate_iters)
            return m
        except Exception:
            return None

    # Masque tumoral, VCI et parenchyme hépatique pour exclusion & mesure de densité de fond
    tumor_mask_3d = _stl_to_voxel_mask("liver_tumour.stl", dilate_iters=2)
    ivc_mask_3d = _stl_to_voxel_mask("inferior_vena_cava.stl", dilate_iters=1)
    liver_sample_pts_mask = _stl_to_voxel_mask("liver.stl", dilate_iters=0)

    updated = []
    for cat_key, pref_phase, stl_name, label_fr in phase_specs:
        cat_seeds = (seeds or {}).get(cat_key) or []
        if not cat_seeds:
            continue

        # Charger la phase correspondante (artérielle pour artère, tardive pour VSH, portale pour VP)
        vol = portal_vol
        used_phase = "portal"
        if pref_phase != "portal" and os.path.exists(os.path.join(job_dir, f"{pref_phase}_volume.npz")):
            try:
                p_vol, _, _, _ = _load_job_volume_cached(job_dir, pref_phase)
                if p_vol.shape == portal_vol.shape:
                    vol = p_vol
                    used_phase = pref_phase
            except Exception:
                pass

        seed_coords = []
        seed_hus = []
        for s in cat_seeds:
            sz = int(max(0, min(Z - 1, round(float(s.get("z", 0))))))
            sy = int(max(0, min(Y - 1, round(float(s.get("y", 0))))))
            sx = int(max(0, min(X - 1, round(float(s.get("x", 0))))))
            seed_coords.append((sz, sy, sx))
            patch = vol[max(0, sz - 1):min(Z, sz + 2), max(0, sy - 1):min(Y, sy + 2), max(0, sx - 1):min(X, sx + 2)]
            if patch.size > 0:
                seed_hus.append(float(np.max(patch)))

        if not seed_coords:
            continue

        med_seed_hu = float(np.median(seed_hus)) if seed_hus else 160.0

        # Mesurer la densité réelle du parenchyme hépatique (intérieur du foie, pas seulement la capsule)
        par_hu = 105.0 if cat_key == "portal_vein" else (85.0 if cat_key == "hepatic_vein" else 55.0)
        liver_interior_mask = None
        if liver_sample_pts_mask is not None and np.any(liver_sample_pts_mask):
            # Remplir approximativement l'intérieur du foie à partir des points de surface
            lz, ly, lx = np.where(liver_sample_pts_mask)
            cz, cy, cx = int(np.median(lz)), int(np.median(ly)), int(np.median(lx))
            core_patch = vol[max(0, cz - 18):min(Z, cz + 18), max(0, cy - 28):min(Y, cy + 28), max(0, cx - 28):min(X, cx + 28)]
            core_vals = core_patch[(core_patch >= 35) & (core_patch <= 145)]
            if len(core_vals) > 100:
                par_hu = float(np.percentile(core_vals, 60))

        if cat_key == "hepatic_artery":
            default_low = max(125.0, par_hu + 45.0, min(med_seed_hu * 0.58, med_seed_hu - 45.0))
            default_high = max(650.0, med_seed_hu + 300.0)
        elif cat_key == "hepatic_vein":
            default_low = max(112.0, par_hu + 28.0, min(med_seed_hu * 0.72, med_seed_hu - 30.0))
            default_high = max(420.0, med_seed_hu + 200.0)
        else:
            # Veine Porte (phase portale) : seuil strictement supérieur au parenchyme rehaussé (~105-120 HU)
            default_low = max(135.0, par_hu + 30.0, min(med_seed_hu * 0.74, med_seed_hu - 28.0))
            default_high = max(460.0, med_seed_hu + 220.0)

        default_low = min(default_low, med_seed_hu - 8.0) if med_seed_hu > 95.0 else default_low
        hu_low = float(vessel_min_hu) if (vessel_min_hu is not None and vessel_min_hu < med_seed_hu - 15.0) else default_low
        hu_high = float(vessel_max_hu) if (vessel_max_hu is not None and vessel_max_hu > med_seed_hu + 40.0) else default_high

        # Boîte englobante autour des graines (bornée au foie + hile pour VP et VSH)
        zs = [c[0] for c in seed_coords]
        ys = [c[1] for c in seed_coords]
        xs = [c[2] for c in seed_coords]
        if cat_key in ("portal_vein", "hepatic_vein") and liver_sample_pts_mask is not None and np.any(liver_sample_pts_mask):
            lz, ly, lx = np.where(liver_sample_pts_mask)
            z0 = max(0, min(int(lz.min()), min(zs)) - 12)
            z1 = min(Z, max(int(lz.max()), max(zs)) + 12)
            y0 = max(0, min(int(ly.min()), min(ys)) - 16)
            y1 = min(Y, max(int(ly.max()), max(ys)) + 16)
            x0 = max(0, min(int(lx.min()), min(xs)) - 16)
            x1 = min(X, max(int(lx.max()), max(xs)) + 16)
        else:
            z0, z1 = max(0, min(zs) - 55), min(Z, max(zs) + 56)
            y0, y1 = max(0, min(ys) - 105), min(Y, max(ys) + 106)
            x0, x1 = max(0, min(xs) - 105), min(X, max(xs) + 106)

        sub_vol = vol[z0:z1, y0:y1, x0:x1]
        excl_sub = np.zeros(sub_vol.shape, dtype=bool)
        if tumor_mask_3d is not None:
            excl_sub |= tumor_mask_3d[z0:z1, y0:y1, x0:x1]
        if cat_key in ("portal_vein", "hepatic_vein") and ivc_mask_3d is not None:
            excl_sub |= ivc_mask_3d[z0:z1, y0:y1, x0:x1]

        # Exclusion osseuse automatique (Rachis / Vertèbres / Côtes) :
        # Détecte les structures corticales >= 520 HU (>= 150 voxels), bouche l'os spongieux interne
        # et dilate de 5 voxels pour éliminer tout le rachis sans toucher les vaisseaux hépatiques.
        try:
            bone_thresh = 540.0 if cat_key == "hepatic_artery" else 460.0
            bone_raw = (sub_vol >= bone_thresh)
            if np.any(bone_raw):
                b_lbl, b_n = ndimage.label(bone_raw)
                if b_n > 0:
                    b_counts = np.bincount(b_lbl.ravel())
                    large_bones = np.isin(b_lbl, np.where(b_counts[1:] >= 150)[0] + 1)
                    if np.any(large_bones):
                        # Remplir l'os trabéculaire interne coupe par coupe puis dilater la corticale
                        for zi in range(large_bones.shape[0]):
                            if np.any(large_bones[zi]):
                                large_bones[zi] = ndimage.binary_fill_holes(large_bones[zi])
                        bone_excl = ndimage.binary_dilation(large_bones, iterations=5)
                        # Ne jamais masquer le point exact de la graine cliquée par l'utilisateur
                        for sz, sy, sx in seed_coords:
                            bone_excl[max(0, sz - z0 - 1):min(z1 - z0, sz - z0 + 2),
                                      max(0, sy - y0 - 1):min(y1 - y0, sy - y0 + 2),
                                      max(0, sx - x0 - 1):min(x1 - x0, sx - x0 + 2)] = False
                        excl_sub |= bone_excl
        except Exception:
            pass

        # Connectivité 6-voisine stricte (évite les ponts diagonaux dans le parenchyme)
        struct6 = ndimage.generate_binary_structure(3, 1)
        voxel_vol_ml = float(portal_spacing[0] * portal_spacing[1] * portal_spacing[2]) / 1000.0
        max_ml = 55.0 if cat_key == "hepatic_artery" else 75.0
        max_allowed_voxels = int(round(max_ml / max(1e-5, voxel_vol_ml)))

        # Boucle anti-fuite : si la composante déborde dans le parenchyme, on resserre hu_low automatiquement
        sub_mask = None
        for _attempt in range(16):
            cand = (sub_vol >= hu_low) & (sub_vol <= hu_high) & (~excl_sub)
            # Ouverture morphologique 6-voisine pour casser les micro-ponts de bruit vers le parenchyme
            if cat_key in ("portal_vein", "hepatic_vein"):
                cand = ndimage.binary_opening(cand, structure=struct6, iterations=1)
            for sz, sy, sx in seed_coords:
                cand[max(0, sz - z0 - 1):min(z1 - z0, sz - z0 + 2),
                     max(0, sy - y0 - 1):min(y1 - y0, sy - y0 + 2),
                     max(0, sx - x0 - 1):min(x1 - x0, sx - x0 + 2)] = True

            labeled, n_comp = ndimage.label(cand, structure=struct6)
            if n_comp == 0:
                break

            keep_labels = set()
            for sz, sy, sx in seed_coords:
                lbl = int(labeled[sz - z0, sy - y0, sx - x0])
                if lbl > 0:
                    keep_labels.add(lbl)
            if not keep_labels:
                break

            cur_mask = np.isin(labeled, list(keep_labels))
            vox_cnt = int(np.sum(cur_mask))
            sub_mask = cur_mask
            if vox_cnt <= max_allowed_voxels or hu_low >= (med_seed_hu - 6.0):
                break
            hu_low += 6.0

        if sub_mask is None or not np.any(sub_mask):
            continue

        sub_mask = ndimage.binary_closing(sub_mask, structure=struct6, iterations=1)

        full_mask = np.zeros((Z, Y, X), dtype=bool)
        full_mask[z0:z1, y0:y1, x0:x1] = sub_mask

        mask_orig_z = np.flipud(full_mask) if has_ijk_lps else full_mask
        out_stl = os.path.join(job_dir, stl_name)
        n_tris = _mask_to_smoothed_stl_lps(mask_orig_z, portal_ijk_lps, out_stl, append_existing=False)

        voxel_vol_ml = float(portal_spacing[0] * portal_spacing[1] * portal_spacing[2]) / 1000.0
        vol_ml = round(float(np.sum(full_mask)) * voxel_vol_ml, 2)
        updated.append({
            "id": cat_key,
            "label": label_fr,
            "filename": stl_name,
            "phase_used": used_phase,
            "seeds_count": len(seed_coords),
            "hu_range": [round(hu_low, 1), round(hu_high, 1)],
            "triangles": n_tris,
            "volume_ml": vol_ml,
        })

    # Re-subdiviser les branches D/G si Veine Porte ou Veines Sus-Hépatiques ont été reconstruites
    updated_ids = {u["id"] for u in updated}
    if "portal_vein" in updated_ids or "hepatic_vein" in updated_ids:
        try:
            import subdivide_hepatic_trees
            subdivide_hepatic_trees.subdivide_job_vessels(job_dir)
        except Exception:
            pass

    return {
        "status": "success",
        "updated": updated,
        "elapsed_sec": round(time.time() - t0, 2),
    }


def _remove_overlapping_from_other_vessels(
    job_dir: str,
    target_stl_name: str,
    new_mask_orig_z: Optional[np.ndarray] = None,
    ijk_lps: Optional[np.ndarray] = None,
    tol_mm: float = 2.0,
    new_points_lps: Optional[np.ndarray] = None,
) -> None:
    """
    Lorsqu'on repeint une zone au pinceau pour changer sa couleur/catégorie,
    retire uniquement les facettes situées sous la zone peinte des autres vaisseaux
    (sans propager aux autres zones de mêmes UH).
    """
    try:
        from scipy.spatial import cKDTree
    except Exception:
        return

    pts_lps = None
    if new_points_lps is not None and len(new_points_lps) > 0:
        pts_lps = np.asarray(new_points_lps, dtype=np.float32)
    elif new_mask_orig_z is not None and ijk_lps is not None:
        iz, iy, ix = np.where(new_mask_orig_z)
        if len(iz) == 0:
            return
        if len(iz) > 12000:
            step = max(1, len(iz) // 12000)
            iz, iy, ix = iz[::step], iy[::step], ix[::step]
        hom = np.column_stack([ix, iy, iz, np.ones(len(iz), dtype=np.float64)])
        pts_lps = (hom @ np.asarray(ijk_lps, dtype=np.float64).T)[:, :3].astype(np.float32)

    if pts_lps is None or len(pts_lps) == 0:
        return

    tree = cKDTree(pts_lps)
    dt = np.dtype([
        ("norm", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2"),
    ])

    managed_stls = [
        "portal_vein.stl",
        "hepatic_vein.stl",
        "hepatic_vein_right.stl",
        "hepatic_vein_middle.stl",
        "hepatic_vein_left.stl",
        "hepatic_artery.stl",
    ]
    for other_stl in managed_stls:
        if other_stl == target_stl_name:
            continue
        if target_stl_name == "hepatic_vein.stl" and other_stl.startswith("hepatic_vein_"):
            continue
        opath = os.path.join(job_dir, other_stl)
        if not os.path.exists(opath) or os.path.getsize(opath) <= 84:
            continue
        try:
            with open(opath, "rb") as f:
                f.seek(80)
                n = struct.unpack("<I", f.read(4))[0]
                data = np.frombuffer(f.read(n * 50), dtype=dt).copy()
            if len(data) == 0:
                continue
            centers = (data["v1"] + data["v2"] + data["v3"]) / 3.0
            dists, _ = tree.query(centers, k=1)
            keep = dists > float(tol_mm)
            if not np.all(keep):
                rem = data[keep]
                with open(opath, "wb") as wf:
                    wf.write(b"Brush Recolor Cut LPS".ljust(80, b"\x00"))
                    wf.write(struct.pack("<I", len(rem)))
                    wf.write(rem.tobytes())
        except Exception:
            pass


def paint_vessel_slices_to_3d(
    job_dir: str,
    category: str,
    slices_data: List[Dict[str, Any]],
    append_existing: bool = True,
    interpolate_between_slices: bool = True,
) -> Dict[str, Any]:
    """
    Reconstruit ou complète en 3D un axe vasculaire (`hepatic_artery`, `portal_vein`, `hepatic_vein`)
    à partir de coups de pinceau ou contours dessinés à la main sur une ou plusieurs coupes CT
    (comme Paint / Draw / Fill-between-slices dans 3D Slicer Segment Editor).
    """
    from PIL import Image, ImageDraw

    t0 = time.time()
    cat_map = {
        "hepatic_artery": ("hepatic_artery.stl", "Artère Hépatique"),
        "portal_vein": ("portal_vein.stl", "Veine Porte"),
        "hepatic_vein": ("hepatic_vein.stl", "Veines Sus-Hépatiques"),
        "liver_tumour": ("liver_tumour.stl", "Tumeur / Lésion"),
    }
    if category not in cat_map:
        raise ValueError(f"Catégorie vasculaire inconnue : {category}")

    stl_name, label_fr = cat_map[category]
    portal_vol, portal_spacing, has_ijk_lps, portal_ijk_lps = _load_job_volume_cached(job_dir, "portal")
    Z, Y, X = portal_vol.shape

    mask_3d = np.zeros((Z, Y, X), dtype=bool)
    painted_z_indices = []

    for sl in (slices_data or []):
        z = int(sl.get("z", -1))
        if not (0 <= z < Z):
            continue

        img = Image.new("L", (X, Y), 0)
        draw = ImageDraw.Draw(img)
        has_ink = False

        # 1. Polygones / contours manuels fermés
        for poly in (sl.get("polygons") or []):
            pts = [(float(p[0]), float(p[1])) for p in poly if len(p) >= 2]
            if len(pts) >= 3:
                draw.polygon(pts, fill=1)
                has_ink = True

        # 2. Coups de pinceau manuels (liste de { points: [[x,y],...], radius: r })
        for stroke in (sl.get("strokes") or []):
            pts = stroke.get("points") or []
            r = max(1, int(round(float(stroke.get("radius", 5)))))
            if len(pts) == 1:
                cx, cy = float(pts[0][0]), float(pts[0][1])
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True
            elif len(pts) >= 2:
                flat = [(float(p[0]), float(p[1])) for p in pts]
                draw.line(flat, fill=1, width=2 * r)
                for cx, cy in flat:
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True

        if has_ink:
            arr_2d = np.asarray(img, dtype=bool)
            if np.any(arr_2d):
                mask_3d[z] |= arr_2d
                painted_z_indices.append(z)

    if not painted_z_indices:
        raise ValueError("Aucun coup de pinceau ou contour manuel détecté.")

    painted_z_indices = sorted(set(painted_z_indices))

    # Interpolation douce entre coupes peintes (style "Fill between slices" de 3D Slicer)
    if interpolate_between_slices and len(painted_z_indices) >= 2:
        for idx in range(len(painted_z_indices) - 1):
            z_a = painted_z_indices[idx]
            z_b = painted_z_indices[idx + 1]
            gap = z_b - z_a
            if 1 < gap <= 18:
                dist_a = ndimage.distance_transform_edt(mask_3d[z_a]) - ndimage.distance_transform_edt(~mask_3d[z_a])
                dist_b = ndimage.distance_transform_edt(mask_3d[z_b]) - ndimage.distance_transform_edt(~mask_3d[z_b])
                for z_m in range(z_a + 1, z_b):
                    alpha = float(z_m - z_a) / float(gap)
                    interp = ((1.0 - alpha) * dist_a + alpha * dist_b) >= 0.0
                    mask_3d[z_m] |= interp
    elif len(painted_z_indices) == 1:
        # Si une seule coupe a été peinte, donner une épaisseur 3D minimale (±1 coupe) pour un maillage fermé
        z0 = painted_z_indices[0]
        if z0 - 1 >= 0:
            mask_3d[z0 - 1] |= mask_3d[z0]
        if z0 + 1 < Z:
            mask_3d[z0 + 1] |= mask_3d[z0]

    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d
    out_stl = os.path.join(job_dir, stl_name)
    n_tris = _mask_to_smoothed_stl_lps(mask_orig_z, portal_ijk_lps, out_stl, append_existing=bool(append_existing))

    # Ne retirer que les facettes situées exactement sous la zone peinte des autres vaisseaux
    _remove_overlapping_from_other_vessels(job_dir, stl_name, new_mask_orig_z=mask_orig_z, ijk_lps=portal_ijk_lps, tol_mm=1.8)

    voxel_vol_ml = float(portal_spacing[0] * portal_spacing[1] * portal_spacing[2]) / 1000.0
    vol_ml = round(float(np.sum(mask_3d)) * voxel_vol_ml, 2)

    return {
        "status": "success",
        "category": category,
        "label": label_fr,
        "filename": stl_name,
        "slices_painted": len(painted_z_indices),
        "append_existing": bool(append_existing),
        "triangles": n_tris,
        "volume_ml": vol_ml,
        "elapsed_sec": round(time.time() - t0, 2),
    }


def paint_3d_stroke_to_vessel(
    job_dir: str,
    target_id: str,
    strokes_lps: List[List[List[float]]],
    radius_mm: float = 2.5,
    append_existing: bool = True,
) -> Dict[str, Any]:
    """
    Génère un maillage tubulaire 3D lisse (sans pixels cubiques) directement à partir
    de tracés au pinceau dessinés dans la vue 3D en coordonnées LPS.
    """
    t0 = time.time()
    target_map = {
        "portal_vein": ("portal_vein.stl", "Veine Porte"),
        "hepatic_vein": ("hepatic_vein.stl", "Veines Sus-Hépatiques"),
        "hepatic_artery": ("hepatic_artery.stl", "Artère Hépatique"),
        "liver_tumour": ("liver_tumour.stl", "Lésions / Tumeurs"),
    }
    if target_id not in target_map:
        raise ValueError(f"Cible 3D non supportée : {target_id}")

    stl_name, label_fr = target_map[target_id]
    r = max(0.8, min(18.0, float(radius_mm)))
    n_seg = 16
    angles = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    all_tris = []

    def _add_tri(p0, p1, p2):
        e1 = p1 - p0
        e2 = p2 - p0
        n = np.cross(e1, e2)
        ln = np.linalg.norm(n)
        if ln > 1e-7:
            n = n / ln
        all_tris.append((n, p0, p1, p2))

    for raw_stroke in (strokes_lps or []):
        if not raw_stroke or len(raw_stroke) == 0:
            continue
        pts = np.asarray(raw_stroke, dtype=np.float64)
        # Sous-échantillonner les points trop proches (< 1.2 mm)
        filtered = [pts[0]]
        for i in range(1, len(pts)):
            if np.linalg.norm(pts[i] - filtered[-1]) >= 1.2:
                filtered.append(pts[i])
        if len(filtered) == 1 and len(pts) >= 2:
            filtered.append(pts[-1])
        pts = np.asarray(filtered, dtype=np.float64)

        if len(pts) == 1:
            # Sphère lisse (icosphère / UV) pour un point unique
            c = pts[0]
            rings = 8
            lats = np.linspace(-0.5 * np.pi, 0.5 * np.pi, rings + 1)
            grid = []
            for phi in lats:
                row = []
                for th in angles:
                    row.append(c + r * np.array([np.cos(phi) * np.cos(th), np.cos(phi) * np.sin(th), np.sin(phi)]))
                grid.append(row)
            for ri in range(rings):
                for j in range(n_seg):
                    jn = (j + 1) % n_seg
                    _add_tri(grid[ri][j], grid[ri + 1][j], grid[ri + 1][jn])
                    _add_tri(grid[ri][j], grid[ri + 1][jn], grid[ri][jn])
            continue

        # Lissage léger de la polyligne 3D
        if len(pts) >= 3:
            sm = pts.copy()
            for _ in range(2):
                sm[1:-1] = 0.25 * sm[:-2] + 0.5 * sm[1:-1] + 0.25 * sm[2:]
            pts = sm

        # Construction du tube 3D par transport parallèle (Bishop frame)
        rings_verts = []
        tangents = []
        for i in range(len(pts)):
            if i == 0:
                t = pts[1] - pts[0]
            elif i == len(pts) - 1:
                t = pts[-1] - pts[-2]
            else:
                t = pts[i + 1] - pts[i - 1]
            tn = np.linalg.norm(t)
            t = t / tn if tn > 1e-7 else np.array([0.0, 0.0, 1.0])
            tangents.append(t)

        t0_vec = tangents[0]
        ref = np.array([1.0, 0.0, 0.0]) if abs(t0_vec[0]) < 0.8 else np.array([0.0, 1.0, 0.0])
        u = np.cross(t0_vec, ref)
        u /= max(1e-7, np.linalg.norm(u))
        v = np.cross(t0_vec, u)

        for i, p in enumerate(pts):
            t = tangents[i]
            if i > 0:
                # Transport parallèle pour éviter toute torsion
                u = u - np.dot(u, t) * t
                un = np.linalg.norm(u)
                if un > 1e-7:
                    u /= un
                v = np.cross(t, u)
            ring = [p + r * (cos_a[j] * u + sin_a[j] * v) for j in range(n_seg)]
            rings_verts.append(ring)

        for i in range(len(rings_verts) - 1):
            r0 = rings_verts[i]
            r1 = rings_verts[i + 1]
            for j in range(n_seg):
                jn = (j + 1) % n_seg
                _add_tri(r0[j], r1[j], r1[jn])
                _add_tri(r0[j], r1[jn], r0[jn])

        # Calottes hémisphériques aux deux extrémités
        cap_start = pts[0] - tangents[0] * (r * 0.65)
        cap_end = pts[-1] + tangents[-1] * (r * 0.65)
        for j in range(n_seg):
            jn = (j + 1) % n_seg
            _add_tri(cap_start, rings_verts[0][jn], rings_verts[0][j])
            _add_tri(cap_end, rings_verts[-1][j], rings_verts[-1][jn])

    if not all_tris:
        raise ValueError("Tracé 3D vide.")

    dt = np.dtype([
        ("norm", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2")
    ])
    new_data = np.zeros(len(all_tris), dtype=dt)
    for idx, (n, p0, p1, p2) in enumerate(all_tris):
        new_data["norm"][idx] = n
        new_data["v1"][idx] = p0
        new_data["v2"][idx] = p1
        new_data["v3"][idx] = p2

    added_centers = (new_data["v1"] + new_data["v2"] + new_data["v3"]) / 3.0

    out_path = os.path.join(job_dir, stl_name)
    if append_existing and os.path.exists(out_path) and os.path.getsize(out_path) > 84:
        with open(out_path, "rb") as f:
            f.seek(80)
            old_n = struct.unpack("<I", f.read(4))[0]
            old_data = np.frombuffer(f.read(old_n * 50), dtype=dt).copy()
        if len(old_data) > 0:
            new_data = np.concatenate([old_data, new_data])

    with open(out_path, "wb") as f:
        f.write(b"HepaVol 3D Brush Tube".ljust(80, b"\x00"))
        f.write(struct.pack("<I", len(new_data)))
        f.write(new_data.tobytes())

    # Ne retirer que les facettes situées sous la zone peinte en 3D des autres vaisseaux
    if target_id != "liver_tumour":
        _remove_overlapping_from_other_vessels(job_dir, stl_name, tol_mm=max(1.5, r), new_points_lps=added_centers)

    return {
        "status": "success",
        "target_id": target_id,
        "label": label_fr,
        "filename": stl_name,
        "added_triangles": len(all_tris),
        "total_triangles": len(new_data),
        "elapsed_sec": round(time.time() - t0, 2),
    }


def paint_mpr_mip_to_3d(
    job_dir: str,
    category: str,
    slabs_data: List[Dict[str, Any]],
    append_existing: bool = True,
) -> Dict[str, Any]:
    """
    Reconstruit en 3D un axe vasculaire (`hepatic_artery`, `portal_vein`, `hepatic_vein`)
    à partir de coups de pinceau ou contours dessinés sur les images MPR / MIP
    (Axial, Coronal ou Sagittal, avec projection MIP d'épaisseur `thickness_mm`).
    Pour chaque pixel peint sur la projection MIP, le rayon dans l'épaisseur MIP est sondé
    sur la phase correspondante afin de positionner exactement le vaisseau à sa profondeur 3D réelle.
    """
    from PIL import Image, ImageDraw

    t0 = time.time()
    cat_map = {
        "hepatic_artery": ("hepatic_artery.stl", "Artère Hépatique", "arterial"),
        "portal_vein": ("portal_vein.stl", "Veine Porte", "portal"),
        "hepatic_vein": ("hepatic_vein.stl", "Veines Sus-Hépatiques", "venous"),
        "liver_tumour": ("liver_tumour.stl", "Tumeur / Lésion", "portal"),
    }
    if category not in cat_map:
        raise ValueError(f"Catégorie vasculaire inconnue : {category}")

    stl_name, label_fr, pref_phase = cat_map[category]
    portal_vol, portal_spacing, has_ijk_lps, portal_ijk_lps = _load_job_volume_cached(job_dir, "portal")
    Z, Y, X = portal_vol.shape
    sx, sy, sz = float(portal_spacing[0]), float(portal_spacing[1]), float(portal_spacing[2])

    # Charger la phase dédiée par défaut (ou celle spécifiée sur le slab)
    phase_vols = {"portal": portal_vol}
    for ph in ("arterial", "venous"):
        if os.path.exists(os.path.join(job_dir, f"{ph}_volume.npz")):
            try:
                p_vol, _, _, _ = _load_job_volume_cached(job_dir, ph)
                if p_vol.shape == portal_vol.shape:
                    phase_vols[ph] = p_vol
            except Exception:
                pass
    used_phase = pref_phase if pref_phase in phase_vols else "portal"

    mask_3d = np.zeros((Z, Y, X), dtype=bool)

    for sl in (slabs_data or []):
        sl_phase = str(sl.get("phase") or used_phase).lower()
        vol = phase_vols.get(sl_phase, phase_vols.get(used_phase, portal_vol))
        if sl_phase in phase_vols:
            used_phase = sl_phase
        plane = str(sl.get("plane") or "axial").lower()
        idx = int(sl.get("index", 0))
        thickness_mm = float(sl.get("thickness_mm", 0.0))
        img_w = max(1, int(sl.get("img_w", X)))
        img_h = max(1, int(sl.get("img_h", Y)))

        img = Image.new("L", (img_w, img_h), 0)
        draw = ImageDraw.Draw(img)
        has_ink = False

        for poly in (sl.get("polygons") or []):
            pts = [(float(p[0]), float(p[1])) for p in poly if len(p) >= 2]
            if len(pts) >= 3:
                draw.polygon(pts, fill=1)
                has_ink = True

        for stroke in (sl.get("strokes") or []):
            pts = stroke.get("points") or []
            r = max(1, int(round(float(stroke.get("radius", 5)))))
            if len(pts) == 1:
                cx, cy = float(pts[0][0]), float(pts[0][1])
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True
            elif len(pts) >= 2:
                flat = [(float(p[0]), float(p[1])) for p in pts]
                draw.line(flat, fill=1, width=2 * r)
                for cx, cy in flat:
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True

        if not has_ink:
            continue

        arr_2d = np.asarray(img, dtype=bool)

        if plane == "axial":
            if arr_2d.shape != (Y, X):
                arr_2d = np.asarray(img.resize((X, Y), Image.Resampling.NEAREST), dtype=bool)
            if thickness_mm <= 0.5:
                z_c = max(0, min(Z - 1, idx))
                for dz in (-1, 0, 1):
                    if 0 <= z_c + dz < Z:
                        mask_3d[z_c + dz] |= arr_2d
            else:
                if thickness_mm >= 500.0:
                    z_start, z_end = 0, Z
                else:
                    t_sl = max(1, int(round(thickness_mm / sz)))
                    half = t_sl // 2
                    z_start = max(0, max(0, min(Z - 1, idx)) - half)
                    z_end = min(Z, z_start + t_sl)
                slab = vol[z_start:z_end, :, :]  # (D, Y, X)
                ray_max = np.max(slab, axis=0)
                peak_idx = np.argmax(slab, axis=0)
                d_grid = np.arange(slab.shape[0])[:, None, None]
                near_peak = np.abs(d_grid - peak_idx[None, :, :]) <= 2
                thresh = np.maximum(ray_max * 0.76, ray_max - 40.0)
                hits = (slab >= thresh[None, :, :]) & near_peak & arr_2d[None, :, :]
                mask_3d[z_start:z_end, :, :] |= hits

        elif plane == "coronal":
            # Image coronale = np.flipud(mip(Z, X)) redimensionnée en (X, H)
            if arr_2d.shape != (Z, X):
                arr_2d = np.asarray(img.resize((X, Z), Image.Resampling.NEAREST), dtype=bool)
            arr_zx = np.flipud(arr_2d)  # Annuler le flipud de render_mpr_slice -> (Z, X)
            if thickness_mm <= 0.5:
                y_c = max(0, min(Y - 1, idx))
                for dy in (-1, 0, 1):
                    if 0 <= y_c + dy < Y:
                        mask_3d[:, y_c + dy, :] |= arr_zx
            else:
                if thickness_mm >= 500.0:
                    y_start, y_end = 0, Y
                else:
                    t_sl = max(1, int(round(thickness_mm / sy)))
                    half = t_sl // 2
                    y_start = max(0, max(0, min(Y - 1, idx)) - half)
                    y_end = min(Y, y_start + t_sl)
                slab = vol[:, y_start:y_end, :]  # (Z, D, X)
                ray_max = np.max(slab, axis=1)   # (Z, X)
                peak_idx = np.argmax(slab, axis=1)
                d_grid = np.arange(slab.shape[1])[None, :, None]
                near_peak = np.abs(d_grid - peak_idx[:, None, :]) <= 2
                thresh = np.maximum(ray_max * 0.76, ray_max - 40.0)
                hits = (slab >= thresh[:, None, :]) & near_peak & arr_zx[:, None, :]
                mask_3d[:, y_start:y_end, :] |= hits

        elif plane == "sagittal":
            # Image sagittale = np.flipud(mip(Z, Y)) redimensionnée en (Y, H)
            if arr_2d.shape != (Z, Y):
                arr_2d = np.asarray(img.resize((Y, Z), Image.Resampling.NEAREST), dtype=bool)
            arr_zy = np.flipud(arr_2d)  # (Z, Y)
            if thickness_mm <= 0.5:
                x_c = max(0, min(X - 1, idx))
                for dx in (-1, 0, 1):
                    if 0 <= x_c + dx < X:
                        mask_3d[:, :, x_c + dx] |= arr_zy
            else:
                if thickness_mm >= 500.0:
                    x_start, x_end = 0, X
                else:
                    t_sl = max(1, int(round(thickness_mm / sx)))
                    half = t_sl // 2
                    x_start = max(0, max(0, min(X - 1, idx)) - half)
                    x_end = min(X, x_start + t_sl)
                slab = vol[:, :, x_start:x_end]  # (Z, Y, D)
                ray_max = np.max(slab, axis=2)   # (Z, Y)
                peak_idx = np.argmax(slab, axis=2)
                d_grid = np.arange(slab.shape[2])[None, None, :]
                near_peak = np.abs(d_grid - peak_idx[:, :, None]) <= 2
                thresh = np.maximum(ray_max * 0.76, ray_max - 40.0)
                hits = (slab >= thresh[:, :, None]) & near_peak & arr_zy[:, :, None]
                mask_3d[:, :, x_start:x_end] |= hits

    if not np.any(mask_3d):
        raise ValueError("Aucun voxel vasculaire détecté sous le tracé MIP.")

    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d
    out_stl = os.path.join(job_dir, stl_name)
    n_tris = _mask_to_smoothed_stl_lps(mask_orig_z, portal_ijk_lps, out_stl, append_existing=bool(append_existing))

    # Ne retirer que les facettes situées exactement sous la zone peinte des autres vaisseaux
    _remove_overlapping_from_other_vessels(job_dir, stl_name, new_mask_orig_z=mask_orig_z, ijk_lps=portal_ijk_lps, tol_mm=1.8)

    voxel_vol_ml = float(sx * sy * sz) / 1000.0
    vol_ml = round(float(np.sum(mask_3d)) * voxel_vol_ml, 2)

    return {
        "status": "success",
        "category": category,
        "label": label_fr,
        "phase_used": used_phase,
        "filename": stl_name,
        "slabs_count": len(slabs_data or []),
        "append_existing": bool(append_existing),
        "triangles": n_tris,
        "volume_ml": vol_ml,
        "elapsed_sec": round(time.time() - t0, 2),
    }


def erase_vessel_zone_from_2d(
    job_dir: str,
    category: str,
    slabs_data: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Outil Gomme sur coupe CT / MPR / MIP :
    Retire en 3D uniquement les facettes situées sous la zone gommée pour la structure sélectionnée
    (sans affecter les autres structures ni les autres zones de mêmes UH).
    """
    from PIL import Image, ImageDraw
    from scipy.spatial import cKDTree

    t0 = time.time()
    cat_stls = {
        "hepatic_artery": (["hepatic_artery.stl"], "Artère Hépatique"),
        "portal_vein": (["portal_vein.stl"], "Veine Porte"),
        "hepatic_vein": (["hepatic_vein.stl", "hepatic_vein_right.stl", "hepatic_vein_middle.stl", "hepatic_vein_left.stl"], "Veines Sus-Hépatiques"),
        "liver_tumour": (["liver_tumour.stl"], "Tumeur / Lésion"),
        "all_vessels": ([
            "hepatic_artery.stl", "portal_vein.stl",
            "hepatic_vein.stl", "hepatic_vein_right.stl", "hepatic_vein_middle.stl", "hepatic_vein_left.stl",
            "liver_tumour.stl"
        ], "Vaisseaux & Tumeur"),
    }
    target_stls, label_fr = cat_stls.get(category, cat_stls["all_vessels"])

    portal_vol, portal_spacing, has_ijk_lps, portal_ijk_lps = _load_job_volume_cached(job_dir, "portal")
    Z, Y, X = portal_vol.shape
    sx, sy, sz = float(portal_spacing[0]), float(portal_spacing[1]), float(portal_spacing[2])

    mask_3d = np.zeros((Z, Y, X), dtype=bool)
    for sl in (slabs_data or []):
        plane = str(sl.get("plane") or "axial").lower()
        idx = int(sl.get("index", sl.get("z", 0)))
        thickness_mm = float(sl.get("thickness_mm", 0.0))
        img_w = max(1, int(sl.get("img_w", X)))
        img_h = max(1, int(sl.get("img_h", Y)))

        img = Image.new("L", (img_w, img_h), 0)
        draw = ImageDraw.Draw(img)
        has_ink = False

        for poly in (sl.get("polygons") or []):
            pts = [(float(p[0]), float(p[1])) for p in poly if len(p) >= 2]
            if len(pts) >= 3:
                draw.polygon(pts, fill=1)
                has_ink = True

        for stroke in (sl.get("strokes") or []):
            pts = stroke.get("points") or []
            r = max(1, int(round(float(stroke.get("radius", 6)))))
            if len(pts) == 1:
                cx, cy = float(pts[0][0]), float(pts[0][1])
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True
            elif len(pts) >= 2:
                flat = [(float(p[0]), float(p[1])) for p in pts]
                draw.line(flat, fill=1, width=2 * r)
                for cx, cy in flat:
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                has_ink = True

        if not has_ink:
            continue

        arr_2d = np.asarray(img, dtype=bool)
        if plane == "axial":
            if arr_2d.shape != (Y, X):
                arr_2d = np.asarray(img.resize((X, Y), Image.Resampling.NEAREST), dtype=bool)
            if thickness_mm <= 0.5:
                z0, z1 = max(0, idx - 2), min(Z, idx + 3)
            elif thickness_mm >= 500.0:
                z0, z1 = 0, Z
            else:
                t_sl = max(2, int(round(thickness_mm / max(sz, 0.2))))
                half = t_sl // 2
                z0 = max(0, idx - half)
                z1 = min(Z, z0 + t_sl)
            mask_3d[z0:z1, :, :] |= arr_2d[None, :, :]
        elif plane == "coronal":
            if arr_2d.shape != (Z, X):
                arr_2d = np.asarray(img.resize((X, Z), Image.Resampling.NEAREST), dtype=bool)
            arr_zx = np.flipud(arr_2d)
            if thickness_mm <= 0.5:
                y0, y1 = max(0, idx - 2), min(Y, idx + 3)
            elif thickness_mm >= 500.0:
                y0, y1 = 0, Y
            else:
                t_sl = max(2, int(round(thickness_mm / max(sy, 0.2))))
                half = t_sl // 2
                y0 = max(0, idx - half)
                y1 = min(Y, y0 + t_sl)
            mask_3d[:, y0:y1, :] |= arr_zx[:, None, :]
        else:
            if arr_2d.shape != (Z, Y):
                arr_2d = np.asarray(img.resize((Y, Z), Image.Resampling.NEAREST), dtype=bool)
            arr_zy = np.flipud(arr_2d)
            if thickness_mm <= 0.5:
                x0, x1 = max(0, idx - 2), min(X, idx + 3)
            elif thickness_mm >= 500.0:
                x0, x1 = 0, X
            else:
                t_sl = max(2, int(round(thickness_mm / max(sx, 0.2))))
                half = t_sl // 2
                x0 = max(0, idx - half)
                x1 = min(X, x0 + t_sl)
            mask_3d[:, :, x0:x1] |= arr_zy[:, :, None]

    if not np.any(mask_3d):
        raise ValueError("Aucune zone gommée détectée sur la coupe.")

    mask_orig_z = np.flipud(mask_3d) if has_ijk_lps else mask_3d

    # Si on gomme la tumeur (ou toutes structures) et que user_tumor_cutout.npz existe, mettre à jour le masque volumique + STL lissé
    tumor_vox_removed = 0
    if category in ("liver_tumour", "all_vessels", "all_structures"):
        cutout_npz = os.path.join(job_dir, "user_tumor_cutout.npz")
        tum_stl = os.path.join(job_dir, "liver_tumour.stl")
        if os.path.exists(cutout_npz):
            try:
                t_mask = np.load(cutout_npz)["mask"].astype(bool)
                if t_mask.shape == mask_orig_z.shape:
                    before_cnt = int(np.sum(t_mask))
                    t_mask &= ~mask_orig_z
                    after_cnt = int(np.sum(t_mask))
                    if after_cnt < before_cnt:
                        tumor_vox_removed = before_cnt - after_cnt
                        if after_cnt > 0:
                            np.savez_compressed(cutout_npz, mask=t_mask.astype(np.uint8))
                            _mask_to_smoothed_stl_lps(t_mask, portal_ijk_lps, tum_stl, append_existing=False, upsample_z=True, taubin_iters=32)
                        else:
                            os.remove(cutout_npz)
                            if os.path.exists(tum_stl):
                                os.remove(tum_stl)
                        if category == "liver_tumour":
                            return {
                                "status": "success",
                                "category": category,
                                "label": label_fr,
                                "removed_triangles": max(1, tumor_vox_removed),
                                "elapsed_sec": round(time.time() - t0, 2),
                            }
            except Exception:
                pass

    iz, iy, ix = np.where(mask_orig_z)
    if len(iz) > 25000:
        step = max(1, len(iz) // 25000)
        iz, iy, ix = iz[::step], iy[::step], ix[::step]
    hom = np.column_stack([ix, iy, iz, np.ones(len(iz), dtype=np.float64)])
    erase_pts_lps = (hom @ np.asarray(portal_ijk_lps, dtype=np.float64).T)[:, :3].astype(np.float32)

    tree = cKDTree(erase_pts_lps)
    dt = np.dtype([
        ("norm", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2"),
    ])

    total_removed = 0
    tol_mm = max(2.0, float(max(sx, sy, sz)) * 1.4)
    for stl_name in target_stls:
        spath = os.path.join(job_dir, stl_name)
        if not os.path.exists(spath) or os.path.getsize(spath) <= 84:
            continue
        try:
            with open(spath, "rb") as f:
                f.seek(80)
                n = struct.unpack("<I", f.read(4))[0]
                data = np.frombuffer(f.read(n * 50), dtype=dt).copy()
            if len(data) == 0:
                continue
            centers = (data["v1"] + data["v2"] + data["v3"]) / 3.0
            dists, _ = tree.query(centers, k=1)
            keep = dists > tol_mm
            removed_here = int(np.sum(~keep))
            if removed_here > 0:
                rem = data[keep]
                with open(spath, "wb") as wf:
                    wf.write(b"HepaVol Eraser Cut LPS".ljust(80, b"\x00"))
                    wf.write(struct.pack("<I", len(rem)))
                    wf.write(rem.tobytes())
                total_removed += removed_here
        except Exception:
            continue

    return {
        "status": "success",
        "category": category,
        "label": label_fr,
        "removed_triangles": total_removed,
        "elapsed_sec": round(time.time() - t0, 2),
    }
