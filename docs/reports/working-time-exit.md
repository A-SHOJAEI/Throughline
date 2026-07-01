# A5 Exit Report — Working-Time Everywhere

Phase A, component A5 (Throughline Autonomous Build Runbook §3). Every schedule metric that compares two
dates is now measured in **working time under the governing calendar**, closing the documented
calendar-day-CPL refinement and the calendar-day PV/EVM S-curve. Strict TDD; dual self-review gate.

## What changed
- **`cpm`** exposes public `working_days_between(calendar, a, b)`, `signed_working_days_between`, and
  `add_working_days` over the kernel's existing calendar traversal (`calendar=None` ⇒ continuous default).
- **`dcma` CPLI** measures the critical-path length in **working days** under the critical-path calendar
  (`_critical_path_calendar`), so `CPLI = (CPL + CP_float)/CPL` is unit-consistent (both working days).
- **`api._planned_value_curve`** periodizes by **working-day period** from the data date, phasing **every**
  activity's earning window on the **one project axis** (real ES/EF come from the kernel under each
  activity's own calendar; the curve time-phases them) — so multi-calendar S-curves don't saturate early.
- `_add_working_days` guarded against an all-non-working calendar.

## Commits
`6a0ae51` test RED · `42af6dc` feat GREEN · `<this>` test RED (multi-calendar PV) + fix (review #1/#4/#5)
+ `docs:` spec. (Hashes are the working-time commits on `main`.)

## Acceptance numbers (real, measured)
| Metric | Result |
|---|---|
| CPLI calendar-invariance (5-day vs continuous, deadline 2 wd late) | **0.800 == 0.800** (working-time correct) |
| Old calendar-day CPLI (would-be, the bug) | 5-day **0.857** ≠ continuous **0.800** → the golden discriminates |
| CPLI hand-derived oracle (5-day fixture) | CPL = **10 wd** (cal span 14), CP float −2 → CPLI **0.800**; dcma returns exactly this |
| PV multi-calendar phasing | A1 begins earning at project-axis period **7** (real ES); buggy own-calendar axis would start at **5** |
| PV continuous-vs-5-day period parity | equal period count + equal total budget; old calendar-day curve would be longer (15 vs 11) |
| No-leakage property (Hypothesis) | bounds + antisymmetry + continuous-parity + add/count round-trip — **200 / 100 / 150 examples** pass |
| Coverage (touched modules) | `cpm.py` **98%**, `dcma.py` **98%**, `api.py` **96%** (all ≥90% gate) |
| Full functional suite | **328 passed, 1 skipped** (`-m "not benchmark"`); no regression |

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** on finding #1 (PV curve mixed two calendar axes on
  multi-calendar projects → corrupted interior SV/SPI/ES). Fixed TDD-first (multi-calendar golden RED →
  phase every activity on the project axis). Re-review: **PASS** ("finding #1 RESOLVED … the new golden is
  genuinely discriminating and not vacuous").
- **verifier (falsification):** **GATE HOLDS** — reconstructed the old calendar-day code by hand
  (CPLI 0.857 ≠ 0.800; PV lengths 15 ≠ 11), confirmed the oracle matches an independent hand-derivation
  (CPL = 10, CPLI = 0.800), git-proved **no existing test was weakened** (only additions since the RED
  commit), and confirmed coverage ≥90% with the new lines exercised.
- **Self-gating rule:** (dual-subagent PASS) ∧ (every acceptance threshold met) ∧ (no weakened test) — **met.**

## Disclosed corrections (none weakened a guarantee)
- The first multi-calendar PV oracle asserted full-budget at the very last period; corrected because
  `project_finish` is the EF *instant* (a few continuous-axis days after the last working day when the
  activity's calendar skips a weekend). The corrected assertion pins A1's earning **start** to its real ES
  on the project axis — strictly more discriminating, not weaker.

## Accepted limitations (documented, not blockers)
- The "governing calendar" is `project.calendars[0]` (CPLI: the critical-path activities' shared calendar
  with first-activity fallback). Exact for single-calendar / one-dominant-calendar projects (the common
  case). A critical path spanning **several different** calendars uses one working-day axis as an
  approximation — a documented refinement (spec §"governing-calendar selection").
- The `/metrics` `at` parameter is a **working-day** period index on non-7-day calendars (intended).
- Real-XER working-calendar parity is cross-checked in **A3** (MPXJ import) once a working-calendar
  fixture lands.

**Gate: A5 — PASS.**
