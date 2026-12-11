---
library_name: mlx
inference: false
license: cc-by-sa-4.0
tags:
- mlx
- medical-imaging
- apple-silicon
- research
- inference
- safetensors
language:
- en
pipeline_tag: image-segmentation
base_model: wanglab/MedSAM2
---

<img src="https://huggingface.co/MedMLX/medsam2-ct-lesion-mlx/resolve/main/banner.png" alt="MedMLX — Segment. CT LESIONS / MEDSAM2" width="100%">

# MedSAM2 · CT Lesions

Initialize a CT lesion mask with a box prompt, then propagate it across slices with MedSAM2.

[GitHub](https://github.com/MedMLX/medsam2-mlx) · [Files](https://huggingface.co/MedMLX/medsam2-ct-lesion-mlx/tree/main) · [Docs](https://github.com/MedMLX/medsam2-mlx/blob/main/README.md#run) · [Paper](https://doi.org/10.64898/2026.10.28.26366762)

| Input | Output |
| :--- | :--- |
| CT + slice-level box prompt | Propagated lesion masks |

**Apple Silicon · Metal · Python 3.13**

Converted from the published MedSAM2 CT lesion checkpoint without retraining.

## Quick start

```bash
uv venv --python 3.13
source .venv/bin/activate
uv pip install "medsam2-mlx>=0.4.0"
```

Replace the example input paths with your own files.

```python
from medsam2_mlx import run

result = run(
    image_path="ct.nii.gz",
    output_dir="outputs",
    box_xyxy_pixels=[411, 270, 442, 301],
    frame_index=68,
    propagation="both",
    slice_range=[60, 76],
)
print(result["outputs"])
```

Weights download from this repository on first use, at a pinned revision. To fetch them yourself, download that revision and pass the folder as `weights_path="models"`:

```bash
uv tool install huggingface-hub
hf download MedMLX/medsam2-ct-lesion-mlx --revision 22f5e6dc4850a71abf92ef1a8fea0db14c34d460 --local-dir models
```

Set the box and slice range for your volume. `frame_index` uses the third voxel axis; box coordinates use the first two axes.

## Use & license

For research and education. Not validated for clinical use.

The [original MedSAM2 model card](https://huggingface.co/wanglab/MedSAM2/blob/e4a6f35edd7e091619cbc0750f462f1574e23955/README.md) identifies the checkpoint license as [CC-BY-SA-4.0](https://creativecommons.org/licenses/by-sa/4.0/) and separately states that the model weights can only be used for research and education. CC-BY-SA-4.0 permits commercial use; the source does not explain how these statements relate. Both are preserved here for users to review.

Credit the MedSAM2 authors and link the source and license when sharing; identify changes and preserve applicable share-alike terms. MedMLX converted the CT lesion checkpoint to MLX safetensors without retraining. See [NOTICE](NOTICE), [the license text](LICENSE_CC_BY_SA_4.0.txt), and [upstream notices](UPSTREAM_NOTICES.md).

## Paper references

- [Original model: MedSAM2: Segment Anything in 3D Medical Images and Videos](https://arxiv.org/abs/2504.03600).

## Citation

If you use MedMLX, please cite the [MedMLX paper](https://doi.org/10.64898/2026.10.28.26366762):

```bibtex
@article{sandoval2026medmlx,
  title   = {MedMLX: On-Device Medical Imaging AI for Apple Silicon},
  author  = {Sandoval, J. and Sandoval, A. and Saleem, A.},
  journal = {medRxiv},
  year    = {2026},
  doi     = {10.64898/2026.10.28.26366762}
}
```
