# V4 Exit Report — Reproducibility lane

Phase V, component V4 (runbook §7). Make every released number reproducible from a clean checkout and every
distributed model artifact verifiable. Strict TDD; dual self-review with the verifier tasked to break the
determinism / real-gate / checksum-honesty claims.

## What changed
- **`scripts/reproducibility.py`** — pins, per committed model, the achieved metrics (`mean_iou`,
  `overall_accuracy`), a **non-regression floor**, the producing **config + seed**, and the canonical
  **weight SHA-256** in `docs/models/REPRODUCIBILITY.json`. `verify()` enforces: live `metrics.json` matches
  the pinned values, clears the floor (a re-train may only hold or improve), the model card exists, and —
  **only when the git-ignored weight file is present** — its SHA-256 matches the pin. `main()` gates (exits
  non-zero on any failure); `--write` regenerates the manifest.
- **`docs/models/REPRODUCIBILITY.json`** — the committed pinned manifest (capture3d-synth-v1: mIoU
  **0.24591859930981977**, accuracy **0.5763997…**, seed-0 config, weight SHA-256 `0b1d8ef5…a9b4`).
- **`.github/workflows/reproducibility.yml`** — a fresh-checkout lane: install `.[dev,capture]`, regenerate
  `EVIDENCE.md` and assert **`git diff --exit-code`** (deterministic regeneration), verify the manifest, run
  the determinism/fuzz/validation suite, and host the Linux-only mutmut + atheris run.
- **`Makefile`** — `make validate` now also runs the reproducibility verify.

## Acceptance / results
- **Determinism:** `gather_evidence()` is byte-identical across runs and `render_markdown` of it is stable →
  EVIDENCE regenerates with no content drift (verifier ran it 3× + `git diff` — identical, including the
  seeded open3d registration, the NYC PCG64(0) sampler, and the M5 re-forecast).
- **Real gate (verifier-confirmed bites):** a pinned metric ≠ `metrics.json` → flagged; a floor above the
  achieved value → flagged; a missing/var-less `metrics.json` → flagged; a corrupted `weights_sha256` with
  the weight present → flagged; empty/missing manifest → flagged.
- **Checksum honesty:** weights absent (fresh clone) → checksum **skipped, never failed**, metric pins still
  enforced; weights present → a 1-byte change is detected; `main()` reports the true verified count (1 here,
  0 on a fresh clone).
- **Model cards:** every `docs/models/*/` carries a `MODEL_CARD.md` with the required sections (Training
  data, Held-out metrics, Intended use, License) + `metrics.json` — test-enforced.
- **Suite:** 7 V4 tests green; ruff clean; **full suite exit 0** (no regression).

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — the guarantee is real and non-vacuous; all four obligations
  enforced with negative tests that bite; weight-absent handling honest; clean `--write`/verify separation;
  strict TDD confirmed (RED = tests-only commit with the module absent → collection error; GREEN = impl, test
  file byte-identical across the transition). **1 SHOULD-FIX addressed:** the CI no-diff step was coupled to
  open3d availability (without the capture extra the `capture_registration` row downgrades to _unavailable_
  and the diff fails for an environmental reason) → the lane now installs `.[dev,capture]` to match the
  committed artifact. **3 NITs:** dropped the env-specific `weights_present` field; `_weights_file` honors a
  config override; the `make validate` vs CI no-diff asymmetry is left to CI (the real gate) by design.
- **verifier (falsification):** **GATE HOLDS** — all five attacks failed (determinism, real-gate bites,
  checksum honesty, no drift-masking mutation by `verify()`/non-`--write`, passing fresh-clone path). Two
  `verify()`-alone gaps noted (an on-disk model absent from the manifest is ignored; card *content* is not
  checked by `verify()`) are **both closed by the companion tests the CI lane runs** — matching the spec's
  stated division of labor. The only byte-divergence the verifier saw was a Windows-local CRLF artifact in
  its own probe (the Linux CI lane writes LF, matching the committed LF file).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Phase V status
- **V1** EVIDENCE + `make validate` ✅ · **V3** fuzzing + mutation setup ✅ · **V4** reproducibility lane ✅
- **V2** broaden the forecast backtest to ≥2 independent public sources — **remains data-gated** (NYC is the
  first source; the second arrives with the user's dataset collection). The EVIDENCE/manifest slots are ready
  to receive it.

## Open / sequenced
- **Linux CI:** the reproducibility lane regenerates EVIDENCE + verifies the manifest on every push; mutmut
  pins the achieved mutation score (then non-regression) + atheris parser fuzz.
- **GPU lane:** when real-data training lands, `--write` re-pins the achieved mIoU + new weight checksum +
  model card; the non-regression floor guarantees a re-train can only hold or improve.

**Gate: V4 (reproducibility lane) — PASS.** Phase V's non-data-gated work is complete (V1/V3/V4); V2 awaits
the second public backtest source.
