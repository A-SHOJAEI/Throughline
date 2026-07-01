# V1 Exit Report — Reproducible EVIDENCE report + `make validate`

Phase V, component V1 (runbook §7). One **reproducible** report (`docs/reports/EVIDENCE.md`) gathering every
public-data / oracle metric the product rests on, regenerated deterministically by `make validate` and never
hand-edited — the §V "the machine is the test team" substitute, made auditable. Strict TDD; dual self-review
(the verifier tasked with finding a fabricated/drifted number, nondeterminism, or a non-gating `make validate`).

## What changed
- **`scripts/build_evidence.py`** — `gather_evidence()` recomputes each metric fresh (seeded) from the
  engine + committed fixtures, each entry `{value, threshold, passed, dataset, license, method}`; an item
  whose dep/fixture is missing is marked `unavailable` with a reason (never fabricated). `render_markdown`
  emits a GENERATED / do-not-hand-edit table; `main()` writes the report and **exits non-zero if any
  available metric fails** (a real gate).
- **`Makefile`** — `make validate` (evidence + functional suite), `make test`, `make lint`.
- **`docs/reports/EVIDENCE.md`** — the generated report.

## Acceptance numbers (real, measured — the committed EVIDENCE)
| Metric | Dataset | Achieved | Threshold | Pass |
|---|---|---|---|---|
| PSPLIB optimality | J30, 8 committed instances | max gap **0.0** | 0 (solved-to-optimal) | ✅ |
| EVM/ES (Lipke oracle) | hand-worked PV curve | ES **4.5** | 4.5 | ✅ |
| M5 re-forecast convergence | synthetic 1.5× overrun chain | P50 **60.0** wd | known finish ±2 | ✅ |
| Reality-capture registration | synthetic corner cloud | fitness **1.0**, rmse **6.2 mm** | >0.6, <3 cm | ✅ |
| CV 3D-seg (synthetic) | synthetic-from-BIM, 9 IFCs | mIoU **0.2459** | ≥0.20 floor | ✅ |
| NYC forecast calibration | NYC capital projects, 203 held-out | P80 coverage **0.798** (Brier 0.25, CRPS 95 d) | 0.72–0.88 | ✅ |

**6 metrics computed, 0 failing, 0 unavailable** (all deps/fixtures present on this install).

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — each computation reproduces its source-of-truth;
  the NYC calibration is a faithful reimplementation of the calibration test (same i%4 split, same
  `Empirical` sampler + PCG64(0), same `_crps_ensemble`, same gates); deterministic; honest unavailable
  marking; `main()` is a real gate; RED-first; 91% coverage. One NIT.
- **verifier (falsification):** **GATE HOLDS** — could not find a fabricated/hardcoded number; **the NYC
  metric (the main drift risk) reproduced the source test byte-identical** (coverage 0.798030, Brier
  0.250613, CRPS 95.25); `gather_evidence()` byte-identical across 3 runs; forcing a metric to fail made
  `main()` return 1; regenerating reproduced the committed report (no drift).
- **Finding addressed:** the M5 evidence uses an independent 1.5×/60wd oracle (vs the loop test's
  1.3×/52wd) — added a cross-reference comment for auditability (a valid self-consistent oracle, not drift).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (remaining Phase V)
- **V2** broaden the forecast backtest to ≥2 independent public sources.
- **V3** `mutmut` mutation testing on the correctness-critical modules + Hypothesis/`atheris` fuzzing.
- **V4** reproducibility lane (CI runs `make validate` from scratch; weight checksums + model cards).
- The CV/F GPU-lane metrics will fold into EVIDENCE as `unavailable`→`ok` once trained on the GPU lane (the
  report already has the slots + the achieved synthetic baseline).
- **Note:** `make` isn't installed on this dev host (the underlying `python scripts/build_evidence.py` +
  pytest run directly); `make validate` runs wherever `make` is present (the CI lane).

**Gate: V1 (reproducible EVIDENCE report + `make validate`) — PASS.**
