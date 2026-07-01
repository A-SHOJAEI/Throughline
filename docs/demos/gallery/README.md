# Platform capability gallery

Accurate, meaningful visuals of **each engine segment**, generated from **real engine runs** — no hand-drawn
mockups. Regenerate everything with:

```bash
python scripts/build_gallery.py
```

Every figure reconciles to the engine result that produced it; the report package below is exactly what the
product emits from the deterministic engine.

## Figures

| File | Segment | What it shows (real output) |
|---|---|---|
| `gantt.png` | **CPM / critical path** | Phased network (MOB→EXC→FND→STR→{ENV∥MEP}→CX); critical path in red, Envelope carries float (blue); finish 58 wd |
| `evm_scurve.png` | **EVM / Earned Schedule** | PV/EV/AC cost-schedule S-curve — EV below PV (behind schedule), AC above EV (over cost) |
| `sra_tornado.png` | **Schedule-risk analysis** | Monte-Carlo risk drivers ranked by criticality×sensitivity — Structure dominates, then MEP |
| `capture_pointcloud.png` | **Reality capture → detection** | The scanned elements colored by the real `capture.detect` state (verified / installed / defective / not-installed) |
| `capture_loop.png` | **Defect → rework → re-forecast** | Detected-state counts + zone-4 %C (60%), and the human-gated rework's forecast-only slip (P80 52→53, baseline untouched) |
| `capture_loop.gif` | **The loop, animated** | The 5 steps: scan → detect → defect → human approval → re-forecast + validated narrative |

## The product's own report package — `reports/` (generated, not committed)

`python scripts/build_gallery.py` also writes the monthly deliverables the platform generates from one run,
in the formats a PMO actually uses (PDF for review, DOCX for editing, XLSX for the look-aheads). These office
binaries are regenerable + don't render on GitHub, so they're git-ignored — run the script to produce them:

- `dcma-14-health.{pdf,docx}` — the 14-point schedule-quality assessment
- `evm-earned-schedule.{pdf,docx}` — EVM/ES metrics + the embedded S-curve
- `sra-criticality.{pdf,docx}` — risk drivers + P50/P80 finish dates
- `lookahead-{1,3,6}wk.{pdf,docx,xlsx}` — nested short-interval look-aheads
- `delay-narrative.{pdf,docx}` — a forensic variance narrative (AACE method, every figure cited)

## Perception models

The CV models ship their own visual demo in the **construction-perception** repo
(`demo/contact_sheets/`): 6-panel scan→prediction→ground-truth→error→BIM-aligned contact sheets for SLABIM
(scan↔BIM, door/column beat) and Rohbau3D (18-class), each labelled with its real per-scene metrics.

## Live UI — real screenshots + screencast (`ui/`)

Captured from the **actual React/TS workspace** rendering live API data — headless, via
`python scripts/capture_ui.py` (serves the built `ui/dist` + the in-memory API on one origin, seeds the
Demo Tower, drives headless Chromium). No Docker/node needed.

| File (`ui/`) | View |
|---|---|
| `schedule.png` | Gantt / network — the 7-activity Demo Tower, **critical path in red, Envelope carries +3 wd float** |
| `forecast.png` | Forecast & risk — P50/P80/P90 finish, SPI(t)/SV(t), finish-date probability, driver attribution |
| `portfolio.png` | Portfolio roll-up — milestone confidence, delay exposure, productivity drift per project |
| `flowline.png` | Flowline / LBMS — location-based schedule |
| `narrative.png` | Delay-narrative review — the cited-figures + human-approval gate |
| `baselines.png`, `reports.png`, `status_update.png` | Baseline register, report exports, status-update cycle |
| `walkthrough.gif` | 8-view animated walkthrough (renders inline) |
| `walkthrough.webm` | full screencast of the same walkthrough |

These are the same engine outputs as the figures above, shown in the shipping UI. (In a normal deployment the
UI + API + Postgres come up with `docker compose up`; the capture script reproduces it headlessly for CI.)
