# capture2d-defect-s2ds-v1

A 2D **structural-defect segmentation** model: DINOv3 ViT-L/16 fine-tuned on the S2DS concrete-surface
defect dataset. It is the *quality* sensor of the reality-capture loop — it turns site imagery into a
per-element defect class + severity that the engine folds into earned credit via
`capture_ml/defect_bridge` → `capture.detect(defect_severity=, defect_class=)` (ADR 0004: the engine
itself stays free of any CV/torch stack; this model runs on the perception worker and only its normalized
output crosses the seam).

## Training data
- **S2DS — Structural Defects Dataset** (Benz & Rodehorst 2022): high-resolution images of concrete
  surfaces, pixel-labelled into 7 classes — `background`, `crack`, `spalling`, `corrosion`,
  `efflorescence`, `vegetation`, `control_point` (a survey marker; `ignore_index=7` is the boundary band).
- Official `train` / `val` / `test` splits (train = 563 imgs, test = 93 imgs, files 650–742).
- License: research/academic (S2DS authors). **Not redistributed here** — weights live on the GPU box /
  model registry; only metrics + this card are committed (`docs/models/**/*.pt` is git-ignored).

## Held-out metrics
S2DS **official test** (93 imgs), metric = `JaccardIndex(num_classes=8, average=None, ignore_index=7)`
all-class mean — the HMA protocol, **verified byte-exact** against the original S2DS metric source
(main mIoU to 4.8e-9; line-tolerant crack IoU to ≤1.6e-8).

| | mIoU (all-7) | defect-only | overall acc |
|---|---|---|---|
| **Ours (DINOv3-L, TTA, 3-seed mean)** | **0.8436 ± 0.0026** | 0.8195 ± 0.0029 | 0.989 |
| Ours, worst of 3 seeds | 0.8400 | — | — |
| Ours, no TTA (3-seed mean) | 0.8330 ± 0.0043 | — | — |
| HMA (HRNet-OCR + hier. multi-scale attn) — cited SOTA | 0.66 | — | — |
| KARMA benchmark — top of 16 methods on this split | 0.665 | 0.615 | — |

**→ +0.179 mIoU over the whole independently-benchmarked field; the worst of 3 seeds still beats it by
+0.180** (not a lucky seed). Per-class test IoU (TTA): background .989, **crack .284**, spalling .948,
corrosion .912, efflorescence .897, vegetation .892, control_point .995.

- **Crack, honestly:** strict pixel-IoU is 0.284 — reported in the headline, *not* hidden. This is
  thin-structure metric geometry (a 1–2 px misalignment on a hairline crack tanks pixel-IoU), not a miss:
  the **line-tolerant** crack IoU is **0.738 @2px / 0.867 @4px / 0.914 @8px**. The cracks are found.
- **Attribution (why it wins):** the gain is the **DINOv3 backbone**, not the decoder or TTA. A plain 1×1
  linear head scores 0.8458 — identical to the multiscale-fusion head (0.8452) within noise; TTA adds only
  +0.01. The fine-tuned DINOv3 representation *is* the result, so the deployable model can use a plain head.

## Intended use
- **In scope:** decision-support defect detection in the human-reviewed M5 capture loop. The model flags a
  per-element dominant defect + the surface fraction it covers; `defect_bridge.build_defect_signals`
  normalizes that to the canonical `defects.DEFECT_VOCAB` and a severity ∈ [0,1]; `capture.detect`
  downgrades the element to `INSTALLED_DEFECTIVE` and caps earned credit at `1 − severity`. A flagged
  defect only ever *reduces* credit and is surfaced for human review — it never autonomously rebaselines or
  writes the schedule (ADR 0001/0005/0007).
- **Out of scope:** structural-condition rating or load-capacity assessment; standalone QA sign-off;
  non-concrete substrates without revalidation; any autonomous credit or rework action.

## Limitations
- Single dataset (concrete surfaces). Generalization to other materials/lighting/site conditions is a
  post-launch field-validation item.
- Crack strict pixel-IoU is low by metric geometry (see above) — use the line-tolerant figure when
  communicating crack performance, and treat crack *localization* as approximate (±1–2 px).
- 7-class S2DS vocabulary; bridge/infrastructure defects (exposed rebar, cavities) come from the companion
  `capture2d-defect-dacl10k-v1`. The two are merged at the bridge via per-element dataset routing.

## License
Model weights: research/non-commercial (inherits the S2DS data license + the DINOv3 backbone license);
**not a redistributable default**. This card + `metrics.json` are PolyForm Noncommercial 1.0.0 with the rest of the repo (commercial use by contact — shojaei@vt.edu).
