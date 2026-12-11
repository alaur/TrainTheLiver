# HepaVol — Plateforme de Volumétrie Hépatique & Planification Chirurgicale 3D

**HepaVol** est une application web locale (FastAPI + WebGL + 3D Slicer / MedMLX) dédiée à la volumétrie hépatique, à la segmentation des 8 segments de Couinaud (I–VIII), à la reconstruction vasculaire triphasique (Artère Hépatique, Veine Porte, Veines Sus-Hépatiques), à la modélisation tumorale 3D et à la simulation d'hépatectomies.

---

## 1. Prérequis & Installation

### Environnement requis (macOS)
- **macOS** (optimisé pour Apple Silicon M1/M2/M3 avec accélération GPU Metal via **MLX / MedMLX**).
- **Python 3.10+** (`python3`).
- **3D Slicer** (installé dans `/Applications/`, avec l'extension **TotalSegmentator**).

### Installation des dépendances Python
```bash
cd /Volumes/<tondossier>/TrainMyLiver
pip3 install -r requirements.txt
```

### Téléchargement des modèles (obligatoire)
Cette distribution **ne contient pas les poids des modèles** (~850 Mo) : ils sont à
télécharger séparément dans le dossier `models/`. Consultez **`models/README.md`** pour
le détail, ou en résumé :

| Modèle | Poids à placer dans | Source |
|---|---|---|
| OpenPVHV (nnU-Net v2) | `models/openpvhv/.../fold_all/checkpoint_final.pth` (~235 Mo) | Zenodo DOI 10.5281/zenodo.23619753 |
| TotalSegmentator MLX | `models/mlx/totalsegmentator_mlx/fold_0/checkpoint_final/weights.safetensors` (~119 Mo) | Hugging Face `MedMLX/totalsegmentator-mlx` |
| MedSAM2 CT Lesion MLX | `models/mlx/medsam2_ct_lesion_mlx/MedSAM2_CTLesion.safetensors` (~149 Mo) | Hugging Face collection MedMLX |
| OpenPVHV / Couinaud / Vaisseaux MLX | `models/mlx/*_mlx/.../weights.safetensors` (~117 Mo chacun) | Conversion auto (`POST /api/mlx/auto-convert`) ou HF MedMLX |
| MedSAM2 PyTorch (optionnel) | `models/medsam2/MedSAM2_latest.pt` | Hugging Face `wanglab/MedSAM2` |

Installation rapide :
```bash
pip3 install huggingface_hub   # déjà dans requirements.txt
python3 - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download("MedMLX/totalsegmentator-mlx", local_dir="models/mlx/totalsegmentator_mlx")
snapshot_download("MedMLX/medsam2-ct-lesion-mlx", local_dir="models/mlx/medsam2_ct_lesion_mlx")
PY
# Poids OpenPVHV nnU-Net depuis Zenodo (DOI 10.5281/zenodo.23619753) :
# placer checkpoint_final.pth dans
# models/openpvhv/Dataset950_HVM_PVHV/nnUNetTrainer__nnUNetPlansScratch__3d_fullres/fold_all/
# puis lancer la conversion MLX depuis l'onglet ⚙️ Système & 3D Slicer (bouton auto-convert)
```
Vérifiez ensuite l'état des modèles via `GET /api/mlx/status` ou l'onglet **⚙️ Système & 3D Slicer**.

---

## 2. Lancement du logiciel

### Méthode recommandée (double-clic ou Terminal)
Double-cliquez sur **`Lancer_Volumetrie.command`** (ou lancez-le dans le Terminal) :
```bash
./Lancer_Volumetrie.command
```
Ce script :
1. Vérifie l'environnement Python et les dépendances (`fastapi`, `uvicorn`, `jinja2`, `PIL`, `python-multipart`).
2. Détecte automatiquement l'exécutable **3D Slicer** via `slicer_paths.py`.
3. Libère le port `8000` si nécessaire et démarre le serveur FastAPI (`app.py`).
4. Ouvre automatiquement votre navigateur sur **`http://localhost:8000`**.
5. Enregistre en temps réel toute la console serveur dans **`server_console.log`** (avec rotation automatique au-delà de 5 Mo).

### Lancement manuel alternatif
```bash
python3 app.py 8000
```

---

## 3. Guide pas à pas (Workflow Clinique)

À l'ouverture du logiciel, l'interface reste sur l'onglet **`📂 1. Sélection DICOM`** jusqu'à ce que vous lanciez explicitement l'analyse.

---

### Étape 1 — `📂 1. Sélection DICOM` (Volumétrie uniquement)

1. **Choisissez le mode d'importation** :
   - **3 Dossiers Séparés (Recommandé)** : déposez ou sélectionnez respectivement les dossiers **Phase Artérielle** (optionnel), **Phase Portale** (requis pour la volumétrie) et **Phase Tardive** (optionnel).
   - **Dossier Unique** : si toutes les séries sont regroupées dans un même dossier DICOM.
2. **Renseignements cliniques (optionnel)** : saisissez le poids, la taille et le sexe du patient pour le calcul du **SLV** (*Standard Liver Volume*) et du ratio **FLR/SLV**.
3. **Lancez l'étude volumétrique** :
   - Cliquez sur **`⚡ Démarrer la Volumétrie Hépatique`**.
   - Une barre de progression et les logs en direct s'affichent (un délai de sécurité de 90 s surveille le démarrage de 3D Slicer, et le bouton **`⏹ Interrompre`** permet d'annuler à tout moment).
   - **Note** : à l'étape 1, le logiciel calcule **uniquement la volumétrie** (foie total, segments de Couinaud I–VIII et rate), sans reconstruction vasculaire automatique pour éviter tout chevauchement.

