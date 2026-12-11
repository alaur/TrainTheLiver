#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
slicer_paths.py
---------------
Détection centralisée et robuste de l'installation de 3D Slicer sur macOS / Linux / Windows.

Gère les noms de bundle versionnés (ex. "3D Slicer 5.13.0 2026-11-09.app", "Slicer-5.8.0.app",
"Slicer.app"), la variable d'environnement SLICER_PATH, et choisit la version la plus récente
si plusieurs installations coexistent.
"""

import glob
import os
import re
import sys
from typing import List, Optional


def _version_key(path: str):
    """Clé de tri : (version numérique, date de modification) pour préférer la plus récente."""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", os.path.basename(path.split(".app")[0]))
    ver = tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0.0
    return (ver, mtime)


def _candidate_app_bundles() -> List[str]:
    roots = ["/Applications", os.path.expanduser("~/Applications")]
    bundles = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for pattern in ("*Slicer*.app", "*slicer*.app"):
            bundles.extend(glob.glob(os.path.join(root, pattern)))
    # Dédoublonnage en conservant l'ordre
    seen, unique = set(), []
    for b in bundles:
        if b not in seen:
            seen.add(b)
            unique.append(b)
    return sorted(unique, key=_version_key, reverse=True)


def detect_slicer_executable() -> Optional[str]:
    """Retourne le chemin de l'exécutable Slicer, ou None s'il est introuvable."""
    custom = os.environ.get("SLICER_PATH")
    if custom:
        if os.path.isfile(custom):
            return custom
        # SLICER_PATH peut pointer vers le bundle .app
        exe = os.path.join(custom, "Contents", "MacOS", "Slicer")
        if os.path.isfile(exe):
            return exe

    if sys.platform == "darwin":
        for bundle in _candidate_app_bundles():
            exe = os.path.join(bundle, "Contents", "MacOS", "Slicer")
            if os.path.isfile(exe):
                return exe
    else:
        patterns = [
            os.path.expanduser("~/Slicer*/Slicer"),
            "/opt/Slicer*/Slicer",
            "/usr/local/Slicer*/Slicer",
            r"C:\Program Files\Slicer*\Slicer.exe",
            os.path.expanduser(r"~\AppData\Local\slicer.org\Slicer*\Slicer.exe"),
        ]
        hits = []
        for p in patterns:
            hits.extend(glob.glob(p))
        hits = sorted(hits, key=_version_key, reverse=True)
        if hits:
            return hits[0]
    return None


def detect_slicer_app_bundle() -> Optional[str]:
    """Retourne le dossier .app (macOS) contenant Slicer, ou None."""
    exe = detect_slicer_executable()
    if exe and ".app" in exe:
        return exe.split(".app")[0] + ".app"
    return None


def detect_slicer_contents_dir() -> Optional[str]:
    bundle = detect_slicer_app_bundle()
    return os.path.join(bundle, "Contents") if bundle else None


def detect_slicer_site_packages() -> Optional[str]:
    """Retourne le dossier site-packages Python embarqué dans Slicer (python3.x)."""
    contents = detect_slicer_contents_dir()
    if not contents:
        return None
    hits = sorted(glob.glob(os.path.join(contents, "lib", "Python", "lib", "python3*", "site-packages")))
    return hits[-1] if hits else None


def detect_slicer_info_plist() -> Optional[str]:
    contents = detect_slicer_contents_dir()
    if contents:
        p = os.path.join(contents, "Info.plist")
        if os.path.isfile(p):
            return p
    return None


if __name__ == "__main__":
    print("Exécutable :", detect_slicer_executable())
    print("Bundle     :", detect_slicer_app_bundle())
    print("Site-pkgs  :", detect_slicer_site_packages())
