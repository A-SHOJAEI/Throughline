# Phase 2 — Claude Code prompt pack (probabilistic forecasting & controls analytics)

**Prerequisite:** Milestone **M1 verified — PASS**. Same discipline throughout: tests first,
committed RED and separately; never weaken a test; plan mode for multi-file work; run the
`code-reviewer` subagent before declaring done. **Phase 2 is the wedge's core value** — the
explainable probabilistic forecast — and the first part calibrated on a public dataset (NYC).

> **Ordering note:** Monte Carlo is Step 1 (core value + critical path to the M2 calibration proof).
> Bayesian updating (which feeds Monte Carlo) follows; EVM/Earned-Schedule is independent and slots
> after; calibration is the headline gate. EVM/ES can be pulled earlier if you want a self-contained
> oracle-validated break — it has no dependency on the others.

### Step A — Phase 1.5: hard-constraint enforcement ✅ COMPLETE & Cowork-verified
Gate met: constrained MSPDI parity **100%** (≥98% bar), MFO negative-float golden exact (TF=−2),
`cpm.py` 96% coverage, perf held. Two incidental fixes landed and were verified: a genuinely
constrained fixture (`mspdi-snet-constraints.xml`, 4 SNET, LGPL-2.1) and a real MS-Project
calendar-linking bug (`getEffectiveCalendar()`). **Carry-forward into Phase 2 (non-blocking):**
ALAP enforcement; working-day CPL for multi-calendar CPLI. **Consequence for below:** total float is
now *signed* — the kernel marks **critical = TF ≤ 0**, so Monte Carlo criticality must use that rule.

### Step 1 — Monte Carlo SRA tests, RED
> Read `/docs/specs/monte-carlo-sra.md` and ADR 0002/0006/0008. Write ONLY the tests in `/tests/sra/` — golden/oracle (a tiny enumerable network: assert P50/P80 and per-activity criticality against the exact enumeration), property (Hypothesis: P10≤P50≤P80≤P90; criticality∈[0,1] using the kernel's **critical = TF≤0** rule; fixed seed ⇒ bit-reproducible; Gaussian copula recovers the target Σ within tolerance; Monte-Carlo error ~1/√N), attribution (a dominant-path network ⇒ that path's activities ranked top), contract (determinism + provenance, no baseline mutation), and the **10k iterations × 5k activities < 30 s** benchmark. Do NOT implement. Confirm RED for the right reasons, commit `test(sra): add failing tests per spec`.

### Step 2 — Monte Carlo SRA, GREEN
> Enter plan mode and propose the simulator: reuse the materialized integer-indexed network from `cpm.py` (incl. constraints); duration samplers (triangular / beta-PERT / lognormal / empirical); Gaussian-copula + risk-driver correlation; per-iteration constraint-aware CPM forward pass; criticality (TF≤0), tornado sensitivity, and driver attribution. After I approve, implement in `/src/` until green within the perf budget. Do NOT modify tests. Commit `feat(sra): implement Monte Carlo SRA + driver attribution`. Run `code-reviewer`.

### Step 3 — Bayesian duration update tests, RED
> Read `/docs/specs/bayesian-update.md`. Write ONLY the tests in `/tests/bayes/` — golden (the closed-form NIG posterior equals a slow numerical/MCMC integrator within tolerance on a worked example; assert μ′,κ′,α′,β′), property (posterior variance ≤ prior; more data ⇒ tighter; sequential updates == one batch update; posterior-predictive integrates to 1), contract (provenance on updated params). Confirm RED, commit `test(bayes): add failing tests per spec`.

### Step 4 — Bayesian update, GREEN
> Enter plan mode; implement the NIG conjugate update + Student-t posterior-predictive, exposed as a sampler the SRA consumes per activity class. Implement until green. Do NOT modify tests. Commit `feat(bayes): implement NIG duration updating`. Run `code-reviewer`.

### Step 5 — EVM + Earned Schedule tests, RED
> Read `/docs/specs/evm-earned-schedule.md`. Write ONLY the tests in `/tests/evm/` — golden/oracle reproducing Walt Lipke's published worked examples (ES, SV(t), SPI(t), IEAC(t) from earnedschedule.com), property (cost SV→0 at completion while SV(t)/SPI(t) stay informative; SPI(t)=ES/AT; monotonic cumulative PV/EV), contract (determinism + provenance). Confirm RED, commit `test(evm): add failing tests per spec`.

### Step 6 — EVM + Earned Schedule, GREEN
> Enter plan mode; implement EVM + ES (ES via linear interpolation on the PV curve). Implement until green. Do NOT modify tests. Commit `feat(evm): implement EVM + Earned Schedule (Lipke)`. Run `code-reviewer`.

### Step 7 — Calibration backtest (the M2 headline)
> Download the **NYC Capital Project Schedules and Budgets** dataset (https://data.cityofnewyork.us/Housing-Development/Capital-Project-Schedules-and-Budgets/2xh6-psuq) into `tests/fixtures/committed/` (a small extract + a `SOURCES.md` entry). Write a `calibration` test in `/tests/sra/` that, for completed projects, checks the P80 forecast covers ≈80% of actual finishes and reports **Brier score** + **CRPS**; gate against regression. Commit `test(sra): add NYC calibration backtest`. Make it pass with tuning that does NOT weaken the model (document any tuning).

### Step 8 — Phase-2 gate (Milestone M2)
> Run the full suite + benchmarks (the no-coverage `-m benchmark` CI job covers timing). Draft `/docs/reports/phase-2-exit.md` (playbook template): components + commit hashes, test results, coverage, and the **M2 gate** — calibrated P50/P80 with documented Brier/CRPS + P80 hit-rate on held-out NYC projects; driver attribution naming the driving paths; ES matching the Lipke oracle. List open gaps (physical-progress EV awaits Phase 4; ALAP + multi-calendar CPL from Phase 1.5).

### Then — back to Cowork
Paste the exit report into Cowork to verify **M2**. Decide there: pull the **Phase-5 narrative
generator** forward (auto-drafted, evidence-cited variance narrative on top of these analytics —
high value, no reality capture needed) versus proceeding to **Phase 3** (optimization / generative
scheduling).

---
**Notes**
- Monte Carlo reuses the constraint-aware CPM pass — a constraint-blind simulation would mis-date any
  constrained schedule, which is why Phase 1.5 gated this phase.
- `calibration` and `benchmark` tests run in the no-coverage CI job (Phase-1 Step-A item 1).
- Criticality uses the kernel's signed-float rule (**critical = TF ≤ 0**), so binding-constraint
  activities are correctly counted as critical in the simulation.
