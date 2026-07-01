# Phase 2 Exit Report — Milestone M2

The wedge's core value: the explainable probabilistic forecast, calibrated on a public dataset.
Four components delivered via strict TDD (RED → plan/GREEN → code-reviewed): Monte Carlo Schedule
Risk Analysis + driver attribution, Bayesian (Normal-Inverse-Gamma) duration updating, EVM + Earned
Schedule, and the NYC calibration backtest. Built on the Phase-1.5 constraint-aware CPM kernel. All
on branch `main` in `repo-starter/`.

## Components delivered

| Component | Status | Key commits |
|---|---|---|
| **Monte Carlo SRA + driver attribution** (`sra.py`) | done · reviewed PASS | `68a9174` tests RED · `0992e79` constraint/rel-type/guard coverage · `a76eccc` non-continuous-parity RED · `12f8b1d` implementation · `0d9b5d6` constraint-snap fix |
| **Bayesian NIG duration updating** (`bayes.py`) | done · reviewed PASS | `6751e98` tests RED · `5af0294` sampler/empty coverage · `86491fd` implementation |
| **EVM + Earned Schedule** (`evm.py`) | done · reviewed PASS | `8a41155` tests RED · `ba012f0` implementation |
| **NYC calibration backtest** (M2 headline) | done | `394e901` tests + committed extract + SOURCES |

Source added: `src/scheduling_platform/{sra,bayes,evm}.py`. Tests: `tests/{sra,bayes,evm}/`. Fixture:
`tests/fixtures/committed/nyc-capital-projects-extract.csv` (810 completed phases, NYC Open Data).

## Test results
- **Full suite green: ~133 passed (non-benchmark) + 7 benchmark; 12 schema/migration + 3 schema-benchmark
  tests skipped this run (no Docker).** New in Phase 2: SRA ~36, Bayesian 12, EVM 10 (+ the calibration
  backtest). All RED-first, committed before implementation.
- **Coverage (`--cov=scheduling_platform`, non-benchmark): 95% total.** Core engine modules:
  **`bayes.py` 100%, `dcma.py` 100%, `sra.py` 98%, `cpm.py` 97%, `evm.py` 93%**, `importer.py` 94%,
  `models/*` 88–100% — every core module clears the ≥90% gate. (`network.py` 43% is an unused legacy
  helper, not a Phase-2 module.)
- **Benchmarks (real wall-clock, no coverage — all within budget):**
  - SRA Monte Carlo: **10k iterations × 5k activities ≈ 2 s** (budget 30 s) — vectorized integer
    offset-space pass, int32 per-node arrays freed as consumed (~600 MB peak).
  - CPM recompute ~68 ms / near-critical ~86 ms @ 10k; DCMA assess < 500 ms @ 10k; EVM full
    200-period time series < 0.5 s. All hold.

## Gate check (Milestone M2)
| Criterion | Result | Evidence |
|---|---|---|
| Calibrated P50/P80 with documented Brier/CRPS + P80 hit-rate on **held-out** NYC projects | **MET** | `tests/sra/test_sra_calibration.py` — interleaved out-of-sample split (model never sees the phase it forecasts): **held-out P80 coverage 79.8%** (target ~80%), **Brier 0.251**, **CRPS 95.3 days**, n_test = 203. Forecast = `sra.Empirical` resample of the empirical overrun ratio fit on the training phases. |
| Percentile oracle within tolerance | **MET** | `tests/sra/test_sra_golden.py` — a two-parallel-path discrete network enumerated with `cpm.compute` as the exact oracle; the simulator recovers P50/P80 and per-activity criticality. A 3000-trial differential fuzz confirmed the vectorized pass equals the kernel on 5-day calendars (0 mismatches). |
| Driver attribution names the driving paths | **MET** | `tests/sra/test_sra_attribution.py` — a dominant-path network ranks that path's activities as the top drivers (criticality × duration-sensitivity); balanced parallel paths share attribution. |
| Convergence + reproducibility | **MET** | Monte-Carlo error shrinks ~1/√N; fixed seed ⇒ bit-reproducible; Gaussian copula recovers a target Σ within tolerance (`tests/sra/test_sra_property.py`). |
| Bayesian update == numerical; conjugacy | **MET** | `tests/bayes/` — closed-form NIG posterior matches a numpy grid-integration oracle; sequential updating equals batch to machine precision; posterior-predictive integrates to 1. |
| ES matches the Lipke oracle | **MET** | `tests/evm/test_evm_golden.py` — ES via PV-curve interpolation (ES=4.5), SV(t)/SPI(t)/IEAC(t); the headline ES advantage (a late finish shows cost SV=0/SPI=1 while SV(t)=−2/SPI(t)<1). |
| Coverage on core engine modules ≥ 90% | **MET** | sra 98%, bayes 100%, evm 93%, cpm 97%, dcma 100%. |
| Performance budgets | **MET** | SRA 10k×5k ≈ 2 s (< 30 s); other budgets above. |

Independent code-reviews: **SRA PASS** (a real divergence — constraint dates on a non-working day
under a non-continuous calendar — was found by differential fuzzing and fixed in `0d9b5d6`, with a
committed 5-day parity golden and a 3000-trial re-verification), **Bayesian PASS**, **EVM PASS**.

