# Model Card — capture3d-real-v1 (Sonata/PTv3 3D semantic segmentation, real data)

PointTransformerV3 (PTv3-m2) initialized from **Sonata** (`facebook/sonata`, the CVPR'25 self-supervised
point pretrain) and **fine-tuned** on real indoor scans, via [Pointcept](https://github.com/Pointcept/Pointcept).
Per-point semantic segmenter — the first **real-data** Phase-G G2 model, the real-data counterpart to the
synthetic-only baseline `capture3d-synth-v1` (mIoU 0.2459) that the runbook requires it to beat.

## Training data
Real LiDAR/RGB indoor scans — **S3DIS** (Stanford 2D-3D-Semantics), **Areas 1, 2, 3, 4, 6** for training,
held-out **Area-5** for evaluation (the standard area-disjoint split — no leakage). Standard S3DIS **13-class**
vocabulary: ceiling, floor, wall, beam, column, window, door, table, chair, sofa, bookcase, board, clutter.
Inputs: XYZ + RGB + estimated normals (`in_channels=9`), voxelized at 2 cm. **License: S3DIS is academic /
non-commercial (Stanford)** — see `docs/datasets/SOURCES.md`.

## Held-out metrics (achieved, seed 52032853)
Evaluated on S3DIS **Area-5** (single-crop in-training validation, no TTA) — the best-validation epoch, for
which `model_best.pth` was saved:

- **mean IoU 0.7384** · overall accuracy 0.9173 · mean class accuracy 0.8017 · macro-F1 0.8151
- Per-class IoU: floor 0.98, ceiling 0.95, chair 0.92, wall 0.87, sofa 0.87, board 0.81, bookcase 0.80,
  table 0.80, door 0.78, window 0.66, clutter 0.63, column 0.54, **beam 0.00**.
- **beam = 0.00 is expected**: S3DIS Area-5 contains essentially no beam instances, so beam IoU is ~0 for
  most published methods too and drags the 13-class mean.

This **beats the committed synthetic-only baseline (0.2459) by ~3×** — the real-data gate in
`GPU_TRAINING.md`. Backbone PTv3-m2 from a Sonata SSL checkpoint, batch 2 × grad-accum 12 (effective 24) on a
single 24 GB RTX 4090, AdamW (lr 0.002 / backbone 2e-4). The Sonata pretrain is what lifts this above the
from-scratch PTv3-m1 run (`exp/s3dis/ptv3-s3dis-4090-v1`, 0.6926) — both are single-crop Area-5 validation,
so the comparison is apples-to-apples. A multi-dataset PPT joint-train is the planned beyond-SOTA push.

_A separate test-time-augmentation (TTA) tester pass was started after training but did not complete in the
log, so **no TTA number is claimed**; the shipped 0.7384 is the single-crop validation result._

## Intended use & limitations
Decision-support **detection** feeding the geometric-coverage + human-reviewed progress loop (ADR 0004/0005)
— **never an autonomous progress credit**. The semantic-confirmation seam `capture.detect(classifier=...)`
consumes this model's per-element predictions via `scheduling_platform.capture_ml.detect_bridge`; live
inference runs on the Pointcept worker so the engine stays CV-stack-free (ADR 0004).

**Limitations:** single dataset (S3DIS only) — real-site field generalization is a post-launch activity;
trained/evaluated on the **13-class S3DIS protocol**, *not* the synthetic baseline's 9-class IFC vocabulary
(the two mIoU numbers are not class-for-class comparable); beam is unlearned on Area-5 (no support there).

## License
Model card + code: **PolyForm Noncommercial 1.0.0** (commercial use by contact — shojaei@vt.edu). **Weights are NOT a redistributable default** — they are derived from
S3DIS (academic / non-commercial) and from the Sonata pretrain (its own license), so the repo's
redistributable default remains the synthetic-trained `capture3d-synth-v1`. `capture3d-real-v1`'s `model.pt`
is git-ignored and stays on the GPU box / a license-gated release attachment (`GPU_TRAINING.md` §7).
