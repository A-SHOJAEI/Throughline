# dacl10k-eval — bridge/infrastructure defect-segmentation breadth evidence

This is a **benchmark result**, not a pinned/shipped registry model (see `metrics.json`). It documents that
the defect-segmentation approach behind `capture2d-defect-s2ds-v1` generalizes beyond concrete-surface
defects to **bridge-inspection defects** (dacl10k: 19 multi-label classes including exposed rebar, cavities,
rockpockets, efflorescence, bearings, drainage). It supplies the **dacl10k branch of the defect taxonomy**
(`capture_ml/defects.DEFECT_MAPS["dacl10k"]`), which the engine consumes through the same
`defect_bridge.build_defect_signals(..., dataset="dacl10k")` seam.

## Result (honest)
- **Val mIoU 0.4758** (best weighted ensemble DINOv3-L:EVA-02-L:ConvNeXt-L = 3:2:1, multi-scale TTA) on the
  dacl10k public validation split (975 imgs, 19 classes, multi-label, thr 0.5).
- **Beats** the published dacl10k baseline (FPN+EfficientNet-B4, **0.414**) by **+0.062** in mean IoU,
  improving 17 of the 18 classes shared with that baseline (dacl10k-v2 carries 19 classes total; the
  baseline reports 18).
- **Short of** the closed-challenge SOTA (Sheoran ConvNeXt-L+EVA-02-L ensemble, **0.51**, Testfinal server
  now closed). This is **not** claimed as a dacl10k SOTA beat.
- Deployable single model (one forward pass): DINOv3-L UPerNet = **0.4649**.

## Why it's evidence, not a shipped model
- The headline is a **3-model ensemble** (3× inference cost) — leaderboard-chasing, not a deployable sensor.
- dacl10k is **multi-label** (a pixel can carry several defect labels), so it has no single "overall
  accuracy" and does not fit the single-label reproducibility-manifest schema. We therefore keep it under
  `docs/reports/` as evidence rather than as a pinned `docs/models/` artifact.
- The **shipped, pinned** defect sensor is `capture2d-defect-s2ds-v1` (mIoU 0.8436, a decisive beat). dacl10k
  contributes vocabulary breadth and a generalization datapoint.

Weights live on the GPU box / model registry (git-ignored), as with every model in this repo.
