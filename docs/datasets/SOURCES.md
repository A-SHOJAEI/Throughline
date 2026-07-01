# Dataset sources & provenance (Phase G)

Per-dataset provenance for the reality-capture training lane. **None of these are redistributed in this
repo** — they are fetched/copied to the GPU box and read in place by `capture_ml/loaders.py`. The user holds
owner permission to train on the on-hand sets; the **redistributable default weights remain synthetic-trained**
(`capture3d-synth-v1`) unless a dataset's license permits redistributing derived weights. See
`GPU_TRAINING.md` for how each feeds training.

## On hand (`H:\datasets`)

| Dataset | Modality | On-disk path | Loader | Split | License / citation |
|---|---|---|---|---|---|
| **S3DIS** | 3D indoor | `…(S3DIS)_files.zip` → `Stanford3dDataset_v1.2_Aligned_Version` | `load_s3dis` | by Area (test = Area_5) | Academic, non-commercial. Armeni et al., *3D Semantic Parsing of Large-Scale Indoor Spaces*, CVPR 2016. |
| **SLABIM** | BIM mesh + LiDAR + GT poses | `SLABIM/BIM.zip`, `SLABIM/sensor_data/*.zip` | `load_slabim_bim`, `slabim_registration_pairs` | by storey / session | Research. Huang et al., *SLABIM*, ICRA 2025 — arXiv 2502.16856 (HKUST). |
| **HBD** | 2D (VIA polygons) | `HBD/<NN_Building>/{Exterior,Interior}/{train,val,test}` | `load_hbd` | given train/val/test folders | Research (HKU Building Dataset). |
| **Semantic3D** | 3D outdoor | `other/*.7z` (extract first) | `load_semantic3d` | by file/station | Academic (CC BY-NC). Hackel et al., *Semantic3D.net*, 2017. **Pretraining only.** |
| **Structured3D** | 3D synthetic indoor | `structured 3D/` (EMPTY — pending download/extract) | (add loader) | by scene | Research, non-commercial. Zheng et al., 2020. **Pretraining.** |

Class mapping to `capture_ml/labels.CLASS_VOCAB` lives in `loaders.LABEL_MAPS` (window/door → `other` today;
extending the vocab to IfcWindow/IfcDoor for real-data training is documented in `GPU_TRAINING.md` §2).
Checksums: record SHA-256 of each archive on first load (the GPU box computes them; weights are checksummed
in `docs/models/REPRODUCIBILITY.json`).

## Forecast-calibration sources (Phase V — V2 ≥2 independent public sources)
The backtest needs **planned-vs-actual** project durations (not the CV/GPU data above).

| Source | License | Schedule fields | Status |
|---|---|---|---|
| **NYC capital projects** (`2xh6-psuq`, phase schedules) | public domain (NYC Open Data) | planned_days / actual_days per phase | ✅ **source #1** — EVIDENCE P80 coverage **0.798** (203 held-out phases). |
| **NYC Citywide Budget & Schedule dashboard** (`fb86-vt7u`, project-level) | public domain (NYC Open Data) | actual_design_start / actual_construction_end (realized) + forecast_completion (original) → planned/actual ratio | ✅ **source #2 — BUILT.** `scripts/build_citywide_extract.py` derives 1,239 completed projects → `tests/fixtures/committed/nyc-citywide-schedule-extract.csv`; same `sra.Empirical` P80 calibration → EVIDENCE coverage **0.8226** (310 held-out projects, Brier 0.19). Test: `tests/sra/test_sra_calibration_citywide.py`. A **distinct dataset + methodology + agencies** from source #1 (project-level dashboard vs phase-level schedules). |
| **UK IPA GMPP** | OGL v3.0 | (intended) baseline vs forecast end dates | ❌ inspected + rejected — transposed per-department narrative CSVs, coarse schedule, no clean activity-level planned-vs-actual. OGL-clean but wrong shape. |

**V2 status: DONE.** The forecast backtest now rests on **two independent public capital-program datasets**,
both calibrating to ~80% P80 coverage (0.798 + 0.8226) under the identical method (no per-project tuning;
verified reproducible + leak-free + stable across alternative splits).
Honest caveats (disclosed, not hidden):
- **Both are NYC-area** (distinct datasets/agencies/methodology — phase schedules vs the citywide dashboard),
  not cross-region. A non-NYC city would strengthen independence (Seattle's `capital_projects` feed has no
  schedule dates; GMPP was ill-shaped) — a welcome future addition.
- **Source #2 is a weaker overrun stress than source #1:** ~40% of its 1,239 projects finish on/near their
  original forecast (ratio ≈ 1.0, median 1.00), so it has lower overrun variance. It confirms the P80
  calibration holds on a second dataset, but is a softer test than the heavier-tailed NYC phase data.

## Recommended online additions (optional — fetch on the GPU box for performance)

| Dataset | For | Why | Access |
|---|---|---|---|
| **ScanNet++ v2** | G2 (3D) | 1000+ high-fidelity indoor scenes; standard S3DIS companion | scannetpp.mlsg.cit.tum.de — terms + form |
| **Structured3D** | G2 pretrain | large synthetic indoor; fills the empty slot | Google form |
| **StructScan3D v1** | G2 / vocab-ext | RGB-D, labels = walls/floors/ceilings/windows/doors/misc — element-aligned | published 2025 (open) |
| **Building-component image seg set** (Autom. in Construction 2024) | G3 (2D) | building-component masks — closest public match to HBD's element ontology | ScienceDirect S0926580524002942 |
| Pointcept (PTv3/Sonata) | framework | current SOTA point-cloud backbone for G2/G3 | github.com/Pointcept/Pointcept |

**Not for the element task:** SODA / MOCS / ACID / ConstScene are *site-object* sets (workers, machines,
materials), not building elements — only relevant if we later add progress-from-site-photos. Don't conflate
them with HBD's element segmentation.
