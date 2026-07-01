# Component: V4 — Reproducibility lane

## Purpose
Make every released number reproducible from a clean checkout and every distributed artifact verifiable
(runbook §7 V4). Three guarantees: (1) the EVIDENCE metrics are **deterministic** (seeded → byte-identical
across runs); (2) every trained model ships a **complete model card + committed metrics + a pinned weight
checksum** (the weights themselves are git-ignored and ride Git LFS / a release attachment, so the checksum
is how a downloaded/re-trained artifact is verified for integrity); (3) a **CI lane regenerates EVIDENCE from
scratch** and fails on any drift. The training config + seed are already pinned in each model's
`metrics.json`; this component makes the manifest + the lane explicit and test-enforced.

## Behavior / interface
- **`scripts/reproducibility.py`**
  - `model_dirs()` → the committed `docs/models/*/` dirs (those with a `metrics.json`).
  - `digest(path)` → SHA-256 hex of a file (streamed).
  - `build_manifest()` → for each model: `{name, weights_file, weights_sha256|null, weights_present,
    metrics{mean_iou, overall_accuracy}, config (seed + hyperparams from metrics.json), has_model_card}`.
  - The committed manifest is **`docs/models/REPRODUCIBILITY.json`** — pins, per model: the achieved metric
    floor (`mean_iou`, `overall_accuracy`), the canonical `weights_sha256`, the producing `config`/`seed`,
    and the model-card path. Generated once via `main(["--write"])`; thereafter verified, not regenerated.
  - `verify()` → list of failures comparing the live tree to the pinned manifest:
    - the live `metrics.json` `mean_iou`/`overall_accuracy` match the pinned values (± tiny tol) **and** are
      ≥ the pinned floor (non-regression — a re-train may only hold or improve);
    - a `MODEL_CARD.md` exists for every model;
    - **if** the weight file is present, its SHA-256 equals the pinned `weights_sha256` (integrity); if
      absent (the normal fresh-clone / non-GPU case), that single check is skipped and noted — never failed.
  - `main(argv)` → `--write` regenerates the manifest; default verifies and **exits non-zero on any failure**
    (a real gate, usable in `make validate` / CI).
- **`docs/models/REPRODUCIBILITY.json`** — the committed pinned manifest (the canonical
  `capture3d-synth-v1` weight SHA-256 + mIoU 0.2459 floor + seed-0 config).
- **`.github/workflows/reproducibility.yml`** — a CI lane on a fresh checkout: install, regenerate
  `docs/reports/EVIDENCE.md` via `scripts/build_evidence.py`, assert **no git diff** (deterministic
  regeneration), then run `python scripts/reproducibility.py` (manifest verify) and the fuzz + core suite.
- **`Makefile`** — extend `validate` to also run the reproducibility verify.

## Tests to write FIRST (`tests/reproducibility/`)
- **determinism:** `build_evidence.gather_evidence()` is byte-identical across two calls; `render_markdown`
  of it is stable → EVIDENCE regenerates with no drift.
- **manifest integrity:** `docs/models/REPRODUCIBILITY.json` exists; for every committed model dir it pins
  `mean_iou`/`overall_accuracy` equal to that dir's `metrics.json`, a 64-hex `weights_sha256`, and a `config`
  carrying a `seed`; `reproducibility.verify()` returns **no failures** on the current tree.
- **non-regression bite:** a manifest whose pinned floor is raised above the achieved metric makes `verify()`
  report a failure (the gate actually fails on regression) — exercised via a temp manifest, not by editing
  the committed one.
- **weight integrity:** when the weight file is present, a corrupted copy (different bytes) is detected; when
  absent, `verify()` skips the checksum and still passes (fresh-clone path).
- **model-card completeness:** every `docs/models/*/` has a `MODEL_CARD.md` containing the required sections
  (Training data, Held-out metrics, Intended use & limitations, License) and a `metrics.json`.
- **CI lane wired:** `.github/workflows/reproducibility.yml` exists and invokes `build_evidence.py` +
  `reproducibility.py` + asserts no-diff.

## Definition of done
Determinism, manifest integrity (with a real non-regression + corruption bite), and model-card completeness
are test-enforced and green; the committed `REPRODUCIBILITY.json` pins the achieved `capture3d-synth-v1`
numbers + weight SHA-256 + seed-0 config; the reproducibility CI lane is authored and `make validate` runs
the verify. No fabricated number; the weight-checksum check is honestly skipped (never failed) when the
git-ignored weights are absent. Closes Phase V's non-data-gated work (V2's ≥2-source backtest remains
data-gated). Dual-gate + exit report.
