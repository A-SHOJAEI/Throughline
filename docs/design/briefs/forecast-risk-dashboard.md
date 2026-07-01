# Design Brief — Forecast / Risk Dashboard  (the flagship screen)

## Job to be done / primary persona
**Project Controls Engineer** and **PM.** Answer, at a glance and *defensibly*: when will we finish,
how confident are we, and **why is the date moving?** This is the screen that differentiates the
product — it makes the forecast explainable, not a black box.

## Data it MUST surface
- Probabilistic finish: **P50 / P80 / P90** vs the baseline finish and the contract milestone; show the
  uncertainty band, not a single false-precision date.
- The deterministic CPM finish (for reference).
- **Earned Schedule + EVM:** SPI(t), SV(t) (time-based), plus SPI/CPI; trend across status dates.
- **DCMA / GAO health:** an overall score + the specific failing checks (drill to the offenders).
- **Driver attribution (the "why"):** the ranked top driving paths / activities / trades and each one's
  contribution to the P80 (from the SRA). This is the heart of the screen.
- Forecast trend over time (P50/P80 across past status dates) so a slip is visible early.

## States
- **empty** — no forecast yet (prompt to run one).
- **loading** — Monte Carlo is an async job; show it's running, not a frozen screen.
- **error** — failed run.
- **dense** — large project; summarize to the top drivers, don't dump thousands of activities.
- **low-confidence** — a wide P10–P90 band must be shown *honestly* as wide, never hidden behind a
  confident-looking single number.

## Make the AI legible (central requirement)
Every forecast number is traceable: clicking the P80 reveals the driver decomposition (which paths /
activities drive it) and makes clear the numbers come from the deterministic engine, not an opaque model.
Show uncertainty as a band. Link each risk driver to its evidence. Nothing here should feel like "trust me."

## Interactions
Drill into a driving path → highlights it in the Gantt; filter by trade / zone; toggle baseline vs
forecast; "Explain this forecast" → opens the narrative-review screen for the cited write-up.

## Out of scope
Editing the schedule; reality-capture/progress (Phase 4); the actual charting library (impl detail).
