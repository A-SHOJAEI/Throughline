# Component: Continuous Re-Forecast Orchestrator  (Phase 4, part 2 — §6.5.4)  → Milestone M5

## Purpose
Close the loop: convert accepted progress into updated actuals + remaining durations + revised
productivity, then recompute the deterministic **and** probabilistic forecasts — so the forecast stays
anchored to what's actually being built, explainably, **without ever touching the contractual baseline.**
This is the platform's headline differentiator made whole.

## Behavior / interface
- Pipeline: accepted `ProgressObservation` → update activity %C + remaining duration
  (`RD_a = (1 − %C_a) · BaselineDuration_a / SPI(t)_a`) → **Bayesian NIG** posterior update on the
  activity-class duration (`bayes.py`) → recompute **CPM** (`cpm.py`, constraint-aware) → **incremental
  Monte Carlo** (`sra.py` — resample only activities whose posterior moved by > ε KL) → publish P50/P80 +
  **driver attribution** → on a threshold breach, alert + auto-draft a narrative (`narrative.py`, through
  the M3 validator + HITL).
- **Forecast-only (ADR 0001):** updates create **forecast versions**; the approved baseline is never
  auto-rebaselined. Re-baseline is a separate, logged, multi-approval event.
- HITL review queue for low-confidence detections; **BCF emission** for deviations (the `Issue` entity).
- Adaptive cadence; incremental rerun, not a full recompute per capture.

## Locked decisions that apply
ADR 0001 (forecast-only; baseline immutable; re-baseline = governed event), ADR 0005 (auto-narrative goes
through the validator + human approval), ADR 0008.

## Tests to write FIRST
- **loop test (headline, public-data):** on **synthetic ground-truth** projects (the test-data factory
  simulates productivity, disruption, rework, and perception noise over public IFC), the reforecaster's
  P50 **converges to the known as-built finish** within tolerance; the baseline is **provably untouched**
  (contract).
- **property (Hypothesis):** incremental Monte Carlo == full recompute within tolerance (resample-only
  correctness); RD is monotonic in %C; only changed-posterior activities are resampled.
- **contract:** never mutates the baseline (forecast versions only); re-baseline requires N approvals;
  every published forecast carries provenance back to the observations that moved it; the auto-narrative
  passes the M3 faithfulness validator + HITL.
- **benchmark:** an incremental reforecast is materially faster than a full recompute.

## Public data for validation
Synthetic progress over the committed public IFC + schedule fixtures; mapping accuracy is validated in
`reality-capture-mapping.md`; the Bayesian/SRA engines are already M2-verified.

## Definition of done
The loop recovers the synthetic ground-truth finish within tolerance; the baseline is provably untouched;
incremental == full within tolerance; the auto-narrative is gated (M3); coverage ≥ 90%. **Gate = M5.**
