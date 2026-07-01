# Design Brief — LBMS Flowline View

## Job to be done / primary persona
**Scheduler / Superintendent** doing location-based planning. See crew flow through locations over time —
spot trade collisions (two crews in one zone), gaps (waiting), and broken continuity — which an
activity-based Gantt hides.

## Data it MUST surface
- **Location/zone on the Y axis** (the project → building → level → area hierarchy), **time on the X axis**.
- A **flowline per activity/trade** where the **slope = production rate** (units/location per time).
- **Planned vs actual** flowlines on the same chart.
- **Collisions/overlaps** (two trades occupying a zone at once) and **continuity breaks** flagged.
- Zones tie to the *same* location model the reality-capture aggregation uses (one source of locations).

## States
- **empty** — no location-loaded schedule; **loading**; **error**.
- **dense** — many zones × trades: group/collapse by trade or by level so it stays readable.

## Make the AI legible
Slope literally is the production rate (steeper = faster); a flattening actual line vs a steeper planned
line is visible slippage. Collisions and continuity breaks are called out, not left for the eye to find.

## Interactions
Filter by trade / level; click a flowline segment → the activity + zone detail; toggle planned/actual;
jump to the Gantt for the same activity.

## Out of scope
Editing the takt/flow plan; the activity Gantt (separate view); resource leveling.
