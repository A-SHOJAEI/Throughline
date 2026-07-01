# Component: Deterministic CPM Kernel (calendar-aware)  (Roadmap Phase 1, §7.1)

## Purpose
The deterministic schedule-arithmetic engine: forward/backward pass over the activity network
with FS/SS/FF/SF relationships, integer lags, and per-activity calendars; total/free float;
multiple and near-critical paths; and a baseline-vs-current diff. This is a product-defining
core — it must be exact, fast, and independently testable, never buried in UI or solver code.

## Behavior / interface
- Load a network from the canonical model (Phase 0) into an **in-memory graph** (ADR 0002).
  Use NetworkX only as a helper for topological ordering / longest-path utilities — the
  arithmetic itself is a custom, explicit kernel.
- API (suggested): `forward_pass(net) -> {activity: (ES, EF)}`; `backward_pass(net, deadline)`;
  `floats(net) -> {activity: (total_float, free_float)}`; `critical_paths(net) -> [[activity]]`;
  `near_critical(net, threshold_days) -> [activity]`; `diff(baseline, current) -> ChangeSet`.
- **Calendar-aware arithmetic is the hard part.** Every date `+`/`-` goes through a
  "next valid working instant" operator that composes project/resource/activity calendars
  (Primavera resolution order). Lags apply on the relationship's calendar.
- Relationship math (working time):
  - Forward `ES_j = max over preds`: FS `EF_i+lag`; SS `ES_i+lag`; FF `EF_i+lag-d_j`; SF `ES_i+lag-d_j`.
  - Backward `LF_j = min over succs`: FS `LS_k-lag`; SS `LS_k-lag+d_j`; FF `LF_k-lag`; SF `LF_k-lag+d_j`.
  - `TF = LS-ES`; `FF = min(ES_succ - EF - lag)` (FS); critical ⇔ `TF = 0`.

## Locked decisions that apply
ADR 0002 (in-memory graph, no graph DB), ADR 0001 (reads baselines/forecast copies, never
mutates a baseline), ADR 0008 (TDD), ADR 0006 (deterministic math owns dates).

## Tests to write FIRST
- **golden:** hand-worked networks covering EACH relationship type × calendar, asserting
  ES/EF/LS/LF/TF/FF **to the working day**. Include: a canonical textbook AON example with
  published values; positive- and negative-lag cases; an activity calendar with a holiday and a
  weekend that shifts dependent dates; a network with two simultaneous critical paths.
- **property (Hypothesis)** over generated valid networks:
  - `EF = ES + duration` measured in *working* time under the activity's calendar;
  - `TF ≥ 0` for every unconstrained activity; every critical activity has `TF = 0`;
  - forward and backward passes agree on overall project length;
  - cycles are rejected; lag-inversion symmetry holds (swapping pred/succ + adjusting type).
- **contract:** the kernel never mutates a `BaselineVersion` (operates on a forecast/working
  copy); identical input ⇒ identical output (determinism); output carries provenance.
- **parity (calibration):** on the committed public fixtures imported in Phase 0, the kernel's
  computed start/finish dates match the source schedule's stored dates within working-day
  tolerance (CPM parity with P6/MSP). This is the headline trust test for Phase 1.
- **benchmark:** full recompute **< 200 ms @ 10k activities**; near-critical scan within budget.

## Public dataset for validation
Committed Phase-0 fixtures (e.g. the 55-task Engineering-Community XER) for parity; synthetic
networks from the test-data factory (Roadmap §4.3) for property tests.

## Performance budget
CPM recompute < 200 ms @ 10k activities; near-critical (threshold) scan < 100 ms @ 10k.

## Definition of done
Date parity with P6/MSP on all committed fixtures (working-day tolerance); all golden/property/
contract tests green; benchmark within budget; coverage on the kernel ≥ 90%.
