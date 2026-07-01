# Component: Reality-Capture Mapping  (Phase 4, part 1 — §6.5)

## Purpose
The differentiating moat: turn captured reality (point clouds / 360° imagery) into **confidence-scored
progress observations mapped onto the schedule graph**. Per ADR 0004 we **integrate** capture and **own**
the mapping + reforecast layer. Validated **without a job site** — on public Scan-to-BIM datasets +
synthetic progress over public IFC.

## Behavior / interface
- **Registration** (Open3D): voxel downsample → estimate normals → FPFH → RANSAC global registration →
  point-to-plane ICP refine; gate as-built confirmation on `fitness > 0.6` and `inlier_rmse < 3 cm` (§7.5).
  Carry a confidence score; below gate → flag for review, do not auto-confirm.
- **Element existence:** signed-distance + coverage over each IFC element mesh
  (`Coverage(e) = points within τ / expected sampled surface`); "installed" if `Coverage > θ` **AND** a
  semantic classifier confirms the class (2D YOLO/Mask2Former, or 3D RandLA-Net / Point Transformer —
  fine-tuned on public data). **Tri-state:** visible-installed / verified-acceptable /
  installed-but-defective (deviation > tolerance **reduces** earned credit, never increases it).
- **Mapping → progress:** use the existing `element_activity_map` (Phase 0) → **zone-level aggregation**
  (LBMS) → activity `%C_a = Σ(w · I_detected · q_quality) / Σ(w)` → emit a confidence-scored
  `ProgressObservation` (the progress-ingestion foundation), with a pointer to the capture frame/file.
- Integrate a vendor API (OpenSpace/Reconstruct) **or** a raw-cloud path; own the mapping either way.

## Locked decisions that apply
ADR 0004 (integrate capture; validate on public data; own mapping/reforecast; proprietary CV is year 2+),
ADR 0007 (m:n identity), ADR 0001 (observations, never baseline), ADR 0008. New `capture` dependency
extra (open3d + the CV stack).

## Tests to write FIRST
- **registration gates:** `fitness > 0.6`, `inlier_rmse < 3 cm` on public point clouds (SLABIM / the
  as-built-BIM benchmark / S3DIS·ScanNet subsets).
- **detection:** per-class F1 on labeled public Scan-to-BIM data; element %-complete RMSE < 5% on
  completed elements.
- **mapping math:** `%C` aggregation on fixtures; **defective elements reduce earned credit** (tri-state).
- **contract:** every observation carries confidence + provenance (capture-file pointer); below-threshold
  → review queue; never writes a baseline.

## Public data for validation (no job site needed)
SLABIM — https://arxiv.org/abs/2502.16856 · as-built BIM reconstruction benchmark —
https://www.sciencedirect.com/science/article/abs/pii/S0926580525001360 · S3DIS
http://buildingparser.stanford.edu/dataset.html · ScanNet http://www.scan-net.org/ · Open3D
https://www.open3d.org/ · plus synthetic progress over the already-committed public IFC fixtures.

## Performance budget
Registration + detection within a per-capture budget; incremental (one capture at a time).

## Definition of done
Documented registration/detection accuracy on public datasets; mapping yields confidence-scored
`ProgressObservation`s with tri-state credit; coverage ≥ 90% on the mapping module. (The closed loop is
validated in `continuous-reforecast.md`.)
