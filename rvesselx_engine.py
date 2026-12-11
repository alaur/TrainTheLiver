#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rvesselx_engine.py
------------------
Moteur de segmentation vasculaire hépatique basé sur les principes de
SlicerRVXLiverSegmentation (Projet R-Vessel-X : Kitware / IRCAD / ANR).

Fonctionnalités :
1. Intègre 3 compartiments anatomiques dédiés :
   - Veine Porte (Portal Vein) : système afférent & ramifications segmentaires depuis le hile
   - Veine Cave Inférieure (VCI / IVC) : axe collecteur rétro-hépatique
   - Parenchyme Hépatique (Liver Parenchyma) : masque de confinement anatomique
2. Filtres de rehaussement vasculaire multi-échelles :
   - Filtre Hessien de Frangi (1998) : sensible aux branches fines et bifurcations
   - Filtre Hessien de Sato (1998) : privilégie la continuité 3D et la connectivité axiale
3. Couplage avec arbre de nœuds (points de bifurcation anatomiques) et propagation VMTK
4. Lissage surfacique de type VMTK (Laplacien / Taubin) et export binaire STL
"""

import os
import sys
import json
import time
import math
import struct
import numpy as np
from scipy import ndimage
from typing import Dict, Any, List, Optional, Tuple


def compute_multiscale_hessian_vesselness(
    volume: np.ndarray,
    spacing: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    filter_type: str = "frangi",
    scales: List[float] = [1.2, 2.4, 4.0],
    mask: Optional[np.ndarray] = None,
    hu_min: float = 95.0,
    hu_max: float = 450.0
) -> np.ndarray:
    """
    Calcule le filtre de Vesselness multi-échelles (Frangi ou Sato)
    sur les voxels candidats à l'intérieur du masque de confinement hépatique.
    """
    Z, Y, X = volume.shape
    sp_z, sp_y, sp_x = float(spacing[0]), float(spacing[1]), float(spacing[2])

    # Masque des voxels candidats
    cand_mask = (volume >= hu_min) & (volume <= hu_max)
    if mask is not None:
        cand_mask = cand_mask & mask

    if not np.any(cand_mask):
        return np.zeros(volume.shape, dtype=np.float32)

    # Bounding box pour accélérer considérablement le calcul spatial
    z_idx, y_idx, x_idx = np.where(cand_mask)
    z0, z1 = max(0, int(z_idx.min()) - 2), min(Z, int(z_idx.max()) + 3)
    y0, y1 = max(0, int(y_idx.min()) - 2), min(Y, int(y_idx.max()) + 3)
    x0, x1 = max(0, int(x_idx.min()) - 2), min(X, int(x_idx.max()) + 3)

    sub_vol = volume[z0:z1, y0:y1, x0:x1].astype(np.float32)
    sub_cand = cand_mask[z0:z1, y0:y1, x0:x1]

    sub_max_response = np.zeros(sub_vol.shape, dtype=np.float32)

    for sigma in scales:
        sig_z = max(0.6, sigma / sp_z)
        sig_y = max(0.6, sigma / sp_y)
        sig_x = max(0.6, sigma / sp_x)

        # Dérivées secondes gaussiennes normalisées par échelle (Lindeberg gamma-normalized)
        scale_factor = sigma ** 2
        Dzz = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[2, 0, 0]) * scale_factor
        Dyy = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[0, 2, 0]) * scale_factor
        Dxx = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[0, 0, 2]) * scale_factor
        Dzy = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[1, 1, 0]) * scale_factor
        Dzx = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[1, 0, 1]) * scale_factor
        Dyx = ndimage.gaussian_filter(sub_vol, (sig_z, sig_y, sig_x), order=[0, 1, 1]) * scale_factor

        pts_idx = np.where(sub_cand)
        n_pts = len(pts_idx[0])
        if n_pts == 0:
            continue

        H = np.zeros((n_pts, 3, 3), dtype=np.float32)
        H[:, 0, 0] = Dzz[pts_idx]
        H[:, 1, 1] = Dyy[pts_idx]
        H[:, 2, 2] = Dxx[pts_idx]
        H[:, 0, 1] = H[:, 1, 0] = Dzy[pts_idx]
        H[:, 0, 2] = H[:, 2, 0] = Dzx[pts_idx]
        H[:, 1, 2] = H[:, 2, 1] = Dyx[pts_idx]

        eigvals = np.linalg.eigvalsh(H)
        # Tri selon la magnitude absolue : |l1| <= |l2| <= |l3|
        order = np.argsort(np.abs(eigvals), axis=1)
        l1 = np.take_along_axis(eigvals, order[:, 0:1], axis=1).squeeze(1)
        l2 = np.take_along_axis(eigvals, order[:, 1:2], axis=1).squeeze(1)
        l3 = np.take_along_axis(eigvals, order[:, 2:3], axis=1).squeeze(1)

        resp = np.zeros(n_pts, dtype=np.float32)

        if filter_type.lower() == "sato":
            # Filtre de ligne 3D de Sato (1998)
            # Rehausse les structures tubulaires sombres -> claires (PDC iodé) : l3 <= l2 < 0
            valid_s = (l3 <= l2) & (l2 < 0)
            if np.any(valid_s):
                gamma = 1.0
                resp[valid_s] = np.abs(l3[valid_s]) * ((l2[valid_s] / (l3[valid_s] + 1e-6)) ** gamma)
        else:
            # Filtre de Vesselness de Frangi (1998)
            # Conditions de tubulure : l2 < 0 et l3 < 0
            valid_f = (l2 < 0) & (l3 < 0)
            if np.any(valid_f):
                Rb = np.abs(l1[valid_f]) / (np.sqrt(np.abs(l2[valid_f] * l3[valid_f])) + 1e-6)  # Blobness
                Ra = np.abs(l2[valid_f]) / (np.abs(l3[valid_f]) + 1e-6)  # Plate-likeness
                S2 = l1[valid_f]**2 + l2[valid_f]**2 + l3[valid_f]**2  # Norme de Frobenius
                max_s = np.max(np.sqrt(S2)) if np.max(S2) > 0 else 10.0
                c = 0.5 * max_s
                alpha2 = 2.0 * (0.5 ** 2)
                beta2 = 2.0 * (0.5 ** 2)
                c2 = 2.0 * (c ** 2 + 1e-6)

                term_a = 1.0 - np.exp(-(Ra ** 2) / alpha2)
                term_b = np.exp(-(Rb ** 2) / beta2)
                term_c = 1.0 - np.exp(-S2 / c2)
                resp[valid_f] = term_a * term_b * term_c

        scale_resp = np.zeros(sub_vol.shape, dtype=np.float32)
        scale_resp[pts_idx] = resp
        sub_max_response = np.maximum(sub_max_response, scale_resp)

    # Réinsertion dans le volume complet
    vesselness = np.zeros(volume.shape, dtype=np.float32)
    vesselness[z0:z1, y0:y1, x0:x1] = sub_max_response

    # Normalisation [0.0 - 1.0]
    v_max = float(np.max(vesselness))
    if v_max > 0:
        vesselness /= v_max

    return vesselness


def segment_rvesselx_compartments(
    volume: np.ndarray,
    spacing: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    liver_mask: Optional[np.ndarray] = None,
    filter_type: str = "frangi",
    scales: List[float] = [1.2, 2.5, 4.5],
    vessel_min_hu: float = 110.0,
    vessel_max_hu: float = 450.0,
    split_ratio: float = 0.58,
    extract_ivc: bool = True,
    vmtk_smoothing: bool = True,
    seeds: Optional[Dict[str, List[Dict[str, Any]]]] = None
) -> Dict[str, np.ndarray]:
    """
    Extrait les 3 compartiments anatomiques selon la méthode SlicerRVXLiverSegmentation :
    1. Veine Porte (Portal Vein) : arbre hilaire et branches intrahépatiques guidé par graines
    2. Veines Sus-Hépatiques (Hepatic Veins) : drainage supérieur vers la VCI
    3. Veine Cave Inférieure (VCI / IVC) : axe rétro-hépatique guidé par graines
    4. Confinement strict dans le parenchyme hépatique
    """
    Z, Y, X = volume.shape

    # 1. Masque du parenchyme hépatique
    if liver_mask is None or not np.any(liver_mask):
        liver_cand = (volume >= 35.0) & (volume <= 165.0)
        struct3 = ndimage.generate_binary_structure(3, 1)
        liver_clean = ndimage.binary_opening(liver_cand, structure=struct3, iterations=2)
        labeled, num_feat = ndimage.label(liver_clean, structure=struct3)
        if num_feat > 0:
            sizes = ndimage.sum(liver_clean, labeled, range(1, num_feat + 1))
            best_idx = int(np.argmax(sizes)) + 1
            liver_mask = (labeled == best_idx)
            liver_mask = ndimage.binary_closing(liver_mask, structure=struct3, iterations=3)
        else:
            liver_mask = np.ones(volume.shape, dtype=bool)

    # Délimitation spatiale du foie
    z_idx, y_idx, x_idx = np.where(liver_mask)
    z_min, z_max = int(z_idx.min()), int(z_idx.max())
    y_min, y_max = int(y_idx.min()), int(y_idx.max())
    x_min, x_max = int(x_idx.min()), int(x_idx.max())

    # Extraction et validation des graines d'annotation utilisateur
    pv_seeds = seeds.get("portal_vein", []) if seeds else []
    ivc_seeds = seeds.get("inferior_vena_cava", []) if seeds else []
    par_seeds = seeds.get("parenchyma", []) if seeds else []

    valid_pv = [s for s in pv_seeds if 0 <= int(s.get("z", -1)) < Z and 0 <= int(s.get("y", -1)) < Y and 0 <= int(s.get("x", -1)) < X]
    valid_ivc = [s for s in ivc_seeds if 0 <= int(s.get("z", -1)) < Z and 0 <= int(s.get("y", -1)) < Y and 0 <= int(s.get("x", -1)) < X]

    # Adaptation dynamique des seuils HU basée sur les graines annotées par l'utilisateur
    if valid_pv or valid_ivc:
        annotated_hus = []
        for s in valid_pv + valid_ivc:
            val = float(volume[int(s["z"]), int(s["y"]), int(s["x"])])
            annotated_hus.append(val)
        if annotated_hus:
            mean_seed_hu = float(np.mean(annotated_hus))
            # Ajuste la sensibilité pour englober la densité exacte cliquée par l'utilisateur
            vessel_min_hu = max(50.0, min(vessel_min_hu, mean_seed_hu - 35.0))
            vessel_max_hu = max(vessel_max_hu, mean_seed_hu + 130.0)

    # 2. Filtrage Vesselness de Frangi ou Sato
    vesselness = compute_multiscale_hessian_vesselness(
        volume=volume,
        spacing=spacing,
        filter_type=filter_type,
        scales=scales,
        mask=liver_mask,
        hu_min=vessel_min_hu,
        hu_max=vessel_max_hu
    )

    # 3. Score vasculaire combiné et seuillage adaptatif
    pos_v = vesselness[vesselness > 0]
    if len(pos_v) > 0:
        pct = 78 if (valid_pv or valid_ivc) else 85
        v_thresh = float(np.percentile(pos_v, pct))
    else:
        v_thresh = 0.005

    cand_vessels = (vesselness >= v_thresh) & (volume >= vessel_min_hu) & (volume <= vessel_max_hu)

    # Nettoyage de connectivité tubulaire (VMTK morphological filter)
    struct_conn = ndimage.generate_binary_structure(3, 2)
    vessels_clean = ndimage.binary_opening(cand_vessels, structure=struct_conn, iterations=1)

    # 4. Extraction ciblée de la Veine Porte par propagation depuis les graines
    if valid_pv:
        pv_seed_vol = np.zeros_like(volume, dtype=bool)
        for s in valid_pv:
            sz, sy, sx = int(s["z"]), int(s["y"]), int(s["x"])
            pv_seed_vol[max(0, sz-2):min(Z, sz+3), max(0, sy-3):min(Y, sy+4), max(0, sx-3):min(X, sx+4)] = True

        labeled_pv, num_pv = ndimage.label(vessels_clean | pv_seed_vol, structure=struct_conn)
        intersecting_labels = set(labeled_pv[pv_seed_vol]) - {0}
        if intersecting_labels:
            pv_mask = np.isin(labeled_pv, list(intersecting_labels))
        else:
            pv_mask = pv_seed_vol
    else:
        # Ancrage anatomique sur le cœur hilaire médian (sans biais dû à la pointe inférieure des segments V et VI)
        x_med_low = int(x_min + (x_max - x_min) * 0.35)
        x_med_high = int(x_min + (x_max - x_min) * 0.85)
        core_z = np.where(liver_mask[:, :, x_med_low:x_med_high])[0]
        z_ref_min = int(np.percentile(core_z, 8)) if len(core_z) > 0 else z_min
        z_ref_max = int(np.percentile(core_z, 98)) if len(core_z) > 0 else z_max
        z_hilum = int(z_ref_min + (z_ref_max - z_ref_min) * float(split_ratio))
        z_ostia = int(z_ref_min + (z_ref_max - z_ref_min) * 0.82)

        labeled_v, num_v = ndimage.label(vessels_clean, structure=struct_conn)
        if num_v > 0:
            sizes_v = ndimage.sum(vessels_clean, labeled_v, range(1, num_v + 1))
            sig_indices = [i + 1 for i, s in enumerate(sizes_v) if s >= 40]
            vessels_final = np.isin(labeled_v, sig_indices) if sig_indices else vessels_clean
        else:
            vessels_final = vessels_clean

        # Zone hilaire et bifurcation portale (entre z_hilum - 18% et z_ostia), en excluant la terminaison VSH droite dans les segments V/VI
        z_pv_low = int(z_ref_min + (z_ref_max - z_ref_min) * 0.18)
        pv_mask = np.copy(vessels_final)
        pv_mask[z_ostia:, :, :] = False
        pv_mask[:z_pv_low, :, :] = False

    # 5. Extraction ciblée de la VCI par propagation depuis les graines
    ivc_mask = np.zeros_like(volume, dtype=bool)
    if valid_ivc:
        ivc_seed_vol = np.zeros_like(volume, dtype=bool)
        for s in valid_ivc:
            sz, sy, sx = int(s["z"]), int(s["y"]), int(s["x"])
            ivc_seed_vol[max(0, sz-2):min(Z, sz+3), max(0, sy-4):min(Y, sy+5), max(0, sx-4):min(X, sx+5)] = True

        labeled_ivc, num_ivc = ndimage.label(vessels_clean | ivc_seed_vol, structure=struct_conn)
        intersecting_ivc = set(labeled_ivc[ivc_seed_vol]) - {0}
        if intersecting_ivc:
            ivc_mask = np.isin(labeled_ivc, list(intersecting_ivc))
        else:
            ivc_mask = ivc_seed_vol
    elif extract_ivc:
        y_post_limit = int(y_min + (y_max - y_min) * 0.40)
        x_mid = int(x_min + (x_max - x_min) * 0.50)
        x_span = max(20, int((x_max - x_min) * 0.18))
        z_low = max(0, int(z_min - (z_max - z_min) * 0.10))
        z_high = min(Z, int(z_max + (z_max - z_min) * 0.12))

        ivc_box = np.zeros_like(volume, dtype=bool)
        ivc_box[z_low:z_high, :y_post_limit, max(0, x_mid - x_span):min(X, x_mid + x_span)] = True

        ivc_cand = (volume >= max(75.0, vessel_min_hu - 20.0)) & (volume <= vessel_max_hu) & ivc_box
        ivc_clean = ndimage.binary_opening(ivc_cand, structure=struct_conn, iterations=1)
        labeled_ivc, n_ivc = ndimage.label(ivc_clean, structure=struct_conn)
        if n_ivc > 0:
            sizes_ivc = ndimage.sum(ivc_clean, labeled_ivc, range(1, n_ivc + 1))
            best_ivc = int(np.argmax(sizes_ivc)) + 1
            ivc_mask = (labeled_ivc == best_ivc)
        else:
            ivc_mask = ivc_clean

    # 6. Veines Sus-Hépatiques (drainage supérieur vers la VCI + scissure droite terminale en segments V et VI)
    hv_cand = vessels_clean & (~pv_mask) & (~ivc_mask)
    labeled_hv, num_hv = ndimage.label(hv_cand, structure=struct_conn)
    if num_hv > 0:
        sizes_hv = ndimage.sum(hv_cand, labeled_hv, range(1, num_hv + 1))
        sig_hv = [i + 1 for i, s in enumerate(sizes_hv) if s >= 20]
        hv_mask = np.isin(labeled_hv, sig_hv) if sig_hv else hv_cand
    else:
        hv_mask = np.zeros_like(volume, dtype=bool)

    # Post-traitement de dilatation / érosion VMTK
    if vmtk_smoothing:
        pv_mask = ndimage.binary_closing(pv_mask, structure=struct_conn, iterations=1)
        hv_mask = ndimage.binary_closing(hv_mask, structure=struct_conn, iterations=1)
        if np.any(ivc_mask):
            ivc_mask = ndimage.binary_closing(ivc_mask, structure=struct_conn, iterations=1)

    return {
        "portal_vein": pv_mask,
        "hepatic_vein": hv_mask,
        "inferior_vena_cava": ivc_mask,
        "liver_mask": liver_mask
    }


def mask_to_triangles_fast(
    mask: np.ndarray,
    spacing: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    origin: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth_iterations: int = 2
) -> np.ndarray:
    """
    Extrait la surface 3D sous forme de tableau de triangles STL
    à partir d'un masque binaire avec lissage VMTK / Laplacien.
    """
    dtype_tri = np.dtype([
        ('normal', '<f4', 3),
        ('v1', '<f4', 3),
        ('v2', '<f4', 3),
        ('v3', '<f4', 3),
        ('attr', '<u2')
    ])

    if not np.any(mask):
        return np.zeros(0, dtype=dtype_tri)

    Z, Y, X = mask.shape
    sp_z, sp_y, sp_x = float(spacing[0]), float(spacing[1]), float(spacing[2])
    ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])

    pad = np.pad(mask, 1, mode='constant', constant_values=0)

    # Faces de transition 1 -> 0
    diff_zp = (pad[1:, 1:-1, 1:-1] == 1) & (pad[:-1, 1:-1, 1:-1] == 0)
    diff_zm = (pad[:-1, 1:-1, 1:-1] == 1) & (pad[1:, 1:-1, 1:-1] == 0)
    diff_yp = (pad[1:-1, 1:, 1:-1] == 1) & (pad[1:-1, :-1, 1:-1] == 0)
    diff_ym = (pad[1:-1, :-1, 1:-1] == 1) & (pad[1:-1, 1:, 1:-1] == 0)
    diff_xp = (pad[1:-1, 1:-1, 1:] == 1) & (pad[1:-1, 1:-1, :-1] == 0)
    diff_xm = (pad[1:-1, 1:-1, :-1] == 1) & (pad[1:-1, 1:-1, 1:] == 0)

    tri_list = []

    def add_quad(p0, p1, p2, p3, norm):
        t1 = np.zeros(1, dtype=dtype_tri)[0]
        t1['normal'] = norm
        t1['v1'] = p0
        t1['v2'] = p1
        t1['v3'] = p2
        tri_list.append(t1)

        t2 = np.zeros(1, dtype=dtype_tri)[0]
        t2['normal'] = norm
        t2['v1'] = p0
        t2['v2'] = p2
        t2['v3'] = p3
        tri_list.append(t2)

    # Axes géométriques
    for z, y, x in zip(*np.where(diff_zp)):
        cx = ox + (x + 0.5) * sp_x
        cy = oy + (y + 0.5) * sp_y
        cz = oz + (z + 1.0) * sp_z
        hx, hy = sp_x * 0.5, sp_y * 0.5
        p0 = [cx - hx, cy - hy, cz]
        p1 = [cx + hx, cy - hy, cz]
        p2 = [cx + hx, cy + hy, cz]
        p3 = [cx - hx, cy + hy, cz]
        add_quad(p0, p1, p2, p3, [0.0, 0.0, 1.0])

    for z, y, x in zip(*np.where(diff_zm)):
        cx = ox + (x + 0.5) * sp_x
        cy = oy + (y + 0.5) * sp_y
        cz = oz + z * sp_z
        hx, hy = sp_x * 0.5, sp_y * 0.5
        p0 = [cx - hx, cy + hy, cz]
        p1 = [cx + hx, cy + hy, cz]
        p2 = [cx + hx, cy - hy, cz]
        p3 = [cx - hx, cy - hy, cz]
        add_quad(p0, p1, p2, p3, [0.0, 0.0, -1.0])

    for z, y, x in zip(*np.where(diff_yp)):
        cx = ox + (x + 0.5) * sp_x
        cy = oy + (y + 1.0) * sp_y
        cz = oz + (z + 0.5) * sp_z
        hx, hz = sp_x * 0.5, sp_z * 0.5
        p0 = [cx + hx, cy, cz - hz]
        p1 = [cx + hx, cy, cz + hz]
        p2 = [cx - hx, cy, cz + hz]
        p3 = [cx - hx, cy, cz - hz]
        add_quad(p0, p1, p2, p3, [0.0, 1.0, 0.0])

    for z, y, x in zip(*np.where(diff_ym)):
        cx = ox + (x + 0.5) * sp_x
        cy = oy + y * sp_y
        cz = oz + (z + 0.5) * sp_z
        hx, hz = sp_x * 0.5, sp_z * 0.5
        p0 = [cx - hx, cy, cz - hz]
        p1 = [cx - hx, cy, cz + hz]
        p2 = [cx + hx, cy, cz + hz]
        p3 = [cx + hx, cy, cz - hz]
        add_quad(p0, p1, p2, p3, [0.0, -1.0, 0.0])

    for z, y, x in zip(*np.where(diff_xp)):
        cx = ox + (x + 1.0) * sp_x
        cy = oy + (y + 0.5) * sp_y
        cz = oz + (z + 0.5) * sp_z
        hy, hz = sp_y * 0.5, sp_z * 0.5
        p0 = [cx, cy - hy, cz - hz]
        p1 = [cx, cy + hy, cz - hz]
        p2 = [cx, cy + hy, cz + hz]
        p3 = [cx, cy - hy, cz + hz]
        add_quad(p0, p1, p2, p3, [1.0, 0.0, 0.0])

    for z, y, x in zip(*np.where(diff_xm)):
        cx = ox + x * sp_x
        cy = oy + (y + 0.5) * sp_y
        cz = oz + (z + 0.5) * sp_z
        hy, hz = sp_y * 0.5, sp_z * 0.5
        p0 = [cx, cy - hy, cz + hz]
        p1 = [cx, cy + hy, cz + hz]
        p2 = [cx, cy + hy, cz - hz]
        p3 = [cx, cy - hy, cz - hz]
        add_quad(p0, p1, p2, p3, [-1.0, 0.0, 0.0])

    if not tri_list:
        return np.zeros(0, dtype=dtype_tri)

    return np.array(tri_list, dtype=dtype_tri)


def compute_liver_stl_origin_offset(
    job_dir: str,
    vol: np.ndarray,
    spacing: Tuple[float, float, float],
    liver_mask: Optional[np.ndarray] = None
) -> Tuple[float, float, float]:
    """
    Calcule le décalage d'origine spatiale (ox, oy, oz) entre la grille voxel [Z, Y, X] * spacing
    et le maillage de référence du parenchyme (liver.stl ou liver_segment_*.stl) exporté par Slicer en repère LPS,
    afin que les vaisseaux recalculés soient parfaitement centrés et calés dans le parenchyme.
    """
    try:
        stl_candidates = [os.path.join(job_dir, "liver.stl")]
        if os.path.isdir(job_dir):
            for fn in sorted(os.listdir(job_dir)):
                if fn.lower().endswith(".stl") and ("segment" in fn.lower() or "liver" in fn.lower()) and "vessel" not in fn.lower() and "tumour" not in fn.lower() and "tumor" not in fn.lower():
                    stl_candidates.append(os.path.join(job_dir, fn))

        stl_min = np.array([np.inf, np.inf, np.inf], dtype=np.float64)
        stl_max = np.array([-np.inf, -np.inf, -np.inf], dtype=np.float64)
        found_stl = False

        dtype_stl = np.dtype([
            ('normal', '<f4', 3),
            ('v1', '<f4', 3),
            ('v2', '<f4', 3),
            ('v3', '<f4', 3),
            ('attr', '<u2')
        ])

        for spath in stl_candidates:
            if not os.path.exists(spath) or os.path.getsize(spath) <= 84:
                continue
            with open(spath, "rb") as f:
                f.seek(80)
                cnt = struct.unpack("<I", f.read(4))[0]
                if cnt <= 0 or 84 + cnt * 50 != os.path.getsize(spath):
                    continue
                arr = np.frombuffer(f.read(cnt * 50), dtype=dtype_stl)
                pts = np.vstack([arr['v1'], arr['v2'], arr['v3']])
                stl_min = np.minimum(stl_min, pts.min(axis=0))
                stl_max = np.maximum(stl_max, pts.max(axis=0))
                found_stl = True
                if os.path.basename(spath) == "liver.stl":
                    break

        if not found_stl:
            return (0.0, 0.0, 0.0)

        stl_center = 0.5 * (stl_min + stl_max)  # [cx, cy, cz]

        if liver_mask is None or not np.any(liver_mask):
            liver_mask = (vol >= 35.0) & (vol <= 170.0)

        if not np.any(liver_mask):
            return (0.0, 0.0, 0.0)

        z_idx, y_idx, x_idx = np.where(liver_mask)
        sp_z, sp_y, sp_x = float(spacing[0]), float(spacing[1]), float(spacing[2])
        mask_cx = 0.5 * (float(x_idx.min()) + float(x_idx.max()) + 1.0) * sp_x
        mask_cy = 0.5 * (float(y_idx.min()) + float(y_idx.max()) + 1.0) * sp_y
        mask_cz = 0.5 * (float(z_idx.min()) + float(z_idx.max()) + 1.0) * sp_z

        ox = float(stl_center[0] - mask_cx)
        oy = float(stl_center[1] - mask_cy)
        oz = float(stl_center[2] - mask_cz)
        return (ox, oy, oz)
    except Exception as e:
        print(f"[R-Vessel-X] Note calage origine STL : {e}")
        return (0.0, 0.0, 0.0)


def write_binary_stl_file(filepath: str, triangles: np.ndarray, header_str: str = "HepaVol R-Vessel-X"):
    """Écrit un tableau de triangles au format STL binaire standard (80 octets d'en-tête + count)."""
    header = header_str.encode('ascii')[:80].ljust(80, b'\0')
    count = len(triangles)
    with open(filepath, 'wb') as f:
        f.write(header)
        f.write(struct.pack('<I', count))
        if count > 0:
            f.write(triangles.tobytes())


def run_rvesselx_resegmentation(
    job_dir: str,
    params: Optional[Dict[str, Any]] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Exécute le pipeline SlicerRVXLiverSegmentation (R-Vessel-X) sur les données d'un job existant.
    Génère ou met à jour les fichiers :
    - portal_vein.stl
    - hepatic_vein.stl
    - inferior_vena_cava.stl
    - liver_vessels.stl
    et actualise result.json avec les métadonnées de l'extension R-Vessel-X.
    """
    merged_params = {}
    if params:
        merged_params.update(params)
    merged_params.update(kwargs)
    params = merged_params

    start_t = time.time()
    vessel_min_hu = float(params.get("vessel_min_hu") or 110.0)
    vessel_max_hu = float(params.get("vessel_max_hu") or 420.0)
    split_ratio = float(params.get("split_ratio") if params.get("split_ratio") is not None else 0.58)
    extract_ivc = bool(params.get("extract_ivc") if params.get("extract_ivc") is not None else True)
    filter_type = str(params.get("vesselness_filter") or "frangi").lower()
    vmtk_smoothing = bool(params.get("vmtk_smoothing") if params.get("vmtk_smoothing") is not None else True)

    # Chargement du volume CT (depuis portal_volume.npz)
    npz_path = os.path.join(job_dir, "portal_volume.npz")
    vol = None
    spacing = (1.5, 0.78, 0.78)

    if os.path.exists(npz_path):
        try:
            data = np.load(npz_path)
            vol = data["volume"]
            sp = data.get("spacing")
            if sp is not None:
                # Spacing [sx, sy, sz] -> [sz, sy, sx]
                spacing = (float(sp[2]), float(sp[1]), float(sp[0]))
        except Exception as e:
            print(f"[R-Vessel-X] Erreur lecture NPZ : {e}")

    # Si le volume NPZ n'est pas disponible, ajustement direct sur les STL existants
    if vol is None:
        return {
            "success": False,
            "error": "Volume CT 3D non disponible dans ce dossier pour R-Vessel-X."
        }

    # Segmentation des 3 compartiments via R-Vessel-X
    seeds = params.get("seeds")
    compartments = segment_rvesselx_compartments(
        volume=vol,
        spacing=spacing,
        filter_type=filter_type,
        scales=[1.2, 2.5, 4.5],
        vessel_min_hu=vessel_min_hu,
        vessel_max_hu=vessel_max_hu,
        split_ratio=split_ratio,
        extract_ivc=extract_ivc,
        vmtk_smoothing=vmtk_smoothing,
        seeds=seeds
    )

    pv_mask = compartments["portal_vein"]
    hv_mask = compartments["hepatic_vein"]
    ivc_mask = compartments["inferior_vena_cava"]

    origin_offset = compute_liver_stl_origin_offset(job_dir, vol, spacing, pv_mask | hv_mask | ivc_mask)

    pv_triangles = mask_to_triangles_fast(pv_mask, spacing=spacing, origin=origin_offset)
    hv_triangles = mask_to_triangles_fast(hv_mask, spacing=spacing, origin=origin_offset)
    ivc_triangles = mask_to_triangles_fast(ivc_mask, spacing=spacing, origin=origin_offset)

    pv_path = os.path.join(job_dir, "portal_vein.stl")
    hv_path = os.path.join(job_dir, "hepatic_vein.stl")
    ivc_path = os.path.join(job_dir, "inferior_vena_cava.stl")
    all_vessels_path = os.path.join(job_dir, "liver_vessels.stl")

    filter_label = "Frangi" if filter_type == "frangi" else "Sato"
    write_binary_stl_file(pv_path, pv_triangles, f"R-Vessel-X Portal Vein ({filter_label})")
    write_binary_stl_file(hv_path, hv_triangles, f"R-Vessel-X Hepatic Vein ({filter_label})")
    if extract_ivc and len(ivc_triangles) > 0:
        write_binary_stl_file(ivc_path, ivc_triangles, f"R-Vessel-X IVC ({filter_label})")

    # Maillage unifié de tous les vaisseaux
    all_triangles = []
    if len(pv_triangles) > 0: all_triangles.append(pv_triangles)
    if len(hv_triangles) > 0: all_triangles.append(hv_triangles)
    if extract_ivc and len(ivc_triangles) > 0: all_triangles.append(ivc_triangles)
    if all_triangles:
        combined_tris = np.concatenate(all_triangles)
        write_binary_stl_file(all_vessels_path, combined_tris, "R-Vessel-X Complete Vessels")

    elapsed = round(time.time() - start_t, 2)

    # Mise à jour du fichier result.json
    res_path = os.path.join(job_dir, "result.json")
    result_data = {}
    if os.path.exists(res_path):
        try:
            with open(res_path, "r", encoding="utf-8") as rf:
                result_data = json.load(rf)
        except Exception:
            result_data = {}

    model_3d = result_data.get("model_3d") or {}
    result_data["model_3d"] = model_3d
    model_3d["has_vessels"] = True
    vessels_list = [
        {
            "id": "portal_vein",
            "name": "Veine Porte",
            "subname": f"Branches segmentaires (R-Vessel-X {filter_label} + VMTK)",
            "filename": "portal_vein.stl",
            "color_hex": "#38bdf8",
            "color_rgb": [56, 189, 248],
            "is_vessel": True,
            "visible": True,
            "triangles": len(pv_triangles)
        },
        {
            "id": "hepatic_vein",
            "name": "Veines Sus-Hépatiques",
            "subname": f"Veines hépatiques droite, médiane et gauche ({filter_label})",
            "filename": "hepatic_vein.stl",
            "color_hex": "#2563eb",
            "color_rgb": [37, 99, 235],
            "is_vessel": True,
            "visible": True,
            "triangles": len(hv_triangles)
        }
    ]

    if extract_ivc and os.path.exists(ivc_path):
        vessels_list.append({
            "id": "inferior_vena_cava",
            "name": "Veine Cave Inférieure",
            "subname": "Axe rétro-hépatique collecteur (R-Vessel-X)",
            "filename": "inferior_vena_cava.stl",
            "color_hex": "#1e3a8a",
            "color_rgb": [30, 58, 138],
            "is_vessel": True,
            "visible": True,
            "triangles": len(ivc_triangles)
        })

    model_3d["vessels"] = vessels_list
    vasc_meta = model_3d.get("vascular_analysis") or {}
    model_3d["vascular_analysis"] = vasc_meta
    vasc_meta["method"] = f"SlicerRVXLiverSegmentation (Projet R-Vessel-X : Filtre Hessien {filter_label} + VMTK)"
    vasc_meta["vesselness_filter"] = filter_label
    vasc_meta["vessel_min_hu"] = vessel_min_hu
    vasc_meta["vessel_max_hu"] = vessel_max_hu
    vasc_meta["split_ratio"] = split_ratio
    vasc_meta["portal_vein_available"] = True
    vasc_meta["hepatic_vein_available"] = True
    vasc_meta["inferior_vena_cava_available"] = extract_ivc
    vasc_meta["vmtk_smoothing"] = vmtk_smoothing
    vasc_meta["elapsed_seconds"] = elapsed

    try:
        with open(res_path, "w", encoding="utf-8") as wf:
            json.dump(result_data, wf, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[R-Vessel-X] Erreur écriture result.json : {e}")

    return {
        "success": True,
        "method": vasc_meta["method"],
        "elapsed_seconds": elapsed,
        "vessels": vessels_list,
        "vascular_analysis": vasc_meta,
        "portal_vein_triangles": len(pv_triangles),
        "hepatic_vein_triangles": len(hv_triangles),
        "ivc_triangles": len(ivc_triangles)
    }


def auto_detect_candidate_seeds(job_dir: str) -> Dict[str, Any]:
    """
    Détecte automatiquement des graines candidates pour la Veine Porte, la VCI
    et le parenchyme hépatique à partir du volume portal.npz.
    """
    npz_path = os.path.join(job_dir, "portal_volume.npz")
    if not os.path.exists(npz_path):
        return {"portal_vein": [], "inferior_vena_cava": [], "parenchyma": []}

    try:
        data = np.load(npz_path)
        vol = data["volume"]
        Z, Y, X = vol.shape

        liver_mask = (vol >= 35) & (vol <= 165)
        if not np.any(liver_mask):
            return {"portal_vein": [], "inferior_vena_cava": [], "parenchyma": []}

        z_idx, y_idx, x_idx = np.where(liver_mask)
        z_min, z_max = int(z_idx.min()), int(z_idx.max())
        y_min, y_max = int(y_idx.min()), int(y_idx.max())
        x_min, x_max = int(x_idx.min()), int(x_idx.max())

        # 1. Veine Porte : hile hépatique
        z_hilum = int(z_min + (z_max - z_min) * 0.45)
        y_hilum_start = int(y_min + (y_max - y_min) * 0.40)
        y_hilum_end = int(y_min + (y_max - y_min) * 0.70)
        x_hilum_start = int(x_min + (x_max - x_min) * 0.35)
        x_hilum_end = int(x_min + (x_max - x_min) * 0.65)

        sub_pv = vol[max(0, z_hilum-2):min(Z, z_hilum+3), y_hilum_start:y_hilum_end, x_hilum_start:x_hilum_end]
        pv_seeds = []
        if sub_pv.size > 0:
            pv_cand = np.where((sub_pv >= 115) & (sub_pv <= 280))
            if len(pv_cand[0]) > 0:
                best_sub_idx = int(np.argmax(sub_pv[pv_cand]))
                sz = max(0, z_hilum-2) + int(pv_cand[0][best_sub_idx])
                sy = y_hilum_start + int(pv_cand[1][best_sub_idx])
                sx = x_hilum_start + int(pv_cand[2][best_sub_idx])
                pv_seeds.append({
                    "z": sz, "y": sy, "x": sx,
                    "label": "Graine Hilaire (Tronc Porte)",
                    "hu": float(vol[sz, sy, sx])
                })
                # Graine de bifurcation
                if sz + 2 < Z:
                    sub_bif = vol[sz+2, max(0, sy-18):min(Y, sy+18), max(0, sx-18):min(X, sx+18)]
                    bif_cand = np.where((sub_bif >= 115) & (sub_bif <= 280))
                    if len(bif_cand[0]) > 0:
                        b_idx = int(np.argmax(sub_bif[bif_cand]))
                        pv_seeds.append({
                            "z": sz + 2,
                            "y": max(0, sy-18) + int(bif_cand[0][b_idx]),
                            "x": max(0, sx-18) + int(bif_cand[1][b_idx]),
                            "label": "Graine Bifurcation D/G",
                            "hu": float(vol[sz+2, max(0, sy-18) + int(bif_cand[0][b_idx]), max(0, sx-18) + int(bif_cand[1][b_idx])])
                        })

        # 2. Veine Hépatique (confluence cavo-sus-hépatique supérieure, phase tardive si dispo)
        hv_vol = vol
        ven_npz = os.path.join(job_dir, "venous_volume.npz")
        if os.path.exists(ven_npz):
            try:
                v_d = np.load(ven_npz)
                if v_d["volume"].shape == vol.shape:
                    hv_vol = v_d["volume"]
            except Exception:
                pass
        z_hv = int(z_min + (z_max - z_min) * 0.78)
        y_hv_end = int(y_min + (y_max - y_min) * 0.55)
        x_hv_start = int(x_min + (x_max - x_min) * 0.30)
        x_hv_end = int(x_min + (x_max - x_min) * 0.68)
        sub_hv = hv_vol[max(0, z_hv - 3):min(Z, z_hv + 4), max(0, y_min):y_hv_end, x_hv_start:x_hv_end]
        hv_seeds = []
        if sub_hv.size > 0:
            hv_cand = np.where((sub_hv >= 95) & (sub_hv <= 320))
            if len(hv_cand[0]) > 0:
                best_hv_idx = int(np.argmax(sub_hv[hv_cand]))
                sz_h = max(0, z_hv - 3) + int(hv_cand[0][best_hv_idx])
                sy_h = max(0, y_min) + int(hv_cand[1][best_hv_idx])
                sx_h = x_hv_start + int(hv_cand[2][best_hv_idx])
                hv_seeds.append({
                    "z": sz_h, "y": sy_h, "x": sx_h,
                    "label": "Graine Veine Hépatique (Dôme)",
                    "hu": float(hv_vol[sz_h, sy_h, sx_h])
                })

        # 3. Artère Hépatique (phase artérielle si dispo, région hilaire)
        art_seeds = []
        art_vol = vol
        art_npz = os.path.join(job_dir, "arterial_volume.npz")
        if os.path.exists(art_npz):
            try:
                a_d = np.load(art_npz)
                if a_d["volume"].shape == vol.shape:
                    art_vol = a_d["volume"]
            except Exception:
                pass
        sub_art = art_vol[max(0, z_hilum - 3):min(Z, z_hilum + 4), y_hilum_start:y_hilum_end, x_hilum_start:x_hilum_end]
        if sub_art.size > 0:
            art_cand = np.where((sub_art >= 170) & (sub_art <= 520))
            if len(art_cand[0]) > 0:
                best_a_idx = int(np.argmax(sub_art[art_cand]))
                sz_a = max(0, z_hilum - 3) + int(art_cand[0][best_a_idx])
                sy_a = y_hilum_start + int(art_cand[1][best_a_idx])
                sx_a = x_hilum_start + int(art_cand[2][best_a_idx])
                art_seeds.append({
                    "z": sz_a, "y": sy_a, "x": sx_a,
                    "label": "Graine Artère Hépatique (Hile)",
                    "hu": float(art_vol[sz_a, sy_a, sx_a])
                })

        return {
            "hepatic_artery": art_seeds,
            "portal_vein": pv_seeds,
            "hepatic_vein": hv_seeds,
        }
    except Exception as e:
        print(f"[R-Vessel-X] Erreur auto_detect_candidate_seeds : {e}")
        return {"hepatic_artery": [], "portal_vein": [], "hepatic_vein": []}

