# Component: DCMA-14 + GAO Schedule-Health Validator  (Roadmap Phase 1, §7.2)

## Purpose
Objective schedule-quality checks that run on every saved schedule: the 14 DCMA metrics with
fixed canonical thresholds, plus a GAO 10-best-practices summary. Each check reports a value,
pass/fail, and the offending activities — the basis of the "schedule health" the product sells.
Treated as a hygiene baseline, not proof of quality (ADR 0006).

## Behavior / interface
- `assess(net) -> HealthReport` where `HealthReport` lists, per check, `(value, threshold,
  pass, offenders[])`, plus an overall summary and a GAO best-practices rollup.
- Consumes the CPM kernel's float/critical-path output; reads schedule + (optional) resource
  and baseline data.

### The 14 checks and canonical thresholds (pin these in a test so they can't drift)
1. Logic (missing pred/succ) ≤ 5% · 2. Leads (negative lag) = 0% · 3. Lags ≤ 5% ·
4. Relationship types: FS ≥ 90% · 5. Hard constraints ≤ 5% · 6. High float (>44 working days)
≤ 5% · 7. Negative float = 0% · 8. High duration (>44 working days) ≤ 5% · 9. Invalid dates
(forecast in past / actual in future) = 0 · 10. Resources assigned = 100% (if resource-loaded)
· 11. Missed tasks ≤ 5% · 12. **CPLI ≥ 0.95** · 13. **BEI ≥ 0.95** · 14. Critical-path test passes.
- `CPLI = (Critical Path Length + Critical Path Total Float) / Critical Path Length`.
- `BEI = tasks actually completed ÷ tasks baseline-scheduled to complete by the status date`.

## Locked decisions that apply
ADR 0006 (compliance first-class; thresholds fixed), ADR 0008 (TDD), ADR 0001 (read-only on
baseline). Depends on the CPM kernel.

## Tests to write FIRST
- **golden:** annotated reference schedules with known metric values — assert each metric and
  pass/fail matches a hand-scored answer. Include a deliberately-bad schedule (injected missing
  logic, leads, lag abuse, negative float, dangling activities) that trips each fail condition,
  built with the test-data factory's defect injector (Roadmap §4.3: 10% missing logic, 5%
  spurious lags, 2% invalid dates).
- **property (Hypothesis):** percentages ∈ [0,100]; offender counts ≤ total activities;
  `CPLI, BEI ≥ 0`; a fully clean synthetic schedule passes all 14; adding a defect flips exactly
  the corresponding check.
- **contract:** thresholds equal the canonical values above (a pinned test fails if any value is
  silently changed); the report carries provenance (which activities, which rule, when).
- **benchmark:** assess a 10k-activity schedule within budget.

## Public dataset for validation
Imported public fixtures (real-world health profile) + synthetic clean/defective schedules for
deterministic per-check coverage.

## Performance budget
Full 14-point assessment < 500 ms @ 10k activities (after CPM is computed).

## Definition of done
Every check matches hand-scored references on clean and defective fixtures; thresholds pinned by
test; GAO summary produced; coverage on the validator ≥ 90%. Gate = **Milestone M1**.
