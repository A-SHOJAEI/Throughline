# G-harness + G2 Exit Report — `capture_ml` 3D segmentation (synthetic baseline, trained on the 4090)

Phase G (runbook §5). The **GPU training harness** for the reality-capture CV models, plus a **real 3D
point-cloud semantic-segmentation model trained on the synthetic-from-BIM corpus** (G1) on the RTX 4090 —
a committed, achieved, reproducible held-out metric with **no dataset agreement required**. The Track-2
backbone: it proves synthdata → torch → train → eval → committed metrics + model card end-to-end on data we
have today, and is the **non-regression baseline** that real-dataset fine-tuning (S3DIS/ScanNet/SLABIM) and
stronger backbones (PTv3) must beat. Strict TDD; dual self-review (the verifier tasked with finding a
train/test leak, a fabricated/irreproducible number, a wrong metric, or an overclaim).

## What changed
- **`scheduling_platform.capture_ml`** (isolated behind a new `capture-ml` extra = `torch`+`scipy`; base/CI
  never pulls it; tests `importorskip`):
  - `labels` — construction class vocabulary + `encode` (unknown → `other`).
  - `datasets` — `build_corpus` synthesizes over 9 buildingSMART IFCs (file-prefixed element ids) into one
    `LabeledCloud`; `PointCloudDataset` draws **spatially-coherent kNN blocks** (scipy `cKDTree`) with
    **per-block unit-sphere normalization**; splits reuse `synthdata.split` (**by element id — no leakage**).
  - `models.PointNetSeg` — pure-torch permutation-invariant segmenter.
  - `metrics.segmentation_metrics` — numpy mIoU (present-class average) / per-class F1 / accuracy.
  - `train` — seeded (torch+numpy), **class-weighted** CE, writes a checkpoint + a **metrics JSON** +
    a **model card** (UTF-8); the same loop fine-tunes on real datasets later.
- **Trained on the RTX 4090** (torch 2.6.0+cu124) over the full PCERT corpus → committed achieved metrics.
- Raw weights (`*.pt`) **gitignored** (LFS/release per E2); only `metrics.json` + `MODEL_CARD.md` tracked.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Held-out metric (achieved, committed) | **mIoU 0.2459, overall accuracy 0.5764** over the 9-file PCERT corpus (seed 0) — the dependency-light PointNet-on-xyz baseline |
| Reproducible / not fabricated | verifier re-ran the committed config on the 4090 → **bit-for-bit 0.24591859… match**; `metrics.json` produced by `train()`, not hand-written |
| **No train/test leakage** (the crown jewel) | verifier confirmed `synthdata.split` partitions by element id (disjoint), file-prefixed ids prevent cross-file collision, and each `PointCloudDataset` builds its KDTree over **only its own split** — a test kNN block can never pull a train point |
| Metrics correctness | mIoU/F1/accuracy match hand-computed golden; absent classes correctly **excluded** from the mIoU mean (not inflated to 1.0 nor deflated to 0.0) |
| Determinism | `train` seeds torch+numpy; eval strided-deterministic; CPU smoke + full GPU run reproduce exactly |
| Honest scoping (ADR 0004) | MODEL_CARD: synthetic-only, "Not a SOTA-CV claim", decision-support not autonomous credit, real-data/PTv3 must beat it; non-regression floor (0.20) genuinely below the achieved 0.246 |
| Coverage (logic modules) | **97%** total (labels/metrics/models/train 100%, datasets 92%) |
| Suite | fast tests CPU-only + deterministic (green); full `-m "not benchmark and not slow"` **453 passed**; `slow` GPU test reproduces the committed config ≥ 0.20 |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — leakage-integrity verified, metrics math correct, honest
  scoping, isolation/hygiene (torch out of base/CI, weights gitignored), RED-first. One SHOULD-FIX + 2 NITs.
- **verifier (falsification):** **GATE HOLDS** — could not construct a leak, the number reproduced
  bit-for-bit, metrics are correct, the model card is honest. Noted the baseline is weak in absolute terms
  (mIoU 0.246; beam/column/footing F1=0) — **acceptable + honestly disclosed** as the explicit point of a
  non-regression baseline.
- **Findings addressed (per the "best possible" standard):**
  - **SHOULD-FIX — FIXED:** the slow GPU test now reproduces the **exact committed config** (9 files, 100
    epochs) and asserts mIoU ≥ 0.20 + that the committed `metrics.json` records an achieved ≥ 0.20 (was a
    cheaper 40-epoch floor that didn't reproduce the committed run).
  - **NIT — FIXED:** `train` writes artifacts as UTF-8 (model-card mojibake gone; regenerated, same 0.2459).
  - **NIT — FIXED:** the kNN-pad RNG uses the dataset's `(seed+seed_idx)` stream for consistency.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (folds into this harness)
- **Stronger backbones:** Point Transformer V3 (pointcept) + sparse-conv (spconv) + surface-normal features
  — the runbook's ~0.7-mIoU primary; must beat this baseline. Behind the `capture-ml` extra on the GPU lane.
- **Real-dataset fine-tuning:** S3DIS / ScanNet / SLABIM loaders sharing the `LabeledCloud` schema (first-run
  download + `SOURCES.md` + checksum) when agreements clear — non-regression vs this baseline (G2 proper).
- **G3 2D** (Mask2Former/YOLO), **G4** scan-vs-BIM %C, **G5** wiring the trained classifier into the
  `capture.detect(..., classifier=...)` hook + the M5 loop, **G6** live capture/overlay/field app.

**Gate: G-harness + G2 synthetic baseline — PASS.** The GPU training pipeline is proven on the 4090 with a
real, reproducible, leak-free achieved metric; stronger backbones + real data fold in behind it.
