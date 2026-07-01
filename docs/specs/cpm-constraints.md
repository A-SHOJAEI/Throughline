# Component: Hard-Constraint Enforcement in the CPM Pass  (Phase 1.5 — gates Phase 2)

## Why this exists / why now
Phase-1 verification confirmed `cpm.py` has **no constraint logic**: the forward/backward pass
ignores date constraints, so dates are only correct for ASAP schedules. This is the root cause of
the looser P6 parity tolerance and the calendar-day CPLI offset. **It must close before the Monte
Carlo engine**, because Monte Carlo runs the CPM pass thousands of times — on any real schedule
with binding constraints, every simulated completion date would be wrong. This is **Step A of
Phase 2** and a hard prerequisite for M2.

## Behavior / interface
Extend the kernel's forward/backward pass to honor `Activity.constraint_type` + `constraint_date`
(already imported, `ea2e9e9`), evaluated in working time on the activity's calendar:

| Constraint | Forward effect | Backward effect | Notes |
|---|---|---|---|
| Start No Earlier Than (SNET) | `ES = max(ES, c)` | — | floors start |
| Finish No Earlier Than (FNET) | `EF = max(EF, c)` → reflow ES | — | floors finish |
| Start No Later Than (SNLT) | — | `LS = min(LS, c)` | can drive negative float |
| Finish No Later Than (FNLT) | — | `LF = min(LF, c)` | can drive negative float |
| Must Start On (MSO) | `ES = c` | `LS = c` | pins start; negative float possible |
| Must Finish On (MFO) | `EF = c` | `LF = c` | pins finish; negative float possible |
| As-Late-As-Possible (ALAP) | (zero-free-float pull) | — | optional; document if deferred |

Constraints may override logic-driven dates and **legitimately produce negative float** — which
DCMA check #7 (negative float = 0%) then surfaces. Document the precedence (constraint vs predecessor
logic) explicitly and keep it in the testable kernel, not UI.

## Locked decisions that apply
ADR 0002 (in-memory integer-indexed network — extend it, keep the ~68 ms budget), ADR 0006
(deterministic dates), ADR 0008 (TDD), ADR 0001 (no baseline mutation).

## Tests to write FIRST
- **golden:** one hand-worked case per constraint type with ES/EF/LS/LF/TF computed by hand,
  including: an SNET that delays a downstream chain; an **MFO earlier than the logic finish that
  forces negative float** (assert the exact negative value); a constraint composed with a holiday
  calendar; a non-binding constraint that does NOT change any date.
- **property (Hypothesis):** SNET ⇒ `ES ≥ c` always; MSO ⇒ `ES == c`; MFO ⇒ `EF == c`; adding a
  non-binding constraint leaves all dates unchanged; a binding MFO before logic finish yields
  `TF < 0`.
- **parity (stricter than M1):** re-run the P6 XER parity after enforcement — the within-±1-day
  leaf fraction must **rise from ≥90% toward the constrained activities matching**; set the new bar
  at **≥98%** (and add a parity check on the small committed MS-Project fixtures). Investigate any
  residual and document the cause.
- **contract:** deterministic; never mutates a baseline.
- **benchmark:** recompute still **< 200 ms @ 10k** with constraint handling on.

## Public dataset for validation
A constrained fixture: pick one from `mpxj-samples/` that carries date constraints, or inject MSO/
MFO/SNET into a copy of a committed fixture and document it in `SOURCES.md`.

## Definition of done
Every constraint golden case exact (incl. negative float); P6 parity ≥ 98% within ±1 day; negative
float surfaces correctly to DCMA #7; CPLI/float offset switched to **working days**; perf budget
held; coverage on the kernel ≥ 90%. **This is the gate to begin Monte Carlo.**