---

### Étape 2 — `📊 2. Résultats & Volumétrie 3D`

Une fois l'analyse terminée, cet onglet présente :
- Les volumes hépatiques globaux, spléniques et par **segment de Couinaud (I à VIII)**.
- La visualisation 3D interactive du parenchyme et des segments.
- L'aperçu et l'export du **rapport clinique PDF**.

---

### Étape 3 — `🩻 3. Reconstructions MPR & MIP`

Permet d'inspecter le scanner en reconstructions multi-planaires (**Axial**, **Coronal**, **Sagittal**) avec projection **MIP** et bascule entre les phases **Artérielle**, **Portale** et **Tardive**.

---

### Étape 4 — `🫀 4. Vaisseaux & Veines 3D` (Studio de reconstruction)

Cet onglet s'ouvre sans vaisseau pré-reconstruit afin que vous puissiez bâtir progressivement la tumeur et les axes vasculaires en toute maîtrise.

Il est divisé en deux colonnes synchronisées :
- **À gauche (`✂️ 1. Coupe CT, Lasso Tumoral & Graines`)** : outils de délinéation et de retouche sur les coupes scanner.
- **À droite (`🔬 Visualiseur 3D Haute Résolution`)** : rendu 3D WebGL interactif et outils d'édition directe en 3D.

#### A. Navigation et confort sur la coupe CT / MPR / MIP
- **Plans MPR** : basculez entre **`Axial`**, **`Coronal`** et **`Sagittal`**.
- **Projection MIP** : réglez l'épaisseur MIP (`0 mm` coupe fine jusqu'au MIP épais).
- **Phase d'injection** : choisissez **`Phase Artérielle`**, **`Phase Portale`** ou **`Phase Tardive`**.
- **Défilement des coupes** :
  - Utilisez le curseur, les boutons `◀` / `▶`, ou **les flèches du clavier** :
    - `↑` ou `→` : coupe suivante (`+1`)
    - `↓` ou `←` : coupe précédente (`-1`)
    - `Shift` + flèche : saut de `±5` coupes
- **Zoom & Déplacement** : zoom jusqu'à `600%`, bouton `✋ Déplacer` et pavé directionnel.
- **Plein écran MPR/MIP** : cliquez sur **`⛶ Plein Écran MPR/MIP`** (`Échap` pour quitter).
- **Superposition 3D sur la coupe (`👁️ Superposer 3D`)** : cochée par défaut, elle affiche directement par-dessus le scanner la surface colorée remplie et le contour de la tumeur (orange) et des vaisseaux (Veine Porte violet, VSH bleu, Artère rouge) pour vérifier et retoucher au pixel près.

#### B. Reconstruire la tumeur
Deux méthodes complémentaires sont disponibles :
1. **`✂️ Lasso Tumoral (3D)` (Multi-coupes — Recommandé)** :
   - Tracez le contour de la tumeur sur **1 à 4+ coupes** (par ex. pôle supérieur, deux coupes intermédiaires, pôle inférieur).
   - Le compteur affiche le nombre de coupes entourées (`N coupe(s) entourée(s)`).
   - Cliquez sur **`✂️ Reconstruire Tumeur 3D & Soustraire des Vaisseaux`** : le volume est interpolé entre vos contours, lissé sans marches d'escalier et automatiquement soustrait des vaisseaux.
2. **`🎯 Détourer 1-Clic (MedSAM2)`** :
   - Sélectionnez la phase où la lésion est la plus nette, puis cliquez une fois au centre de la tumeur (propagation 3D accélérée via MedSAM2-MLX).

#### C. Reconstruire et colorer les vaisseaux (`🔴 Artère`, `🟣 Veine Porte`, `🔵 VSH`)
1. Cliquez sur l'axe souhaité : **`🔴 Artère`** (bascule en phase artérielle), **`🟣 Veine Porte`** (phase portale) ou **`🔵 VSH`** (phase tardive).
2. Choisissez votre mode de saisie :
   - **`📍 Graine (Auto)`** : cliquez sur le vaisseau dans n'importe quel plan (**Axial**, **Coronal** ou **Sagittal**) pour poser 1 ou plusieurs graines, puis cliquez sur **`⚡ Reconstruire depuis les Graines`**.
   - **`🖌️ Pinceau (Colorer)`** : peignez directement le vaisseau sur une ou plusieurs coupes CT ou projections MIP, puis cliquez sur **`✅ Valider Dessin & Afficher en 3D`**. *(Seule la zone peinte change de couleur, sans propagation aux autres structures de mêmes UH.)*
   - **`✏️ Contour (Polygone)`** : entourez une zone manuellement (double-clic pour fermer), puis cliquez sur **`✅ Valider Dessin & Afficher en 3D`**.

