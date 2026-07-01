# Design Brief — Portfolio Rollup

## Job to be done / primary persona
**Executive / Owner / portfolio PM.** See risk across *all* projects at once: which are likely to slip,
where delay exposure concentrates, and where productivity is drifting — to direct attention and resources
without opening each project.

## Data it MUST surface
- Per-project **milestone confidence** from the SRA P-bands (e.g., P80 finish vs the contract milestone),
  as a clear RAG status.
- **Delay exposure** aggregated by project / package / trade (where the risk is concentrated).
- **Productivity drift** trend (improving / worsening).
- A portfolio summary: how many projects at risk, total exposure, biggest movers since the last snapshot.
- An explicit **as-of date** — this is a projection over **immutable snapshots**, not a live recompute.

## States
- **empty** — no projects; **loading**; **error**.
- **dense** — many projects: sort/filter by risk/exposure so the at-risk few surface first.
- **low-confidence** — wide P-bands shown honestly (a project with little progress is uncertain, say so).

## Make the AI legible
Every portfolio number rolls up from per-project forecasts — drill into a project to see its dashboard and
the drivers behind its band. Show the snapshot's as-of date (not "live"). Exposure traces to the specific
projects/packages driving it.

## Interactions
Sort/filter by risk / exposure / trade; click a project → its forecast-risk dashboard; toggle the as-of
snapshot date to see the trend.

## Out of scope
Editing schedules; cross-project resource leveling (later); any live solver recompute (it's a read
projection over snapshots).
