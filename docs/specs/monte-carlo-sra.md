# Component: Monte Carlo Schedule Risk Analysis + Driver Attribution  (Roadmap Phase 2, §7.3)

## Purpose
The wedge's core value: a probabilistic completion forecast (P10/P50/P80/P90) from Monte Carlo
over the CPM network, with correlated/risk-driven durations, per-activity criticality, sensitivity
(tornado), and **explainable driver attribution** — naming the activities/paths/trades that drive
the P80, not just the number. Requires the constraint-aware CPM kernel (Phase 1.5).

## Behavior / interface
- `simulate(net, dists, n=10_000, seed=...) -> SraResult`: sample each activity duration from its
  distribution (**triangular, beta-PERT, lognormal, empirical**), run the (constraint-aware) CPM
  forward pass per iteration, collect the finish distribution → percentiles (P10/P50/P80/P90).
- **Criticality index** `CI_j = (1/N) Σ 1{j on critical path in iteration s}`.
- **Correlation:** Gaussian copula `u~N(0,Σ) → F_j^{-1}(Φ(u_j))`, and/or **risk-driver sampling**
  (sample shared drivers — weather, design churn, labor — first, then derive correlated activity
  impacts). Independent durations are usually wrong (Hulett).
- **Driver attribution:** decompose the P80 (and the shift vs the deterministic/baseline finish)
  into top contributors using criticality × duration-sensitivity (cruciality / correlation of
  activity duration with project finish). Output a ranked, evidence-linked list.
- Reuse the materialized integer-indexed network (ADR 0002); fixed seeds; support incremental rerun
  (resample only activities whose distribution changed — feeds Phase-4 continuous reforecast).

## Locked decisions that apply
ADR 0002 (fast in-memory pass), ADR 0006, ADR 0008; depends on `cpm.py` **with constraints**.

## Tests to write FIRST
- **golden / oracle:** a tiny network whose completion distribution is computable by hand or by
  exhaustive enumeration (e.g., two parallel paths with discrete duration outcomes) — assert
  P50/P80 within tolerance; criticality matches the enumerated probabilities.
- **property (Hypothesis):** `P10 ≤ P50 ≤ P80 ≤ P90` every run; `CI_j ∈ [0,1]`; fixed seed ⇒
  bit-reproducible; the Gaussian copula recovers the target Σ within tolerance; Monte Carlo standard
  error shrinks ~`1/√N` (convergence).
- **calibration (the M2 headline):** backtest on the **NYC public dataset** — for completed projects,
  the P80 forecast should cover ≈80% of actual finishes; report **Brier score** and **CRPS**; gate
  against regression.
- **attribution:** on a network with one dominant path, attribution ranks that path's activities as
  the top drivers; on balanced parallel paths, contributions are shared appropriately.
- **benchmark:** 10k iterations × 5k-activity network **< 30 s**; incremental rerun materially faster.

## Public dataset for validation
NYC Open Data — **Capital Project Schedules and Budgets** (planned vs actual, real projects):
https://data.cityofnewyork.us/Housing-Development/Capital-Project-Schedules-and-Budgets/2xh6-psuq
Synthetic networks (test-data factory) for property/attribution tests.

## Performance budget
10k iterations × 5k activities < 30 s; percentiles + criticality in the same pass.

## Definition of done
Percentile oracle within tolerance; **documented Brier/CRPS + P80 hit-rate on held-out NYC projects**;
attribution validated; convergence + reproducibility proven; coverage ≥ 90%. Contributes to **M2**.
