# Model Card — capture2d-hbd-v1 (2D HBD building-element semantic segmentation)

A torchvision **deeplabv3_resnet50** semantic segmenter (ImageNet/COCO-pretrained, re-headed to the HBD element vocabulary and fine-tuned) — the Phase-G **G3** 2D model for facade/interior building-element segmentation from photographs.

## Training data
**HBD** (HKU Building Dataset) — VIA-polygon annotations over facade (Exterior) and interior (Interior) photographs of university buildings. Trained on the dataset's own **train** split, evaluated on the held-out **test** split (the dataset's given train/val/test folders define the split — no leakage). Target vocabulary: background + the eight native HBD elements (Wall, Window, Door, Ceiling, Column, Beam, Floor, Roof); the non-target native classes (Opening, CurtainWall, Lift) fold into background. Inputs: RGB resized to 512px, ImageNet-normalized. (2353 train / 302 eval images.) **License: HBD is research-use (HKU)** — see `docs/datasets/SOURCES.md`.

## Held-out metrics (achieved, seed 0)
Evaluated on the HBD **test** split (single-crop, no TTA):

- **mean IoU 0.4291** · overall (pixel) accuracy 0.8122 · mean class accuracy 0.5200 · macro-F1 0.5549
- Per-element F1: Floor 0.87, Wall 0.86, Ceiling 0.77, Window 0.52, Roof 0.37, Column 0.36, Beam 0.25, Door 0.20.
- **Priority classes — Window: F1 0.5193 / IoU 0.3507; Door: F1 0.2006 / IoU 0.1115.** These are the classes the G3 element detector most depends on; their achieved numbers are reported here exactly as measured (no rounding-up).
- Background F1 0.7911 / IoU 0.6544.

## Intended use & limitations
Decision-support **detection** — 2D facade/interior building-element segmentation feeding the geometric-coverage + human-reviewed progress loop (ADR 0004/0005). It proposes element regions for a human reviewer; it is **never an autonomous progress credit**. **Limitations:** single dataset (HBD university buildings, Hong Kong) — real-site / other-region field generalization is a post-launch activity; thin or heavily-occluded elements (beams, columns, distant windows) are the hardest and carry the lowest IoU; the model segments the eight native HBD element types only (Opening/CurtainWall/Lift are background here). The achieved numbers above are this run's held-out result, not a SOTA claim.

## License
Model card + code: **PolyForm Noncommercial 1.0.0** (commercial use by contact — shojaei@vt.edu). **Weights are NOT a redistributable default** — they are derived from HBD (academic / research-use, HKU), so the repo's redistributable default remains the synthetic-trained baselines. This model's `model.pt` is git-ignored (`docs/models/**/*.pt`) and stays on the GPU box / a license-gated release attachment.
