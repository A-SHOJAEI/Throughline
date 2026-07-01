# Design Brief — Baseline-vs-Current Compare

## Job to be done / primary persona
**Scheduler / Controls Engineer / Owner.** See exactly what changed between the approved baseline and the
current (or forecast) schedule — for change control and, critically, for claim support, where "what was the
plan and what happened to it" is the whole question.

## Data it MUST surface
- The diff (from `cpm.diff()`): **added / removed activities**; **logic changes** (relationship
  added/removed/retyped, lag changed); **date shifts** (start/finish moved, and by how many *working* days);
  **duration changes**; **constraint changes**.
- A summary: N added, N removed, N shifted; and **which changes moved the critical path or the finish date**.
- The baseline shown as a **read-only reference** (immutable — ADR 0001); current/forecast alongside.

## States
- **empty / identical** — no differences (say so clearly); **loading**; **error**.
- **dense** — a large diff: group by WBS and by change type so it's navigable.

## Make the AI legible
Every change is attributed — what changed, by how much, in working days. Changes that moved the finish date
or the critical path are highlighted as the ones that matter. Make it unmistakable the baseline is the
fixed reference and only the current/forecast side moved.

## Interactions
Filter by change type (added / shifted / logic / constraint); group by WBS; click a change → the activities
involved; jump to the Gantt with that change highlighted.

## Out of scope
Editing the schedule; approving a re-baseline (a separate governed, multi-approval action — not done here).
