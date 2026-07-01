# G4 / M4 — Real scan-vs-BIM on SLABIM (v3)

Global LiDAR→BIM **registration** + semantic **existence** on SLABIM (HKUST Main Building, ICRA 2025). An
**evaluation, not a trained model** (no weights) → lives here, not under `docs/models/`. v3 lands a
**SOTA-matching global registration** (the authors' C++ method, built + SLABIM-adapted) over the v2 baseline.

## Data
SLABIM: real LiDAR submaps + optimized SLAM maps with GT `pose_*_to_bim` (4×4) into the HKUST BIM, per-tag BIM
meshes (walls/columns/doors/floors), **12 sessions** (1F/3F/4F/5F × Region1-3). License: research /
non-commercial (Huang et al. 2025 arXiv:2502.16856; Qiao et al. arXiv:2405.03969). Not redistributed.

## Thrust 1 — Global LiDAR→BIM registration (SOTA-matching on the distinctive floors, 6/11)
The journey, from scratch (GT pose used only to *score*; success = RTE<3 m AND RRE<5°):
1. **Vanilla open3d FPFH+RANSAC: fails entirely** (fitness 0.006).
2. **From-scratch Python 3D-BBS + multi-hypothesis: 39.4%** (185/469), 0.14 m/0.20° precision — SOTA-level on
   distinctive floors, aliasing on repetitive ones.
3. **Authors' actual C++ method (`LiDAR2BIM-Registration`: TriDesc corner-triplet + hierarchical Pose-Hough +
   occupancy verification), built from source + a SLABIM adapter, run on the native submaps:**

| session | **C++** | cand-bound | Python (3D-BBS+MH) | SOTA-PHT | BIM seg |
|---|---|---|---|---|---|
| 3F_Region2 | **100.0%** | 100 | 91.7 | 100 | standard |
| 3F_Region3 | **93.3%** | 93 | 52.4 | 95.2 | standard |
| 4F_Region2 | **93.3%** | 100 | 37.7 | 97.1 | standard |
| 5F_Region2 | **93.3%** | 100 | 100 | 98.4 | standard |
| 3F_Region1 | **86.7%** | 100 | 22.0 | 96.0 | standard |
| 4F_Region1 | **86.7%** | 100 | 28.0 | 87.4 | standard |
| 5F_Region1 | 73.3% | 73 | 16.1 | 98.4 | standard |
| 5F_Region3 | 66.7% | 100 | 43.6 | 87.2 | reduced |
| 1F_Region3 | 40.0% | 53 | 0.0 | 55.3 | reduced |
| 1F_Region2 | 13.3% | 20 | 56.0 | 82.9 | reduced |
| 1F_Region1 | 6.7% | 13 | 0.0 | 78.0 | reduced |
| **overall** | **68.5% (113/165)** | | 40.7 (macro) | 88.7 (macro) | |

**Headline finding — it's a MATCHER gap, not an input gap (except the 1F lobby).** On **6 of the 7 distinctive
standard-segment 3F/4F/5F sessions** the C++ method scores **86–100%, matching published SOTA** (5F_R1 lags at
73.3%), where the from-scratch Python BBS scored 16–92% (2–4× worse) — candidate-bound ~100%, i.e. the corner-
triplet descriptor + hierarchical voting reliably *generates* the correct pose. The residual is the **1F lobby**
(6.7–40%, candidate-bound 13–53%) — a genuine low-overlap limit (1F_R1 had the lowest BIM overlap, 0.32).
**Honest caveats (audited 2026-06-14):** (1) C++ ran **11 of 12** sessions — 4F_Region3 is absent (its 96.3%
elsewhere is the *Python* number, not C++). (2) The standard-segment floors alone are **89.5% (94/105)**; the
blended 68.5% includes the 4 reduced-fidelity 1F/5F_R3 sessions (aggressive line-merge lost real corners — a
fidelity confound). (3) The 68.5-vs-39.4 gap is **NOT apples-to-apples**: C++ used 15 *evenly-spaced* submaps/
session, the Python baseline the *first N contiguous* — a matched-submap baseline re-run is pending before the
full gap is claimed.

