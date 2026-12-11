#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stl_postprocess.py
------------------
Post-traitement géométrique 3D local des maillages STL (via VTK embarqué dans 3D Slicer) :
1. Nettoyage topologique (fusion de sommets dupliqués, suppression des triangles dégénérés).
2. Suppression des micro-îlots flottants (bruit isolé) tout en préservant les branches distales.
3. Lissage Taubin sans rétrécissement (vtkWindowedSincPolyDataFilter) pour supprimer l'effet escalier.
4. Décimation quadratique adaptative (vtkQuadricDecimation) pour alléger les STL > 2-3 Mo
   pour le rendu Three.js tout en préservant les vaisseaux fins.
5. Recalcul de normales cohérentes (vtkPolyDataNormals) pour un éclairage 3D propre.
"""

import os
from typing import Callable, Dict, Optional

import vtk


def _filter_small_islands(polydata: vtk.vtkPolyData, min_cells: int = 25, min_ratio: float = 0.005) -> vtk.vtkPolyData:
    """Supprime les micro-îlots flottants sans éliminer les branches vasculaires distales."""
    total_cells = polydata.GetNumberOfCells()
    if total_cells <= min_cells:
        return polydata

    conn = vtk.vtkPolyDataConnectivityFilter()
    conn.SetInputData(polydata)
    conn.SetExtractionModeToAllRegions()
    conn.ColorRegionsOn()
    conn.Update()

    n_regions = conn.GetNumberOfExtractedRegions()
    if n_regions <= 1:
        return polydata

    region_sizes = conn.GetRegionSizes()
    max_size = max((region_sizes.GetValue(i) for i in range(n_regions)), default=0)
    threshold = max(min_cells, int(max_size * min_ratio)) if max_size > 200 else min_cells

    keep_ids = [i for i in range(n_regions) if region_sizes.GetValue(i) >= threshold]
    if not keep_ids or len(keep_ids) == n_regions:
        return polydata

    spec = vtk.vtkPolyDataConnectivityFilter()
    spec.SetInputData(polydata)
    spec.SetExtractionModeToSpecifiedRegions()
    for rid in keep_ids:
        spec.AddSpecifiedRegion(rid)
    spec.Update()

    cleaned = vtk.vtkCleanPolyData()
    cleaned.SetInputConnection(spec.GetOutputPort())
    cleaned.Update()
    return cleaned.GetOutput()


def postprocess_vtk_polydata(
    polydata: vtk.vtkPolyData,
    is_vessel: bool = True,
    vmtk_smoothing: bool = True,
    target_max_tris: Optional[int] = None,
) -> vtk.vtkPolyData:
    """
    Applique le pipeline de post-traitement géométrique 3D sur un vtkPolyData en mémoire :
    Nettoyage -> Suppression micro-îlots -> Lissage Taubin -> Décimation quadratique adaptative -> Normales.
    """
    if polydata is None or polydata.GetNumberOfCells() == 0:
        return polydata

    # 1. Nettoyage initial (sommets dupliqués / triangles dégénérés)
    clean1 = vtk.vtkCleanPolyData()
    clean1.SetInputData(polydata)
    clean1.ConvertLinesToPointsOff()
    clean1.ConvertPolysToLinesOff()
    clean1.ConvertStripsToPolysOff()
    clean1.Update()

    tri_in = vtk.vtkTriangleFilter()
    tri_in.SetInputConnection(clean1.GetOutputPort())
    tri_in.PassLinesOff()
    tri_in.PassVertsOff()
    tri_in.Update()

    # 2. Suppression des micro-îlots flottants
    cur = _filter_small_islands(
        tri_in.GetOutput(),
        min_cells=20 if is_vessel else 40,
        min_ratio=0.003 if is_vessel else 0.01,
    )
    if cur.GetNumberOfCells() == 0:
        cur = tri_in.GetOutput()

    # 3. Lissage Taubin sans rétrécissement (WindowedSinc)
    smoother = vtk.vtkWindowedSincPolyDataFilter()
    smoother.SetInputData(cur)
    if is_vessel:
        smoother.SetNumberOfIterations(20 if vmtk_smoothing else 12)
        smoother.SetPassBand(0.06 if vmtk_smoothing else 0.12)
    else:
        smoother.SetNumberOfIterations(16 if vmtk_smoothing else 10)
        smoother.SetPassBand(0.08 if vmtk_smoothing else 0.15)
    smoother.FeatureEdgeSmoothingOff()
    smoother.BoundarySmoothingOff()
    smoother.NonManifoldSmoothingOn()
    smoother.NormalizeCoordinatesOn()
    smoother.Update()
    cur = smoother.GetOutput()

    # 4. Décimation quadratique adaptative (préserve les tubes fins sans blocage topologique)
    n_tris = cur.GetNumberOfCells()
    max_tris = target_max_tris if target_max_tris is not None else (45000 if is_vessel else 35000)
    reduction = 0.0
    if n_tris > max_tris:
        reduction = min(0.85, max(0.20, 1.0 - (float(max_tris) / float(n_tris))))
    elif n_tris > 12000:
        reduction = 0.35 if is_vessel else 0.40
    elif n_tris > 4500:
        reduction = 0.20

    if reduction > 0.05:
        decim = vtk.vtkQuadricDecimation()
        decim.SetInputData(cur)
        decim.SetTargetReduction(reduction)
        if hasattr(decim, "VolumePreservationOn"):
            decim.VolumePreservationOn()
        decim.Update()
        decim_out = decim.GetOutput()
        if decim_out is not None and decim_out.GetNumberOfCells() > 100:
            cur = decim_out

    # 5. Normales cohérentes + triangulation finale
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(cur)
    normals.ConsistencyOn()
    normals.SplittingOff()
    normals.AutoOrientNormalsOn()
    normals.ComputePointNormalsOn()
    normals.ComputeCellNormalsOff()
    normals.Update()

    clean2 = vtk.vtkCleanPolyData()
    clean2.SetInputConnection(normals.GetOutputPort())
    clean2.Update()

    tri_out = vtk.vtkTriangleFilter()
    tri_out.SetInputConnection(clean2.GetOutputPort())
    tri_out.PassLinesOff()
    tri_out.PassVertsOff()
    tri_out.Update()

    return tri_out.GetOutput()


def postprocess_stl_file(
    stl_path: str,
    is_vessel: bool = True,
    vmtk_smoothing: bool = True,
    target_max_tris: Optional[int] = None,
) -> Optional[Dict[str, int]]:
    """Lit un fichier STL, applique le post-traitement VTK et réécrit en STL binaire."""
    if not os.path.exists(stl_path) or os.path.getsize(stl_path) < 100:
        return None

    before_bytes = os.path.getsize(stl_path)
    reader = vtk.vtkSTLReader()
    reader.SetFileName(stl_path)
    reader.Update()
    poly = reader.GetOutput()
    if poly is None or poly.GetNumberOfCells() == 0:
        return None

    before_tris = poly.GetNumberOfCells()
    processed = postprocess_vtk_polydata(
        poly,
        is_vessel=is_vessel,
        vmtk_smoothing=vmtk_smoothing,
        target_max_tris=target_max_tris,
    )
    if processed is None or processed.GetNumberOfCells() == 0:
        return None

    tmp_path = stl_path + ".tmp.stl"
    writer = vtk.vtkSTLWriter()
    writer.SetFileName(tmp_path)
    writer.SetInputData(processed)
    writer.SetFileTypeToBinary()
    writer.Write()

    if os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 84:
        os.replace(tmp_path, stl_path)
        return {
            "before_bytes": before_bytes,
            "after_bytes": os.path.getsize(stl_path),
            "before_tris": before_tris,
            "after_tris": processed.GetNumberOfCells(),
        }
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
    return None


def postprocess_job_stls(
    output_dir: str,
    vmtk_smoothing: bool = True,
    only_organ_segments: bool = False,
    logger: Optional[Callable[[str], None]] = None,
) -> Dict[str, Dict[str, int]]:
    """
    Post-traite les fichiers STL d'un dossier job.
    Si `only_organ_segments=True`, ne traite que le foie et les segments de Couinaud
    (les vaisseaux/tumeurs étant déjà post-traités à l'export).
    """
    if not os.path.isdir(output_dir):
        return {}

    organ_prefixes = ("liver.stl", "liver_segment_", "spleen.stl")
    non_vessel_names = {"liver.stl", "liver_tumour.stl", "gallbladder.stl", "spleen.stl"}

    stats: Dict[str, Dict[str, int]] = {}
    total_before = 0
    total_after = 0

    for fname in sorted(os.listdir(output_dir)):
        fl = fname.lower()
        if not fl.endswith(".stl"):
            continue
        if only_organ_segments and not (fl == "liver.stl" or fl.startswith("liver_segment_") or fl == "spleen.stl"):
            continue

        is_vessel = not (fl in non_vessel_names or fl.startswith("liver_segment_"))
        max_tris = 32000 if fl.startswith("liver_segment_") else (40000 if fl == "liver.stl" else None)

        res = postprocess_stl_file(
            os.path.join(output_dir, fname),
            is_vessel=is_vessel,
            vmtk_smoothing=vmtk_smoothing,
            target_max_tris=max_tris,
        )
        if res:
            stats[fname] = res
            total_before += res["before_bytes"]
            total_after += res["after_bytes"]

    if logger and stats and total_before > 0:
        pct = 100.0 * (1.0 - (float(total_after) / float(total_before)))
        logger(
            f"Post-traitement géométrique 3D VTK ({len(stats)} STL) : "
            f"{total_before / (1024 * 1024):.2f} Mo -> {total_after / (1024 * 1024):.2f} Mo ({pct:+.1f}% réduction)."
        )

    return stats
