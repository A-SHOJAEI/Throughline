# Design Brief — Gantt / Network View

## Job to be done / primary persona
**Scheduler.** See and navigate the logic-rich network; spot the critical and near-critical paths;
compare the current schedule against the baseline. The working surface they live in daily.

## Data it MUST surface
- Activities: id, name, start/finish, duration, and **signed total float** (the kernel marks
  **critical = TF ≤ 0**; binding-constraint activities can be negative — show it).
- Relationships as links: **FS / SS / FF / SF** with lag.
- WBS grouping (collapsible); calendars (non-working days shaded); hard-constraint markers (MSO / MFO /
  SNET / FNLT).
- **Baseline bars vs current bars** on the same row; **critical + near-critical** paths visually distinct.

## States
- **empty** — no schedule imported.
- **loading** — large import in progress.
- **error** — import/parse failure.
- **dense (the hard one)** — **10,000+ activities**: virtualization and WBS roll-up/collapse are
  mandatory. The design must show how the view stays legible and responsive at that scale (summary bars,
  progressive disclosure), not a 10k-row wall.

## Make the AI legible
Critical / near-critical paths are immediately distinguishable; where a hard constraint forces negative
float, surface the conflict explicitly (don't hide it); the baseline-vs-current difference is obvious at
a glance.

## Interactions
Collapse/expand WBS; filter (trade / zone / critical-only); click an activity → details + which driving
path(s) it belongs to; jump here from a dashboard driver and have the activity highlighted.

## Out of scope
Drag-to-edit logic / manual or NL authoring (deferred); the Gantt engine choice (Bryntum) is an impl
detail for Claude Code; the 3D BIM overlay (Phase 4).
