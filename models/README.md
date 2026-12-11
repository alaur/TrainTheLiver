# Dossier `models/` — Poids des modèles à télécharger

Ce dossier ne contient **aucun poids de modèle** dans cette distribution : les fichiers
lourds (`*.pth`, `*.safetensors`, ~850 Mo au total) sont à télécharger séparément par
chaque utilisateur. Seuls les petits fichiers de configuration / métadonnées
(`dataset.json`, `plans.json`, `conversion.json`, `state.json`, licences) sont fournis,
car l'inférence nnU-Net / MLX en a besoin à côté des poids.

## Modèles attendus

| Modèle | Chemin attendu (depuis la racine du projet) | Fichier de poids | Taille | Source |
|---|---|---|---|---|
| OpenPVHV (nnU-Net v2, PyTorch) | `models/openpvhv/Dataset950_HVM_PVHV/nnUNetTrainer__nnUNetPlansScratch__3d_fullres/fold_all/checkpoint_final.pth` | `checkpoint_final.pth` | ~235 Mo | Zenodo DOI [10.5281/zenodo.23619753](https://doi.org/10.5281/zenodo.23619753) — GitHub [meimeimei1223/OpenPVHV](https://github.com/meimeimei1223/OpenPVHV) (Apache-2.0) ; dataset HVM DOI [10.5281/zenodo.17863696](https://doi.org/10.5281/zenodo.17863696) |
| OpenPVHV (MLX, Apple Silicon) | `models/mlx/openpvhv_mlx/fold_all/checkpoint_final/weights.safetensors` | `weights.safetensors` | ~117 Mo | Conversion locale via le bouton **auto-convert** de l'app (endpoint `POST /api/mlx/auto-convert`) à partir des poids nnU-Net ci-dessus, ou collection Hugging Face [MedMLX](https://huggingface.co/MedMLX) |
| TotalSegmentator (MLX) | `models/mlx/totalsegmentator_mlx/fold_0/checkpoint_final/weights.safetensors` | `weights.safetensors` | ~119 Mo | Hugging Face `MedMLX/totalsegmentator-mlx` |
| Segments de Couinaud (MLX) | `models/mlx/couinaud_segments_mlx/fold_0/checkpoint_final/weights.safetensors` | `weights.safetensors` | ~117 Mo | Collection Hugging Face [MedMLX](https://huggingface.co/MedMLX) + conversion locale `POST /api/mlx/auto-convert` |
| Vaisseaux hépatiques (MLX) | `models/mlx/liver_vessels_mlx/fold_0/checkpoint_final/weights.safetensors` | `weights.safetensors` | ~117 Mo | Collection Hugging Face [MedMLX](https://huggingface.co/MedMLX) + conversion locale `POST /api/mlx/auto-convert` |
| MedSAM2 CT Lesion (MLX) | `models/mlx/medsam2_ct_lesion_mlx/MedSAM2_CTLesion.safetensors` | `MedSAM2_CTLesion.safetensors` | ~149 Mo | Hugging Face collection [MedMLX](https://huggingface.co/MedMLX) (voir `medsam2_ct_lesion_mlx/README.md`, licence CC-BY-SA-4.0, modèle de base `wanglab/MedSAM2`) |
| MedSAM2 (PyTorch, optionnel) | `models/medsam2/MedSAM2_latest.pt` | `MedSAM2_latest.pt` | ~150 Mo | Hugging Face `wanglab/MedSAM2` (repli si le moteur MLX est indisponible) |

Les dossiers `models/gccn_livs/` et `models/livermask/` sont des variantes optionnelles
(3D-GCCN/LiVS et livermask) : leurs poids se téléchargent depuis leurs dépôts GitHub
respectifs et ne sont pas indispensables au fonctionnement de base.

## Installation rapide

### 1. Installer le client Hugging Face
```bash
pip3 install huggingface_hub
```

### 2. Télécharger les modèles MLX depuis Hugging Face
```bash
cd /Volumes/<tondossier>/TrainMyLiver
python3 - <<'PY'
from huggingface_hub import snapshot_download

# Modèles officiels MedMLX (Apple Silicon, .safetensors)
snapshot_download("MedMLX/totalsegmentator-mlx",
                  local_dir="models/mlx/totalsegmentator_mlx")
snapshot_download("MedMLX/medsam2-ct-lesion-mlx",
                  local_dir="models/mlx/medsam2_ct_lesion_mlx")
PY
```
Puis, dans l'application (onglet **⚙️ Système & 3D Slicer**), utilisez le bouton de
**conversion automatique** (`POST /api/mlx/auto-convert`) pour générer les variantes MLX
`openpvhv_mlx`, `couinaud_segments_mlx` et `liver_vessels_mlx` à partir des poids nnU-Net.

Ou directement depuis l'API de l'application en cours d'exécution :
```bash
curl -X POST http://localhost:8000/api/mlx/download-hf \
  -H 'Content-Type: application/json' \
  -d '{"repo_id": "MedMLX/totalsegmentator-mlx"}'
```

### 3. Télécharger les poids nnU-Net OpenPVHV (Zenodo)
```bash
cd models/openpvhv/Dataset950_HVM_PVHV/nnUNetTrainer__nnUNetPlansScratch__3d_fullres/fold_all
curl -L -o checkpoint_final.pth "https://doi.org/10.5281/zenodo.23619753"  # fichier « checkpoint_final.pth » du dépôt Zenodo
```
Consultez la page du DOI [10.5281/zenodo.23619753](https://doi.org/10.5281/zenodo.23619753)
pour télécharger manuellement `checkpoint_final.pth` et le placer exactement à :
`models/openpvhv/Dataset950_HVM_PVHV/nnUNetTrainer__nnUNetPlansScratch__3d_fullres/fold_all/checkpoint_final.pth`

### 4. Vérifier l'installation
Dans l'application, onglet **⚙️ Système & 3D Slicer** : chaque moteur doit indiquer
les poids détectés. En ligne de commande :
```bash
curl -s http://localhost:8000/api/mlx/status | python3 -m json.tool
```

> **Important** : ne resupprimez pas les petits fichiers `dataset.json`, `plans.json`,
> `conversion.json` et `state.json` présents dans chaque dossier de modèle — ils sont
> requis par l'inférence et pèsent quelques kilo-octets.
