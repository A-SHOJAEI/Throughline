# Component: Working-Time Everywhere  (Phase A5 — calendar-correct metrics)

## Purpose
Every schedule metric that compares two dates must be measured in **working time under the governing
calendar**, never raw calendar days. The CPM kernel already computes float and dates in working time;
the remaining leakage sites are **CPLI** (DCMA-14) and the **planned-value / EVM S-curve**, both of which
currently use `(b - a).days`. On a continuous (7-day) calendar working-days == calendar-days, so the
existing fixtures are unaffected; on a real 5-day (or 6-day, or holiday-excepted) calendar the calendar-day
versions are wrong. This component closes that gap and locks it with a no-leakage property test.

## Locked decisions that apply
ADR 0006 (DCMA-14 + EVM/ES are first-class and tested against published/▼working-time-correct values),
ADR 0002 (the engine owns the math). No ADR conflict — this is a correctness refinement.

## Behavior / interface
- **Public calendar helpers (cpm).** Expose `working_days_between(calendar, a, b) -> int` (0 if `b <= a`)
  and `signed_working_days_between(calendar, a, b) -> int` (negative if `b < a`), wrapping the existing
  internal `_cal_spec` + traversal. `calendar=None` ⇒ the continuous default (every day works), so the
  helpers reduce to `(b - a).days` and nothing regresses.
- **CPLI in working days (dcma).** `CPL` = the critical-path length measured in **working days** from the
  project's earliest start to the project finish under the **critical-path calendar** (the calendar shared
  by the critical-path activities; if they share one, use it — the overwhelmingly common case). CPLI =
  `(CPL + CP_total_float) / CPL` with both terms in working days (CP_total_float is already working-day
  signed float from the kernel). Unit-consistent. On a continuous calendar CPL == the calendar-day span,
  so the published-threshold tests are unchanged.
- **Planned-value curve in working-day periods (api).** The PV S-curve is indexed by **working-day
  period** from the data date (not calendar day): the period axis AND every activity's earning window are
  measured on **one governing project calendar**, so a multi-calendar schedule's curve does not saturate
  early. Each activity's real ES/EF dates still come from the kernel under the activity's own calendar;
  the curve then *time-phases* those dates onto the project axis (standard EVM project-level phasing).
  `t` ranges over working-day periods to the project finish; Earned Schedule and the `/metrics` `at`/period
  alignment consume the same periodization. On a continuous calendar this is identical to today.
  - **Governing-calendar selection (documented assumption).** The "project calendar" is
    `project.calendars[0]` (the project's default/first calendar); the CPLI CPL uses the critical-path
    activities' shared calendar, falling back to the first activity's. For the common single-calendar (or
    one-dominant-calendar) project this is exact. A project whose *critical path itself spans several
    different calendars* is a documented refinement (a single working-day axis is an approximation there);
    the `/metrics` `at` parameter is a **working-day** period index on non-7-day calendars (intended).

## Tests to write FIRST
- **golden — CPLI:** a 5-day-workweek chain whose critical path spans weekends → CPLI computed in working
  days to a hand-worked value; the calendar-day formula would give a *different* number (the test
  discriminates). A continuous-calendar control reproduces the existing value (no regression).
- **golden — PV/EVM curve:** a 5-day-calendar project → the PV curve advances only on working days (no
  credit accrues across a weekend) and the period count equals the working-day span; a continuous-calendar
  control matches today's curve.
- **property (Hypothesis) — no calendar-day leakage:** over random workweek masks + random
  start dates and durations: (a) `working_days_between(cal, ES, EF)` of a single activity equals its
  duration (kernel invariant); (b) `working_days_between` ≤ the calendar-day span and ≥ 0; (c) on a
  continuous calendar `working_days_between == (b-a).days` (parity); (d) CPLI is **invariant** to inserting
  non-working days into the calendar (a schedule and its weekend-padded equivalent give the same CPLI) —
  the direct statement of "no calendar-day leakage."
- **contract:** existing DCMA + EVM/metrics suites stay green (continuous-calendar parity).

## Definition of done
CPLI and the PV/EVM curve are working-time-correct on non-7-day calendars (golden + property proven);
the continuous-calendar fixtures are unchanged (no regression); coverage on the touched code stays ≥90%;
the no-calendar-day-leakage property holds over randomized calendars. (Real-XER parity is cross-checked in
A3 once the MPXJ import lands a working-calendar fixture.)
