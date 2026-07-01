# Throughline — Web app UI kit

A high-fidelity, interactive recreation of the **Throughline controls workspace** — the desktop web client where schedulers, controls engineers, and PMs work the schedule. Built with React (inline Babel) against the real backend's vocabulary (Activity / Relationship / DCMA HealthReport / ForecastVersion / Narrative). It is a *cosmetic* recreation: visuals and interactions are real, the engines are mocked.

## Run it
Open `index.html`. It loads IBM Plex + Lucide + React from CDN, the design tokens from `../../colors_and_type.css`, then the kit scripts. Use the left nav to move between the five core screens; the persona switcher and most controls are live; "Run forecast", search, etc. are cosmetic.

## Screens
| Screen | File | What it shows |
|---|---|---|
| **Schedule** | `screen_schedule.jsx` + `screen_flowline.jsx` | Gantt (critical path, float trail, negative-float overrun, data-date line, milestones), a **Network** PERT logic diagram (FS/SS/FF/SF edges, lag labels, critical path), and the full **Flowline / LBMS** view (planned-vs-actual production lines, engine-flagged collisions / continuity breaks / slippage, trade & level filtering). |
| **Schedule health** | `screen_health.jsx` | The DCMA-14 assessment (exact check names + thresholds from `dcma.py`) and the GAO 4-category rollup. |
| **Forecast & risk** (flagship) | `screen_forecast.jsx` | P50/P80/P90 finish tiles, the finish-date probability distribution, and **driver attribution** — the "why did the date move" view. |
| **Baseline compare** | `screen_baseline.jsx` | The `cpm.diff()` of approved baseline (read-only) vs. current: added / removed / shifted / logic / duration / constraint changes grouped by WBS, with finish-date and critical-path **movers** highlighted. |
| **Optioneering** | `screen_optioneering.jsx` | What-if scenarios on a time/cost/resource **Pareto** scatter, with promote-to-forecast (DCMA-gated). |
| **Portfolio** | `screen_portfolio.jsx` | Cross-project rollup (Workspace > Portfolio): RAG milestone confidence from SRA P-bands, delay-exposure-by-package, productivity drift, and an as-of snapshot toggle. A read projection over immutable snapshots. |
| **Narrative** | `screen_narrative.jsx` | The evidence-cited variance narrative: method label, serif prose with inline citations, the **faithfulness gate** (hallucination rate, claim reconciliation), agent audit trail, and the **human-approval** action. |

## Components (`ui.jsx`)
`Icon` (Lucide), `Button`, `Badge`, `StatusDot`, `Card`, `MetricTile`, `TradeChip`, `CriticalityChip` (heat scale), `Mono`, `Eyebrow`, `Segmented`. Shell lives in `shell.jsx` (`AppShell`, `Logo`, sidebar nav + top bar). Mock data is in `data.js` (`window.TL`).

## Conventions worth copying
- **Every number is mono + tabular.** Dates, floats, percentiles, CIs all use `var(--font-mono)` with `tabular-nums slashed-zero`.
- **Color is signal.** Critical path = `--crit`; negative float = `--negfloat`; health = ok/warn/bad; criticality = heat scale; trades = categorical.
- **Borders over float.** Cards are flat with a 1px border + `--shadow-1`; real elevation is reserved for overlays.
- **Sentence case** everywhere except the **mono uppercase eyebrow** label.
- **Provenance is visible.** Forecasts cite their run; narratives cite evidence and gate on human approval; nothing mutates a baseline.

## Theming
Light is primary; a **dark theme** ships as token overrides in `colors_and_type.css` (`[data-theme="dark"]`), including re-tuned semantic tints so health/critical/float fills don't glare on dark surfaces. The top-bar moon/sun button toggles it; the choice persists to `localStorage` and is applied via `data-theme` on `<html>`.

## Notes / shortcuts
- Multi-file React: each `*.jsx` exports to `window` via `Object.assign`; style objects are uniquely named per file (no global `styles`).
- Lucide is loaded from CDN and converted per-icon; this is a documented substitution (no icon set existed in the source).
