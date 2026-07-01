# Model Card — capture3d-slabim-v1

A supervised 3D segmenter for the **scan↔BIM confirmation** task — does the LiDAR scan confirm each
BIM element's class? Trained on SLABIM (the only public scan↔BIM benchmark with per-tag BIM). It feeds
the engine's `capture.detect(..., classifier=...)` seam (ADR 0004) as decision-support; never autonomous.

It is the **supervised** counterpart to the label-free SLABIM result evidenced as `cv_scan_bim_semantic`
(0.454, no annotation) — a much stronger model where labels are available.

## Training data
- **Dataset:** SLABIM (HKUST Main Building — LiDAR submaps + SLAM maps vs per-tag BIM meshes:
  wall/floor/door/column). Huang et al., arXiv 2502.16856 (ICRA 2025). Research / non-commercial.
- **Task:** 4-class point-wise semantic existence (the product-relevant lever).
- **Split (no leakage):** **session-disjoint** — one region/floor held out per floor.

## Held-out metrics (achieved, seed 0, 13-view TTA)
- **Defensible headline — the per-class scan↔BIM beat vs the sole prior method (FM-Fusion), publishable
  without an asterisk:**
  - **door 0.708 vs FM-Fusion 0.443 (+0.265)**
  - **column 0.897 vs FM-Fusion 0.316 (+0.581)**
  - exactly the classes FM-Fusion is weakest on. **Robust:** door survives a τ-sweep {5–15 cm}
    (0.665–0.813) *and* an independent BIM-sampled reference (0.745–0.820); column likewise. (Hardening:
    `m4_sota/slabim_ft/HARDENING.md`.)
- Overall mIoU 0.830 / allAcc 0.902 / mAcc 0.893 on the clean LiDAR substrate. Per-class: wall 0.856,
  floor 0.859, door 0.708, column 0.897.

## Intended use & limitations
- **Decision-support detection only** — confirms BIM element classes through the `detect_bridge` →
  `capture.detect` seam under human review; never autonomous schedule credit.
- **The overall mIoU is substrate-optimistic and is NOT claimed as overall SOTA.** We predict on the clean
  LiDAR map; FM-Fusion predicts on its noisier RGB-D TSDF reconstruction, so the overall 0.830 is not an
  apples-to-apples head-to-head. Under a fair independent BIM-sampled reference the overall falls to
  ~0.65–0.72 (wall IoU is precision-sensitive to the reference's co-visible mix; wall *recall* stays ~0.89).
  **Lead with the door/column per-class beat** (which survives every fair-comparison stress test); treat
  floor/wall as saturated/protocol-sensitive, not a meaningful delta.
- Single dataset (one building) — field generalization is a post-launch activity.

## License
- **Code & this card:** PolyForm Noncommercial 1.0.0 (commercial use by contact — shojaei@vt.edu).
- **Weights:** derived from SLABIM (research / non-commercial; HKUST). Not committed to git
  (`docs/models/**/*.pt` is ignored); distributed via the model hub / release attachment. The
  reproducibility checksum is skipped when the weights file is absent (fresh clone), by design.
