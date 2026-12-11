#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
subdivide_hepatic_trees.py
--------------------------
Subdivision anatomique automatique des masques Veines Sus-Hépatiques (VSH) et Veine Porte (VP)
en 5 sous-branches :
- RHV (VSH Droite)
- MHV (VSH Médiane)
- LHV (VSH Gauche)
- RPV (Branche Porte Droite)
- LPV (Branche Porte Gauche & Tronc)
"""

from typing import Dict, Optional
import numpy as np
from scipy.ndimage import binary_dilation, label, distance_transform_edt, center_of_mass


def subdivide_5_subbranches(
    vsh_mask: np.ndarray,
    vp_mask: np.ndarray,
    ivc_mask: np.ndarray
) -> Dict[str, np.ndarray]:
    """
    Subdivise les masques VSH et VP (en orientation canonique RAS : X=G/D, Y=P/A, Z=I/S) en 5 sous-branches :
    - RHV (VSH Droite)
    - MHV (VSH Médiane)
    - LHV (VSH Gauche)
    - RPV (Branche Porte Droite)
    - LPV (Branche Porte Gauche & Tronc)
    """
    vsh_mask = np.asarray(vsh_mask, dtype=bool)
    vp_mask = np.asarray(vp_mask, dtype=bool)
    ivc_mask = np.asarray(ivc_mask, dtype=bool)

    # Recadrage automatique sur la boîte englobante stricte (x16 plus rapide et évite toute surcharge RAM)
    union = vsh_mask | vp_mask | ivc_mask
    if not np.any(union):
        empty = np.zeros_like(vsh_mask, dtype=bool)
        return {"rhv": empty, "mhv": empty, "lhv": empty, "rpv": empty, "lpv": empty}

    xs, ys, zs = np.where(union)
    sx, sy, sz = vsh_mask.shape
    x0, x1 = max(0, int(xs.min()) - 6), min(sx, int(xs.max()) + 7)
    y0, y1 = max(0, int(ys.min()) - 6), min(sy, int(ys.max()) + 7)
    z0, z1 = max(0, int(zs.min()) - 6), min(sz, int(zs.max()) + 7)

    vsh_c = vsh_mask[x0:x1, y0:y1, z0:z1]
    vp_c = vp_mask[x0:x1, y0:y1, z0:z1]
    ivc_c = ivc_mask[x0:x1, y0:y1, z0:z1]

    # --- 1. SUBDIVISION DES VEINES SUS-HÉPATIQUES (RHV / MHV / LHV) ---
    ivc_inner = binary_dilation(ivc_c, iterations=2)
    ivc_outer = binary_dilation(ivc_c, iterations=5)
    ostia_ring = (ivc_outer & ~ivc_inner) & vsh_c

    labeled_ostia, n_ostia = label(ostia_ring)

    ostia_list = []
    for i in range(1, n_ostia + 1):
        comp = (labeled_ostia == i)
        if np.sum(comp) >= 5:
            cx, _cy, _cz = center_of_mass(comp)
            ostia_list.append((cx, comp))

    ostia_list.sort(key=lambda item: item[0])

    rhv_c = np.zeros_like(vsh_c, dtype=bool)
    mhv_c = np.zeros_like(vsh_c, dtype=bool)
    lhv_c = np.zeros_like(vsh_c, dtype=bool)
    x_grid_c = np.arange(vsh_c.shape[0])[:, None, None]

    if len(ostia_list) >= 3:
        seed_rhv = ostia_list[0][1]
        seed_lhv = ostia_list[-1][1]
        seed_mhv = np.zeros_like(vsh_c, dtype=bool)
        for _, comp in ostia_list[1:-1]:
            seed_mhv |= comp

        d_rhv = distance_transform_edt(~seed_rhv)
        d_mhv = distance_transform_edt(~seed_mhv)
        d_lhv = distance_transform_edt(~seed_lhv)

        rhv_c = vsh_c & (d_rhv <= d_mhv) & (d_rhv <= d_lhv)
        mhv_c = vsh_c & (d_mhv < d_rhv) & (d_mhv <= d_lhv)
        lhv_c = vsh_c & (d_lhv < d_rhv) & (d_lhv < d_mhv)

    elif len(ostia_list) == 2:
        seed_rhv = ostia_list[0][1]
        seed_left_common = ostia_list[1][1]

        d_rhv = distance_transform_edt(~seed_rhv)
        d_lc = distance_transform_edt(~seed_left_common)

        rhv_c = vsh_c & (d_rhv <= d_lc)
        left_tree = vsh_c & (d_lc < d_rhv)

        x_coords = np.where(left_tree)[0]
        if len(x_coords) > 0:
            x_median = np.percentile(x_coords, 45)
            mhv_c = left_tree & (x_grid_c <= x_median)
            lhv_c = left_tree & (x_grid_c > x_median)
    elif np.any(vsh_c):
        x_coords = np.where(vsh_c)[0]
        x33, x66 = np.percentile(x_coords, [38, 72])
        rhv_c = vsh_c & (x_grid_c <= x33)
        mhv_c = vsh_c & (x_grid_c > x33) & (x_grid_c <= x66)
        lhv_c = vsh_c & (x_grid_c > x66)

    # --- 2. SUBDIVISION DE LA VEINE PORTE (RPV vs LPV + TRONC) ---
    z_indices = np.where(np.any(vp_c, axis=(0, 1)))[0]
    bifurcation_z = None
    seed_rpv_2d = None
    seed_lpv_2d = None

    if len(z_indices) > 0:
        for z in range(int(z_indices[0]), int(z_indices[-1])):
            slice_2d = vp_c[:, :, z]
            labeled_2d, n_2d = label(slice_2d)
            valid_branches = [
                (i, center_of_mass(labeled_2d == i)[0])
                for i in range(1, n_2d + 1)
                if np.sum(labeled_2d == i) > 15
            ]
            if len(valid_branches) >= 2:
                valid_branches.sort(key=lambda b: b[1])
                if (valid_branches[-1][1] - valid_branches[0][1]) > 15:
                    bifurcation_z = z
                    seed_rpv_2d = (labeled_2d == valid_branches[0][0])
                    seed_lpv_2d = (labeled_2d == valid_branches[-1][0])
                    break

    rpv_c = np.zeros_like(vp_c, dtype=bool)
    lpv_c = np.zeros_like(vp_c, dtype=bool)

    if bifurcation_z is not None and seed_rpv_2d is not None and seed_lpv_2d is not None:
        seed_rpv = np.zeros_like(vp_c, dtype=bool)
        seed_lpv = np.zeros_like(vp_c, dtype=bool)
        seed_rpv[:, :, bifurcation_z] = seed_rpv_2d
        seed_lpv[:, :, bifurcation_z] = seed_lpv_2d

        trunk_mask = vp_c.copy()
        trunk_mask[:, :, bifurcation_z:] = False

        upper_vp = vp_c.copy()
        upper_vp[:, :, :bifurcation_z] = False

        d_rpv = distance_transform_edt(~seed_rpv)
        d_lpv = distance_transform_edt(~seed_lpv)

        rpv_c = upper_vp & (d_rpv <= d_lpv)
        lpv_c = trunk_mask | (upper_vp & (d_lpv < d_rpv))
    else:
        x_coords = np.where(vp_c)[0]
        if len(x_coords) > 0:
            x_split = np.median(x_coords)
            rpv_c = vp_c & (x_grid_c <= x_split)
            lpv_c = vp_c & (x_grid_c > x_split)

    def _uncrop(crop_m: np.ndarray) -> np.ndarray:
        full = np.zeros_like(vsh_mask, dtype=bool)
        full[x0:x1, y0:y1, z0:z1] = crop_m
        return full

    return {
        "rhv": _uncrop(rhv_c),
        "mhv": _uncrop(mhv_c),
        "lhv": _uncrop(lhv_c),
        "rpv": _uncrop(rpv_c),
        "lpv": _uncrop(lpv_c)
    }


def subdivide_5_subbranches_slicer_zyx(
    vsh_mask_zyx: np.ndarray,
    vp_mask_zyx: np.ndarray,
    ivc_mask_zyx: np.ndarray,
    x_step_ras: float = 1.0,
    y_step_ras: float = 1.0,
    z_step_ras: float = 1.0
) -> Dict[str, np.ndarray]:
    """
    Adaptateur pour 3D Slicer (tableaux numpy [Z, Y, X]) :
    Convertit en orientation canonique (X, Y, Z) avec X croissant de Droite à Gauche (ou inversé si LPS),
    exécute `subdivide_5_subbranches`, puis reconvertit les 5 masques en [Z, Y, X].
    """
    def to_canon(arr_zyx: np.ndarray) -> np.ndarray:
        arr_xyz = np.transpose(np.asarray(arr_zyx, dtype=bool), (2, 1, 0))
        # En RAS standard : X croissant vers la Droite -> si x_step_ras > 0, flip X pour que X petit = Droite patient
        if x_step_ras > 0:
            arr_xyz = arr_xyz[::-1, :, :]
        if y_step_ras < 0:
            arr_xyz = arr_xyz[:, ::-1, :]
        if z_step_ras < 0:
            arr_xyz = arr_xyz[:, :, ::-1]
        return arr_xyz

    def from_canon(arr_xyz: np.ndarray) -> np.ndarray:
        out = arr_xyz
        if z_step_ras < 0:
            out = out[:, :, ::-1]
        if y_step_ras < 0:
            out = out[:, ::-1, :]
        if x_step_ras > 0:
            out = out[::-1, :, :]
        return np.transpose(out, (2, 1, 0))

    sub_xyz = subdivide_5_subbranches(
        to_canon(vsh_mask_zyx),
        to_canon(vp_mask_zyx),
        to_canon(ivc_mask_zyx)
    )
    return {k: from_canon(m) for k, m in sub_xyz.items()}
