#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
slicer_mesh_bridge.py
---------------------
Pont Python vers l'API WebServer intégrée de 3D Slicer (SlicerWeb / port 2016)
pour convertir des masques NIfTI (`clean_*.nii.gz`) en maillages STL lissés
(Surface Nets / Flying Edges + Smoothing factor) dans le dossier de sortie HepaVol.
"""

import os
import urllib.request
from typing import Dict

SLICER_EXEC_URL = os.environ.get("SLICER_EXEC_URL", "http://localhost:2016/slicer/exec")


def export_masks_to_smoothed_stl_via_slicer(
    masks_dir: str,
    stl_output_dir: str,
    smoothing_factor: float = 0.45,
    decimation_factor: float = 0.2,
    slicer_exec_url: str = SLICER_EXEC_URL,
    timeout: int = 60,
) -> Dict[str, str]:
    """
    Envoie les masques NIfTI générés à l'instance 3D Slicer connectée (SlicerWeb),
    génère les surfaces 3D lissées et exporte les STL dans `stl_output_dir`.
    """
    os.makedirs(stl_output_dir, exist_ok=True)
    abs_masks_dir = os.path.abspath(masks_dir)
    abs_stl_dir = os.path.abspath(stl_output_dir)

    # Correspondance avec les noms de fichiers attendus par l'interface HepaVol
    structures = [
        ("clean_parenchyme.nii.gz", "liver.stl", [0.4, 0.4, 0.4]),
        ("clean_vci.nii.gz", "inferior_vena_cava.stl", [0.1, 0.3, 0.8]),
        ("clean_veines_sus_hepatiques.nii.gz", "hepatic_vein.stl", [0.2, 0.5, 1.0]),
        ("clean_rhv.nii.gz", "hepatic_vein_right.stl", [0.1, 0.6, 0.9]),
        ("clean_mhv.nii.gz", "hepatic_vein_middle.stl", [0.2, 0.8, 0.9]),
        ("clean_lhv.nii.gz", "hepatic_vein_left.stl", [0.4, 0.4, 1.0]),
        ("clean_veine_porte.nii.gz", "portal_vein.stl", [0.6, 0.2, 0.8]),
        ("clean_rpv.nii.gz", "portal_vein_right.stl", [0.7, 0.3, 0.9]),
        ("clean_lpv.nii.gz", "portal_vein_left.stl", [0.8, 0.2, 0.6]),
        ("clean_artere_hepatique.nii.gz", "hepatic_artery.stl", [0.9, 0.1, 0.1]),
    ]

    slicer_python_code = f"""
import os
import slicer
import vtk

slicer.mrmlScene.Clear(0)
segNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "HepaVol_Vessels")
segNode.CreateDefaultDisplayNodes()

segmentation = segNode.GetSegmentation()
segmentation.SetConversionParameter("Smoothing factor", "{float(smoothing_factor)}")
segmentation.SetConversionParameter("Decimation factor", "{float(decimation_factor)}")

structures = {structures!r}
masks_dir = r"{abs_masks_dir}"
stl_dir = r"{abs_stl_dir}"

for nii_name, stl_name, color in structures:
    nii_path = os.path.join(masks_dir, nii_name)
    if not os.path.exists(nii_path):
        continue

    labelmapNode = slicer.util.loadLabelVolume(nii_path)
    if not labelmapNode:
        continue

    slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(labelmapNode, segNode)
    segmentId = segmentation.GetNthSegmentID(segmentation.GetNumberOfSegments() - 1)
    segment = segmentation.GetSegment(segmentId)
    segment.SetName(stl_name.replace(".stl", ""))
    segment.SetColor(*color)
    slicer.mrmlScene.RemoveNode(labelmapNode)

segNode.CreateClosedSurfaceRepresentation()

segmentIds = vtk.vtkStringArray()
segmentation.GetSegmentIDs(segmentIds)
slicer.modules.segmentations.logic().ExportSegmentsClosedSurfaceRepresentationToFiles(
    stl_dir, segNode, segmentIds, "STL", True, 1.0, False
)
"""

    payload = slicer_python_code.encode("utf-8")
    req = urllib.request.Request(
        slicer_exec_url,
        data=payload,
        headers={"Content-Type": "text/plain"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Erreur SlicerWeb ({resp.status})")

    return {
        stl_name.replace(".stl", ""): os.path.join(abs_stl_dir, stl_name)
        for _, stl_name, _ in structures
        if os.path.exists(os.path.join(abs_stl_dir, stl_name))
    }