**Gate: PASS** (pending Cowork sign-off).

## Open gaps / risks (carried forward)
- **Correlated duration sampling inside `simulate` is deferred** (`NotImplementedError`). The
  `gaussian_copula` building block is implemented and tested (incl. non-PD clipping); wiring the
  per-marginal inverse-CDF is the natural next step — it needs `erfinv`, absent without scipy
  (scipy is intentionally not a dependency). The independent-margin path is fully exercised.
- **Multi-calendar SRA** is rejected (`NotImplementedError`); the vectorized fast path requires a
  single shared calendar (true for all current fixtures + the benchmark). A per-iteration fallback
  is the follow-up.
- **Bayesian `predictive` has no guard for a degenerate weak prior** (κ=0 / α≤1 → division-by-zero
  or infinite-variance predictive). It raises rather than misleading; input validation is a
  non-blocking follow-up (the reviewer flagged it).
- **EVM long-form IEAC(t) variants** not implemented (the DoD requires only `IEAC(t)=PD/SPI(t)`,
  which is golden-tested); add if a forecast view needs them.
- **NYC calibration is project-phase level** (planned vs actual phase dates), not full activity
  networks — the dataset has no per-project CPM logic. It validates the *duration-distribution*
  forecasting that the SRA samples per activity, which is the calibratable claim from public data.
- From Phase 1.5 (still open): **ALAP enforcement** and **working-day CPL for multi-calendar CPLI**.
- **Physical-progress EV** (installed quantities) awaits Phase 4 reality capture; EVM consumes a
  supplied PV/EV/AC curve today.

## Disclosed test edits during GREEN (none weakened an assertion)
- **SRA:** `0992e79` and `a76eccc` are *additive* tests (constraint-aware parity, SS/FF/SF
  relationship types, edge guards, and the non-continuous-calendar parity that exposed the snap
  bug). `0d9b5d6` fixed the implementation; no committed test was modified to pass. A `Triangular`
  degenerate-input guard (low==high point mass) was added — handling a valid Hypothesis-reachable
  input, not weakening a test.
- **Bayesian:** `5af0294` appended two coverage tests (predictive sampler moments, empty-observation
  update); the RED golden/contract files are byte-unchanged.
- **EVM:** the implementation commit touched no test files.
- Independently confirmed by the three code-reviews; TDD discipline held throughout.

## Cowork verification
**VERIFIED — Milestone M2: PASS.** Signed off by Cowork, 2026-06-01.

Method: read this report; read `tests/sra/test_sra_calibration.py` in full; confirmed the deferrals
raise `NotImplementedError` (`sra.py` — multi-calendar + correlation); reviewed the SRA test-edit
disclosures. Verified by inspection (audit env lacks Docker/JDK to re-execute).

Findings:
- **The NYC calibration is a legitimate held-out backtest.** Train/test interleaved (every 4th phase
  held out, ~25%); the P80 quantile and on-time probability are fit on TRAIN ratios only and evaluated
  on TEST phases — no leakage. Metrics correctly defined: P80 coverage = fraction of held-out
  actual/planned ratios ≤ the train P80 (**79.8%**, band 72–88%); Brier on the binary on-time event
  (**0.251**); CRPS via the standard sorted-ensemble estimator scaled to days (**95.3 d**). n_test ≈ 203
  of 810 real completed NYC phases. The only "tuning" (empirical vs lognormal margin) is disclosed and
  defensible.
- **Honest scope.** The public NYC data is phase-level with no CPM logic, so this validates the
  *duration-distribution* forecasting the SRA samples per activity — not network-level correlated Monte
  Carlo. That is the calibratable claim from public data; network-level calibration on real schedules
  needs partner CPM data (roadmap data strategy) and is future work.
- **Integrity held.** SRA edits were additive (constraint/rel-type/edge coverage + the
  non-continuous-calendar parity that *exposed* a real snap bug, fixed in `0d9b5d6` with a committed
  golden + a 3000-trial reverification == `cpm.compute`, 0 mismatches). Bayesian/EVM edits were additive
  coverage; RED golden/contract files byte-unchanged. ES matches the Lipke oracle (ES=4.5) incl. the
  late-finish advantage; Bayesian closed-form == numerical with exact conjugacy. Perf/coverage all clear.

**Top carry-forward (not an M2 blocker; close before real-network risk claims / Phase 4): wire
correlation into `simulate`.** Durations are sampled *independently* today, which understates tail risk
on real multi-activity networks (correlated drivers / merge bias). The `gaussian_copula` block is tested;
wiring needs an inverse-normal CDF (probit), achievable WITHOUT scipy via a rational approximation
(Acklam / Beasley-Springer-Moro). Recommended as a small **Phase 2.5** closeout before Phase 4. Other
deferrals (multi-calendar SRA, weak-prior guard, IEAC variants, ALAP, multi-calendar CPL,
physical-progress EV) are scheduled and non-blocking.

Phase-3 specs (RCPSP/CP-SAT + leveling, multi-objective Pareto, generative recipes) are written.
**Cleared to start Phase 3.** Roadmap milestone **M3 (delay-narrative) is intentionally deferred** in
favor of Phase 3 per your call; it can be pulled forward after M4.