#### D. Corriger avec l'outil Gomme (`🧹 Gomme (Retirer)`)
1. Sélectionnez d'abord la structure cible dans **`Outil actif sur la coupe CT :`** :
   - **`🔴 Artère`**, **`🟣 Veine Porte`**, **`🔵 VSH`**, ou **`🟠 Tumeur(s)`** (pour ne retirer que la figure jaune/orange de la tumeur).
2. Activez **`🧹 Gomme (Retirer)`** et ajustez le diamètre avec le curseur **`Taille pinceau`**.
3. Un **cercle vert** apparaît sur l'image scanner : passez simplement sur la zone mal saisie et relâchez le clic gauche — **l'effacement en 3D et sur la superposition 2D est immédiat**.
4. Pour tout réinitialiser, utilisez **`🗑️ Effacer Tumeur`** ou **`🗑️ Effacer Vaisseaux`** en haut du panneau.

#### E. Édition directe sur le Visualiseur 3D Haute Résolution (à droite)
- **`⛶ Plein Écran`** : passe tout le studio 3D en plein écran (`Échap` pour quitter).
- **`✂️ Ciseaux / Lasso 3D`** (mode *Premier plan seul* par défaut) : entourez une branche directement en 3D pour la supprimer ou la renommer vers une autre structure, avec **`↩️ Annuler 3D`**.
- **`🖌️ Pinceau 3D`** : tracez directement un tube vasculaire lisse dans la scène 3D.
- **`✅ Valider Reconstruction`** : fige définitivement l'état validé, recalcule les marges chirurgicales et enregistre la validation dans le dossier d'analyse.

---

### Étape 5 — `🎯 5. Lésions & Marges (Couinaud I–VIII)`

Affiche la répartition de la tumeur dans les segments de Couinaud et les distances minimales (marges R0) par rapport aux vaisseaux reconstruits.

---

### Étape 6 — `🔪 6. Hépatectomie`

Simule les résections hépatiques majeures (**`HD`**, **`HD+VHM`**, **`HG`**, **`HG+VHM`**, **`LG`**) avec calcul dynamique du **Foie Restant Futur (FLR)**, pourcentage du foie total, ratios sectoriels et synchronisation de la visibilité 3D (y compris de la Veine Hépatique Médiane `VHM`).

---

### Étape 7 — `🕒 7. Historique` & `⚙️ Système & 3D Slicer`

- **`🕒 7. Historique`** : permet de rouvrir n'importe quelle analyse passée ou d'ouvrir directement ses coupes MPR.
- **`⚙️ Système & 3D Slicer`** : diagnostic matériel, état des moteurs MLX/GPU et vérification des mises à jour de 3D Slicer.

---

## 4. Architecture des fichiers principaux

| Fichier / Dossier | Rôle |
|---|---|
| `Lancer_Volumetrie.command` | Lanceur macOS double-cliquable avec journalisation dans `server_console.log` |
| `app.py` | Serveur FastAPI, endpoints REST/SSE, gestion des jobs et superpositions MPR/MIP |
| `slicer_worker.py` | Pipeline 3D Slicer headless (DICOM, TotalSegmentator, segments Couinaud, export STL/NPZ) |
| `medsam2_engine.py` | Segmentation tumorale (MedSAM2-MLX, multi-coupes), reconstruction par graines, pinceau, gomme 3D |
| `mlx_engine.py` | Inférence Apple Silicon GPU Metal via MedMLX (`totalsegmentator-mlx`, `medsam2-mlx`, `nnunet-mlx`) |
| `openpvhv_engine.py` | Séparation PV/VSH, Ciseaux / Lasso 3D et réattribution de branches |
| `rvesselx_engine.py` | Filtres hessiens multi-échelles (Frangi/Sato) et extraction vasculaire |
| `dicom_auditor.py` | Audit DICOM et détection multiphasique |
| `templates/index.html` | Interface web complète |
| `static/js/app.js` | Logique front-end, interactions 2D/MPR/MIP, graines, pinceau, gomme et raccourcis clavier |
| `static/js/stl_viewer.js` | Moteur 3D WebGL haute résolution |
| `output/<job_id>/` | Dossiers des analyses (STL, volumes `.npz`, `result.json`, `execution.log`) |

---

## 5. Dépannage rapide

- **La page ne reflète pas une mise à jour** : rechargez sans cache avec **`Cmd + Shift + R`**.
- **Une modification serveur ne s'applique pas** : arrêtez le serveur dans le Terminal (`Ctrl + C`) et relancez `./Lancer_Volumetrie.command`.
- **Diagnostic d'erreur ou de blocage** :
  - Logs serveur : consultez `server_console.log` à la racine du projet.
  - Logs 3D Slicer d'une analyse : consultez `output/<job_id>/execution.log`.
