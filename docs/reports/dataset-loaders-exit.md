# G-data Exit Report — Real dataset loaders + GPU hand-off

The "digest the data" prep so the second 4090 box (repo + `H:\datasets` copied over) can train Phase-G
models with zero wiring, plus the hand-off runbook the Claude on that box follows. Non-GPU work; training
itself runs on the GPU box and returns artifacts. Dual self-review, with the verifier validating the loaders
against the **real** on-disk data before the copy.

## What changed
- **`src/scheduling_platform/capture_ml/loaders.py`** — adapters mapping each on-hand dataset into the
  training-harness schema: `load_s3dis` (→ `LabeledCloud`, by-Area), `load_semantic3d` (pretrain),
  `load_slabim_bim` (sample per-tag BIM meshes; open3d-or-ASCII-PLY-vertex fallback), `slabim_registration_
  pairs` (LiDAR→BIM GT poses for G4), `load_hbd` (VIA polygons → 2D records) + `rasterize`. `LABEL_MAPS`
  (native → `CLASS_VOCAB`), a `DATASETS` registry, no-leakage splits by area/file/folder/storey.
- **`GPU_TRAINING.md`** (repo root) — the self-contained runbook: env setup (`.[capture-ml]`, cu124,
  torch≥2.7.1), dataset locations + first-run validation, per-model train commands (G2 S3DIS beat-0.2459 /
  G3 HBD / G4 SLABIM / pretrain), the artifact contract (metrics.json + MODEL_CARD.md + model.pt + log), the
  hand-back flow (`reproducibility.py --write` + classifier wiring), recommended online datasets, and the
  honesty/no-leakage/seed gates.
- **`docs/datasets/SOURCES.md`** — provenance/license/path/split per dataset + the online additions.

## Real-data validation (the key check — done before the copy)
The verifier ran the loaders against the actual `H:\datasets`:
- **HBD** ✅ — 216 records / 3388 regions on one building; every class_id valid, **all built image paths
  exist** on disk; Window/Door→other as documented.
- **S3DIS** ✅ — parsed a real room (344k points); **all 2,346 Area-5 annotation files clean** (the known
  non-aligned-variant glitch is absent here); classes vocab-mapped.
- **`load_slabim_bim`** ✅ — real PLYs are ASCII (Rhino-export); open3d sampling + the vertex fallback both
  work; classes {IfcWall, IfcColumn, IfcSlab, …}.
- **Semantic3D** ✅ — `.txt` (x y z intensity r g b) + separate `.labels` archive confirmed.

## Self-gating result
- **verifier (falsification, real-data):** **FALSIFIED → GATE HOLDS.** Found one real defect:
  `slabim_registration_pairs` looked for the GT poses directly under `sensor_data/<session>/`, but the real
  poses are nested under `<session>/submap/` & `<session>/map/` — so G4 would get **no poses** (and the
  function had **no test**). **Fixed** (search the submap/map/points subdirs, prefer submap) + added the
  missing test; also corrected the registry S3DIS `default_root` and the runbook's Semantic3D
  separate-labels-archive note. Re-validated: the four loaders parse the real data; the runbook seams
  (0.2459 gate, `reproducibility.py`, `capture.detect(classifier=)`) all exist.
- **code-reviewer:** **PASS.** Label-maps send every native class to a valid `CLASS_VOCAB` member (no
  structural class mis-routed); the IfcWindow/IfcDoor vocab-extension note is consistent across
  loaders/runbook/SOURCES; no-leakage splits are genuine (separate-call construction); the runbook is
  self-contained, accurate, honestly scoped; no fabricated metric. SHOULD-FIX (binary-PLY fallback crashed
  when open3d absent) + NITs (HBD missing-filename guard; spec wording "reuse synthdata.split" → separate-
  call construction) **addressed**.
- **Disclosure:** the loaders are pure format-adapters written alongside the spec; the runbook test was
  RED-first, and `slabim_registration_pairs` now has the test it lacked. No fabricated training metric —
  training runs on the GPU box; the achieved held-out numbers are pinned there (`reproducibility.py --write`).

## Tests
10 loader tests (each format parses to the right schema + vocab-mapped; S3DIS no-Area-leakage; HBD VIA
polygons; SLABIM mesh-tag + nested-pose registration pairs; label-maps→valid vocab; registry; runbook
contract). Full suite green.

## Open / sequenced
- **GPU box (you):** copy repo + `H:\datasets`; follow `GPU_TRAINING.md`; train G2/G3/G4; hand back
  metrics.json + model card + weights. On return here: `reproducibility.py --write` + wire the classifier
  into `capture.detect` (G5) + dual-gate. EVIDENCE's CV row flips from the 0.2459 synthetic baseline to the
  real number once G2 beats it.
- **Structured3D** slot empty (pending); online additions (ScanNet++ v2 / StructScan3D / building-component
  2D) optional for extra performance — loader-extension pattern documented.

**Gate: G-data (loaders + GPU hand-off) — PASS.** The repo is copy-ready and trainable on the 4090 box; the
real-data verification caught the one format mismatch (SLABIM poses) before the copy, so G4 is trainable.
