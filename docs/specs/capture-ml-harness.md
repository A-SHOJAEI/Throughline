# Component: G-harness + G2 synthetic baseline — `capture_ml` 3D segmentation (Phase G)

## Purpose
Stand up the **GPU training harness** for the reality-capture CV models and train a **real 3D point-cloud
semantic-segmentation model on the synthetic-from-BIM corpus** (G1) — producing a committed held-out
metrics file + a model card, on the RTX 4090, with **no dataset agreement required**. This is the
backbone Track-2 component: it proves the end-to-end pipeline (synthdata → torch tensors → train → eval →
checkpoint + metrics + model card) on data we have today, and is the baseline that real-dataset fine-tuning
(S3DIS/ScanNet, when agreements clear) must **beat or non-regress** (achieved-number gate, never
aspirational). Isolated in a `capture-ml` extra like `capture` (open3d) so the base/CI install never pulls
torch. Strict TDD; dual self-review.

## Scope / posture
- **IN now:** the `capture_ml` package (dataset adapter over `synthdata.LabeledCloud`, a compact pure-torch
  PointNet-style segmenter, a seeded config-driven train/eval loop, numpy metrics, a model card) + a real
  synthetic-corpus training run on the 4090 with committed metrics. **Pure torch only** (already installed,
  `2.6.0+cu124`) — no fragile native builds (MinkowskiEngine/pointcept) in this gate.
- **Folds in later (same harness):** Point Transformer V3 / sparse-conv as optional stronger backbones
  behind the extra; **fine-tune on real S3DIS/ScanNet/SLABIM** via loaders sharing the `LabeledCloud`
  schema (each a first-run download script + `SOURCES.md`, when agreements clear) — must beat this baseline.
- The trained classifier exposes the `capture.detect(..., classifier=...)` hook contract
  (`bim_guid, ifc_class, coverage -> bool`) so G5 can wire it in; that wiring is G5, not this gate.

## Behavior / interface (`src/scheduling_platform/capture_ml/`)
- **`labels.py`** — `CLASS_VOCAB` (the construction-relevant target classes with real support across the
  committed IFCs: wall/slab/beam/column/footing/member/pipe/proxy + an `other` bucket) + `encode(ifc_class)`
  (unknown → `other`); deterministic int ids.
- **`datasets.py`** — `build_corpus(ifc_paths, *, points_per_element, noise_sigma, seed)` →
  one `synthdata.LabeledCloud` over all files (per-point class + element_id); `PointCloudDataset(cloud,
  n_points, *, train, seed)` — a `torch.utils.data.Dataset` yielding `(points[n,3] float32 tensor,
  labels[n] long tensor)`: random N-point subsamples for training, deterministic tiling for eval; points
  centered+unit-scaled. **Splits reuse `synthdata.split` (by element id, no leakage).**
- **`models.py`** — `PointNetSeg(num_classes, dim=3)`: shared per-point MLP → global max-pool → per-point
  concat → segmentation head → `(B, N, num_classes)` logits. Small, seeded, CPU- and CUDA-runnable.
- **`metrics.py`** — `segmentation_metrics(confusion)` → `{overall_accuracy, mean_iou, per_class_f1}`
  (numpy; ignores absent classes in the mIoU mean).
- **`train.py`** — `train(config) -> dict`: seeded (`torch.manual_seed`), config = epochs/lr/batch/
  n_points/device/ifc_paths/seed; trains on the train split, evaluates mIoU/F1 on the **held-out test**
  split, writes a **checkpoint** + a **metrics JSON** (`docs/models/<name>/metrics.json`, achieved numbers)
  + a **model card** (`docs/models/<name>/MODEL_CARD.md`: data sources/licenses, metrics, intended use,
  limitations — synthetic-only generalization caveat). Returns the metrics dict.

## Tests to write FIRST (`tests/capture_ml/`, `importorskip("torch")`)
- **labels:** vocab stable; `encode` maps known classes correctly + unknown → `other`; round-trips.
- **dataset (fast, CPU):** `PointCloudDataset` yields correct tensor shapes/dtypes; labels in `[0, C)`;
  points finite + normalized; deterministic per seed; train/val/test element-id sets disjoint (no leakage).
- **model (fast, CPU):** `PointNetSeg` forward on a `(B,N,3)` batch → `(B,N,C)` logits; deterministic with a
  fixed seed; backward produces gradients.
- **metrics:** `segmentation_metrics` on a known confusion matrix returns hand-computed mIoU / per-class F1 /
  accuracy (golden).
- **train smoke (fast, CPU, tiny):** 2 epochs on a tiny synthetic corpus → training loss **decreases**;
  `train` returns a metrics dict with `mean_iou`/`overall_accuracy` in `[0,1]`; writes the metrics JSON +
  model card. (CI-runnable in seconds; no GPU.)
- **`slow`/GPU real run** (marked `slow`): the full synthetic-corpus training on the 4090 → the committed
  metrics; asserts `mean_iou >= <achieved threshold>` (pinned from the real run) + non-regression.

## Definition of done
The `capture_ml` harness trains a real 3D segmenter on the synthetic-from-BIM corpus on the 4090, producing
a committed metrics JSON (achieved held-out mIoU/F1) + a model card; the fast harness tests (labels/dataset/
model/metrics/smoke) are CPU-runnable + deterministic and green in CI; the `slow` GPU run reproduces the
pinned number (non-regression). Coverage ≥90% on the pure-logic modules (`labels`/`datasets`/`metrics`/
`models` forward); training I/O is exercised by the smoke test. New `capture-ml` extra (torch +, later,
pointcept/spconv/ultralytics) — base/CI install unaffected. Real-dataset fine-tuning + stronger backbones
fold into this harness later and must beat this baseline.
