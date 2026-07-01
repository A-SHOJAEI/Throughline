# Component: G-data — Real dataset loaders + GPU hand-off

## Purpose
Digest the real Phase-G datasets on hand (`H:\datasets`) into the loaders our training harness consumes, so
the GPU box (a second 4090, repo + datasets copied over) can train G2/G3/G4 with zero further wiring, and
produce the **hand-off runbook** the Claude on that box follows. Non-GPU work (parsing + label-mapping +
no-leakage splits); the heavy training runs on the GPU box and returns artifacts (metrics.json + model card +
weights) per the existing reproducibility contract.

## Datasets on hand → mapping
- **S3DIS** (3D, indoor) → `LabeledCloud` (the schema `PointCloudDataset` already consumes); S3DIS classes →
  our `CLASS_VOCAB` (wall→IfcWall, floor/ceiling→IfcSlab, beam→IfcBeam, column→IfcColumn; window/door/
  furniture/clutter→other). No-leakage split **by Area** (Area_5 = the standard held-out test). → **G2**, the
  set to beat the 0.2459 synthetic mIoU baseline.
- **HBD** (2D, VIA polygon masks) → 2D records `{image, regions:[{class_id, polygon}]}`; HBD classes
  (Wall/Window/Door/Ceiling/Column/Beam/Floor/Roof) → our vocab; splits are the given train/val/test folders.
  → **G3**.
- **SLABIM** (BIM meshes per tag + LiDAR + GT poses) → `LabeledCloud` sampled from the per-tag meshes
  (walls/columns/doors/floors.ply) per storey for semantic mapping, plus the LiDAR submaps + `pose_*_to_bim`
  for **registration/coverage** eval. → **G4** (scan-vs-BIM) + real validation of `capture.register`.
- **Semantic3D** (3D, outdoor, 8 classes) → `LabeledCloud` (coarse map; buildings→IfcWall, rest→other) →
  backbone **pretraining** only (its classes don't fit the construction vocab; documented as pretrain-only).

## Behavior / interface (`capture_ml/loaders.py`)
- `LABEL_MAPS: dict[str, dict]` — per-dataset native-class → `CLASS_VOCAB` string (editable; the window/door→
  other choice is documented + the IfcWindow/IfcDoor vocab-extension noted as an enhancement).
- `load_s3dis(root, *, areas) -> LabeledCloud` — parse `Area_N/<room>/Annotations/<class>_<inst>.txt`
  (Nx6 XYZRGB), per-point class from the filename, element_ids `area/room/inst` (no-leakage).
- `load_semantic3d(root, *, files) -> LabeledCloud` — parse `*.txt` (x y z intensity r g b) + `.labels`.
- `load_slabim_bim(root, *, storeys, density) -> LabeledCloud` — sample the per-tag meshes to points.
- `slabim_registration_pairs(root, *, sessions) -> list` — (LiDAR submap, GT pose-to-BIM) for the G4/
  registration eval.
- `load_hbd(root, *, split) -> list[dict]` — VIA-json → 2D records; `rasterize(record, shape) -> mask`.
- `DATASETS` registry → `{name: {loader, modality, default_root, split_strategy, license, citation}}` so
  the GPU box + `SOURCES.md` enumerate them uniformly. Roots default to the copied `H:\datasets/...` layout.
- No-leakage splits are achieved by **separate-call construction** over disjoint area/file/folder/storey
  sets (e.g. `load_s3dis(areas=[1,2,3,4,6])` for train, `areas=[5]` for test) — never a random per-point
  split over a combined cloud (which would leak across areas).

## Deliverables
- `capture_ml/loaders.py` + tests against tiny committed fixtures (the format contract) — the GPU box
  validates against the full real data via a `--validate` smoke pass (documented in the runbook).
- `docs/datasets/SOURCES.md` — per dataset: on-disk path, license/citation, split, checksum-on-first-load,
  + the recommended online additions (ScanNet++ v2, Structured3D, StructScan3D for 3D; the building-
  component 2D set) with fetch notes and the loader-extension pattern.
- `GPU_TRAINING.md` (repo root) — the runbook the Claude on the 4090 box reads: environment setup
  (`.[capture-ml]`, CUDA), dataset locations, per-model train commands (G2 S3DIS, G3 HBD, G4 SLABIM, +
  optional pretrain), the **gate** (beat 0.2459 mIoU held-out; pin the ACHIEVED number — never aspirational),
  the **artifact contract** (metrics.json + MODEL_CARD.md + model.pt + log), and how to hand back
  (commit metrics+card, weights via LFS/attachment + SHA-256; here: `reproducibility.py --write` + wire the
  classifier into `capture.detect`).

## Tests to write FIRST (`tests/capture_ml/`)
- Each loader parses its committed fixture into the right schema (3D: LabeledCloud with vocab-mapped class
  strings; 2D: records with class ids + polygons), and the label-map sends each native class to a valid
  `CLASS_VOCAB` member.
- No-leakage: the S3DIS split puts no Area in both train and test; HBD respects the given split folders.
- The `DATASETS` registry lists all four with a loader callable + modality + license.
- `GPU_TRAINING.md` exists and names every on-hand dataset + the artifact contract (metrics.json + model card).

## Definition of done
The four loaders parse their formats into the harness schemas with correct vocab-mapping + no-leakage splits
(contract-tested on fixtures); `SOURCES.md` documents every dataset + the online additions; `GPU_TRAINING.md`
is a complete, self-contained brief for the other Claude. No fabricated metric (training runs on the GPU box;
the achieved numbers are pinned there). Full suite green. Dual-gate + exit report.