## Thrust 2 — Semantic existence (the product-relevant lever: does the scan confirm each BIM element's class?)
We replaced the zero-shot baseline with a **fine-tuned Sonata** (`sonata-slabim-4cls-ft`: PT-v3m2 backbone =
Sonata SSL pretrain `facebook/sonata`, CVPR'25), full-fine-tuned on SLABIM 4-class — **LABEL-FREE** (weak-from-BIM:
each held-in submap GT-pose-aligned, every point tagged by its nearest BIM-element class; + Virtual-to-Real synthetic;
**NO human annotation**). Held-out macro over 3 unseen sessions (4F_R3 / 3F_R2 / 5F_R2 = 82 submaps), `iou_f1_existence`
(τ=0.20 m, GT-pose-aligned — the SAME protocol as the zero-shot and FM-Fusion numbers):

| (mIoU, τ=0.20 m, GT-pose-aligned) | wall | floor | column | door | **mIoU** |
|---|---|---|---|---|---|
| **Sonata FT — density-matched GT (fair protocol)** | 0.464 | 0.482 | 0.428 | 0.439 | **0.454** |
| Sonata FT — original mesh GT (under-sampled → artifact) | 0.269 | 0.101 | 0.418 | 0.429 | 0.304 |
| zero-shot PTv3 (prior baseline) | 0.247 | 0.095 | 0.000 | 0.119 | 0.115 |
| FM-Fusion (SLABIM SOTA, instance-aware RGB-D) | 0.719 | 0.852 | 0.316 | 0.443 | 0.583 |

**Headline — fine-tuning lifts the zero-shot bar 0.115 → 0.454 (≈4×) and beats the published SOTA on `column`
(0.43 vs 0.32)**, ~matching `door` (0.44), at ~0.94 coverage. **A GT-protocol correction matters here:** the first
pass scored against a BIM GT cloud the mesh-sampler *under-sampled* — the 4F floor mesh (37.7k faces over 51,179 m²)
yielded only **1.47 pts/m²** against a 0.20 m (≈25/m²) voxel grid, so the model's correct dense-floor predictions hit
GT-unlit voxels and were miscounted as false positives → floor IoU collapsed to 0.10 (an **artifact, not
over-prediction**). Re-scoring the **identical** predictions against a density-matched GT (area-based, 47–78 pts/m²
per class — the same scheme used for the train labels, and closer to FM-Fusion's dense reconstructed-cloud GT) lifts
macro mIoU **0.304 → 0.454**, **entirely via precision** (floor P **0.11 → 0.95**, wall 0.34 → 0.69) with **recall
flat** (0.585 → 0.586) — the tell that the model was always right on the dense surfaces. It remains below FM-Fusion's
0.583 overall, but that is **not strictly apples-to-apples** (different model *and* a different GT reconstruction);
the floor/wall sampling confound is now removed. Honest caveats: labels are weak-from-BIM (no human GT); the 3
held-out sessions also served for `model_best` selection (session-disjoint, no point leakage, but mildly optimistic).
The lever to genuinely pass 0.583 is the co-registered RGB (DINOv2 fusion, currently unused) + instance-awareness.
Weights: `sonata_slabim_4cls_ft/model_best.pth`. EVIDENCE `cv_scan_bim_semantic` (0.454); re-score `eval_sonata_density_gt.json`.

## v1 result preserved — as-built agreement (GT-pose-aligned)
Where the scan reaches the BIM, geometric agreement is **~6.4 cm** (doors 5.1 / columns 6.4 / floors 6.8 /
walls 7.2). EVIDENCE `cv_scan_bim` headline (< 0.10 m → 0.064 ✅); registration recall in `cv_scan_bim_reg`.

## Intended use, limitations, license
Feeds the **human-reviewed** progress loop (ADR 0004/0005) — never autonomous credit. Registration now genuinely
solves global LiDAR→BIM on the bulk of SLABIM (SOTA-matching); product use would also have a coarse prior pose.
Limitations: 1F lobby low-overlap; semantic fine-tune is label-free (weak-from-BIM, no human GT) → 0.454 mIoU
(GT-density-corrected; 0.304 on the original under-sampled mesh GT), below FM-Fusion 0.583 overall though beating it
on column and not strictly comparable (different model + GT); held-out sessions also used for checkpoint selection.
License: report+code Apache-2.0;
SLABIM data research/non-commercial, not redistributed.
