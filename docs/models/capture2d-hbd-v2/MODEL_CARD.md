# Model Card — capture2d-hbd-v2-dino (2D HBD building-element semantic segmentation)

A **dinov2_vitl_linear** foundation-backbone semantic segmenter (pretrained encoder, re-headed to the HBD element vocabulary and fine-tuned) — the Phase-G **G3** 2D model for facade/interior building-element segmentation from photographs. It supersedes capture2d-hbd-v1 (torchvision DeepLabV3-ResNet50, test mIoU 0.4291).

## Training data
**HBD** (HKU Building Dataset) — VIA-polygon annotations over facade (Exterior) and interior (Interior) photographs of university buildings. Trained on the dataset's own **train** split, evaluated on the held-out **test** split (the dataset's given train/val/test folders define the split — no leakage). Target vocabulary: background + the eight native HBD elements (Wall, Window, Door, Ceiling, Column, Beam, Floor, Roof); the non-target native classes (Opening, CurtainWall, Lift) fold into background. Inputs: RGB resized to 768px, ImageNet-normalized, with scale+crop+flip+photometric augmentation; class-balanced focal+dice loss up-weights the rare/thin classes. (2353 train / 302 eval images.) **License: HBD is research-use (HKU)** — see `docs/datasets/SOURCES.md`.

## Held-out metrics (achieved, seed 0)
Evaluated on the HBD **test** split (multi-scale+flip TTA (scales [0.75, 1.0, 1.25, 1.5])):

- **mean IoU 0.5198** · overall (pixel) accuracy 0.8459 · mean class accuracy 0.6238 · macro-F1 0.6558
- Per-element F1: Floor 0.90, Wall 0.89, Ceiling 0.84, Window 0.56, Column 0.56, Beam 0.53, Roof 0.47, Door 0.34.
- **Priority classes — Window: F1 0.5635 / IoU 0.3923; Door: F1 0.3407 / IoU 0.2053.** These are the classes the G3 element detector most depends on; their achieved numbers are reported here exactly as measured (no rounding-up).
- Background F1 0.8141 / IoU 0.6864.

## Intended use & limitations
Decision-support **detection** — 2D facade/interior building-element segmentation feeding the geometric-coverage + human-reviewed progress loop (ADR 0004/0005). It proposes element regions for a human reviewer; it is **never an autonomous progress credit**. **Limitations:** single dataset (HBD university buildings, Hong Kong) — real-site / other-region field generalization is a post-launch activity; thin or heavily-occluded elements (beams, columns, distant windows) remain the hardest and carry the lowest IoU; the model segments the eight native HBD element types only (Opening/CurtainWall/Lift are background here). The achieved numbers above are this run's held-out result.

## License
Model card + code: **PolyForm Noncommercial 1.0.0** (commercial use by contact — shojaei@vt.edu). **Weights are NOT a redistributable default** — they are derived from HBD (academic / research-use, HKU), so the repo's redistributable default remains the synthetic-trained baselines. This model's `model.pt` is git-ignored (`docs/models/**/*.pt`) and stays on the GPU box / a license-gated release attachment.
