# GPU Training Runbook — Phase G (reality-capture CV) hand-off

**Audience: the Claude Code instance running on the second machine (RTX 4090).** This repo + the
`H:\datasets` folder were copied to that machine. Your job is to **train the Phase-G models on the real
datasets, then hand the artifacts back** to the main dev machine. You do **not** modify the engine / API /
UI — only the `capture_ml` training lane. Everything you produce flows back through a small, well-defined
artifact contract.

> Read this whole file first. It is self-contained. The operating discipline (honesty, no fabricated
> numbers, pin the ACHIEVED held-out metric) is non-negotiable — see "Gates & honesty" below.

---

## 0. What you are training (and the target to beat)

| Model | Task | Dataset(s) | Gate (held-out) |
|---|---|---|---|
| **G2** | 3D point-cloud semantic segmentation | **S3DIS** (fine-tune) + **Semantic3D**/**Structured3D** (pretrain) | **mIoU on S3DIS Area-5 must BEAT 0.2459** (the committed synthetic-only baseline `capture3d-synth-v1`). Pin the achieved number. |
| **G3** | 2D building-element segmentation | **HBD** (polygon masks) | per-class F1 / mIoU on the held-out HBD split; pin achieved. |
| **G4** | scan-vs-BIM existence + %C-RMSE | **SLABIM** (BIM mesh + LiDAR + GT poses) | per-element installed/not **F1** + **%C-RMSE < 5%**; also re-measure `capture.register` fitness/RMSE on real LiDAR→BIM (replaces the synthetic registration metric in EVIDENCE). |

The **0.2459 mIoU** baseline is the bar for G2 — beating it is the whole point of training on real data. The
committed baseline lives in `docs/models/capture3d-synth-v1/metrics.json` and is pinned in
`docs/models/REPRODUCIBILITY.json`.

---

## 1. Environment setup (one-time, on the 4090 box)

```powershell
# from the repo root
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,capture,capture-ml]"
# torch with CUDA 12.x for the 4090 (the capture-ml extra pins torch>=2.7.1 — CVE-clear; install the cu124 wheel):
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu124
# (optional, recommended) the SOTA backbone framework for G2/G3:
#   pip install "git+https://github.com/Pointcept/Pointcept.git"   # PTv3 / Sonata — see §6
python -c "import torch; print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Confirm the suite is green before you start (offline lanes; no GPU needed):
`./.venv/Scripts/python.exe -m pytest -m "not benchmark and not slow" -p no:faulthandler -q`

---

## 2. Datasets (already on disk at `H:\datasets`)

The loaders in `src/scheduling_platform/capture_ml/loaders.py` map each format into the training schema. The
registry `loaders.DATASETS` lists them; default roots assume the copied `H:\datasets` layout.

| Dataset | Path | Loader | Notes |
|---|---|---|---|
| **S3DIS** | `H:\datasets\Stanford...(S3DIS)_files.zip` → extract the inner `Stanford3dDataset_v1.2_Aligned_Version.zip` | `load_s3dis(root, areas=[...])` | Train on Areas 1,2,3,4,6; **test on Area_5** (the standard split — no leakage). |
| **HBD** | `H:\datasets\HBD\<NN_Building>\{Exterior,Interior}\{train,val,test}` | `load_hbd(building_root, split="train")` + `rasterize` | VIA polygon masks; classes Wall/Window/Door/Ceiling/Column/Beam/Floor/Roof. |
| **SLABIM** | `H:\datasets\SLABIM\BIM.zip` → `BIM/<storey>/mesh/*.ply`; `sensor_data\*.zip`; `pose_*_to_bim` | `load_slabim_bim(root, storeys=[...])`, `slabim_registration_pairs(root, sessions=[...])` | Per-tag meshes (walls/columns/doors/floors); LiDAR submaps + GT poses for registration. |
| **Semantic3D** | `H:\datasets\other\*.7z` (extract: `7z x`) | `load_semantic3d(root, files=[...])` | Outdoor, 8 classes — **pretraining only**. The point `.txt` (`x y z intensity r g b`) and the per-point `.labels` are in **separate** archives — extract both `<scene>_xyz_intensity_rgb.7z` **and** `sem8_labels_training.7z` into the **same** dir so basenames co-locate. |

**First-run validation (do this before training):** point each loader at the real data and confirm it
parses a non-empty cloud / record list, e.g.:
```python
from scheduling_platform.capture_ml import loaders
c = loaders.load_s3dis(r"H:\datasets\Stanford3dDataset_v1.2_Aligned_Version", areas=[1])
print(len(c.points), set(c.classes))   # expect a large N + {IfcWall, IfcSlab, IfcColumn, IfcBeam, other}
```
If a parser chokes on a real file, fix the loader (it is contract-tested on fixtures in
`tests/capture_ml/test_loaders.py`; keep those green) and note the format quirk in `docs/datasets/SOURCES.md`.

**Class-vocabulary note:** the loaders currently map `window`/`door` → `other` (the synthetic baseline used a
9-class vocab without them). Since real-data training is a fresh model anyway, **extending
`capture_ml/labels.py:CLASS_VOCAB` with `IfcWindow`/`IfcDoor` is a recommended enhancement** (both S3DIS and
HBD label them) — if you do, update `LABEL_MAPS`, retrain, and the new class count is recorded in the model
card + metrics.json automatically.

---

## 3. Training commands

The existing `capture_ml/train.py` is the seeded, config-driven loop that writes the artifact set. Drive it
through the loaders. Minimal G2 example (adapt the harness to consume `load_s3dis` instead of the synthetic
`build_corpus`; the `PointCloudDataset` block formulation is unchanged):

```python
# train_g2_s3dis.py  (a thin driver you write in capture_ml/ — keep it seeded + config-driven)
from scheduling_platform.capture_ml import loaders, datasets, train
train_cloud = loaders.load_s3dis(R, areas=[1, 2, 3, 4, 6])
test_cloud  = loaders.load_s3dis(R, areas=[5])
# build PointCloudDataset(train_cloud, n_points=4096, train=True) / (test_cloud, train=False)
# run train.fit(...) with config {seed:0, epochs, lr, batch, backbone}; write metrics.json + MODEL_CARD.md + model.pt
```

Keep every run **seeded** and **config-driven** (the config is recorded into `metrics.json["config"]`, as the
synthetic baseline already does). Name each model `capture3d-real-v<N>` (3D) / `capture2d-hbd-v<N>` (2D) /
`capture-scan-bim-v<N>` (G4) and write to `docs/models/<name>/`.

- **G2 (3D):** pretrain on Semantic3D/Structured3D → fine-tune on S3DIS (Areas 1-4,6) → eval mIoU on Area_5.
  Use bf16 + voxelization + a reduced batch to fit the 4090; if ScanNet-from-scratch is slow, that's
  expected — fine-tuning fits comfortably.
- **G3 (2D):** train a Mask2Former or YOLO-seg on the HBD `train` split (use `load_hbd` + `rasterize` for
  masks), validate on `val`, report on `test`.
- **G4 (scan-vs-BIM):** sample the SLABIM BIM with `load_slabim_bim`; register LiDAR submaps to BIM using the
  existing `scheduling_platform.capture.register` and the GT poses from `slabim_registration_pairs`; compute
  per-element coverage + state confirmation; report F1 + %C-RMSE; record the **real** registration
  fitness/inlier-RMSE (this replaces the synthetic corner-cloud number in EVIDENCE).

---

## 4. The artifact contract (what you produce per model)

Each trained model writes to `docs/models/<name>/`:
- **`metrics.json`** — the achieved held-out metrics + the full `config` (seed + hyperparams + dataset +
  split). Same shape as `capture3d-synth-v1/metrics.json`.
- **`MODEL_CARD.md`** — datasets, achieved metrics, intended use, limitations, license. **Honest scoping:**
  state exactly which metric on which dataset/split; real-site field generalization is post-launch.
- **`model.pt`** — the weights (git-ignored; shipped via LFS / a release attachment, never committed raw).
- **a training log** — `docs/models/<name>/train.log` (loss curve, epochs, wall-clock, GPU).

---

## 5. Handing back to the main machine

1. **Commit** `metrics.json` + `MODEL_CARD.md` + `train.log` on a branch `gpu/<model-name>` and push.
2. **Weights**: push `model.pt` via Git LFS, or attach to a tagged release; record its SHA-256
   (`(Get-FileHash model.pt -Algorithm SHA256).Hash`). Put the hash in the PR/commit message.
3. On the **main machine** (the other Claude / the user pulls the branch):
   - `python scripts/reproducibility.py --write` → re-pins `REPRODUCIBILITY.json` with the achieved metrics
     + the new weight SHA-256; `docs/reports/EVIDENCE.md` regenerates with the real CV row (replacing the
     0.2459 synthetic baseline row once G2 beats it).
   - Wire the trained classifier into detection (G5): `capture.detect(..., classifier=model.classify)` — the
     seam is already there; the existing `tests/capture/*` + `tests/reforecast/*` contract tests must stay
     green with the trained model in place.
   - Dual-gate (code-reviewer + falsification verifier) + write the exit report, as for every component.

You can do steps 1-2 yourself; coordinate the merge + integration (step 3) with the main machine so the
reproducibility manifest and EVIDENCE stay the single source of truth.

---

## 6. Recommended online datasets (optional, for additional performance)

Fetch these on the 4090 box if you want a stronger model; add a loader + a `SOURCES.md` entry for each (the
`loaders.DATASETS` registry pattern makes this a few lines). **3D (pair with S3DIS for G2):**
- **ScanNet++ v2** (1000+ high-fidelity indoor scenes; the standard S3DIS companion) — strong fine-tune/eval.
- **Structured3D** (large synthetic indoor; you have an empty `structured 3D` slot) — excellent **pretraining**.
- **StructScan3D v1** (RGB-D, 2594 frames, labels = walls/floors/ceilings/windows/doors/misc) — element
  ontology aligns with ours; good for both G2 and the IfcWindow/IfcDoor vocab extension.
- **Framework:** **Pointcept** (PTv3 / Sonata / Concerto) is the current SOTA point-cloud backbone codebase —
  use it for G2/G3 to maximize mIoU.

**2D (for G3 — building ELEMENTS, like HBD):**
- the **"Semantic 3D reconstruction-oriented image dataset for building component segmentation"** (Automation
  in Construction 2024) — building-component masks, the closest public match to HBD's ontology.

**2D (different task — site objects, NOT building elements):** SODA (20k, worker/material/machine/layout),
MOCS (41k moving objects), ACID (10k machines), ConstScene. These are for **site-safety / equipment
detection**, not element segmentation — only fetch them if we expand to progress-from-site-photos (not the
current G3 element task). Don't conflate them with HBD.

---

## 7. Gates & honesty (non-negotiable)

- **Never fabricate or round up a metric.** The committed gate is the **achieved** held-out number; if G2
  doesn't beat 0.2459 yet, report the real number + what you tried — do not claim the gate passed.
- **No leakage.** Use the dataset's standard held-out split (S3DIS Area_5; HBD `test`); the loaders'
  element/area-keyed splits enforce this — don't shuffle per-point across the split.
- **Seed everything**; record the seed + config in `metrics.json` so the run reproduces.
- **Model card per model**, honestly scoped (which metric, which data; field generalization is future work).
- **Licenses:** the user has owner permission to TRAIN on these datasets. Still record each dataset's
  provenance/license in `docs/datasets/SOURCES.md`; the redistributable default weights stay the
  synthetic-trained ones unless a dataset's license permits redistributing derived weights.

When a model beats its gate with a real, reproducible, leak-free number → hand it back (§5). That number then
flows into EVIDENCE and the product's public claims.
