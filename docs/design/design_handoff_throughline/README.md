# Handoff: Throughline — design system & app UI kits

## Overview
This bundle is the complete **Throughline** design system and the high-fidelity UI for its two product surfaces:
1. **Web controls workspace** (desktop) — the scheduler / controls-engineer / PM workspace: Forecast & risk dashboard (flagship), Gantt + Network + Flowline schedule views, DCMA-14 / GAO schedule-health report, optioneering (Pareto) explorer, and the evidence-cited variance-narrative review.
2. **Mobile field app** — the superintendent's low-confidence detection **review queue** (offline, image-first).

Throughline is an AI-native construction scheduling & project-control platform. The design language is **engineering-precise / institutional-trust**: calm, dense, gridded, defensible. The product's hard rules are *visible in the UI* and must survive implementation: **baseline immutability** (forecasts/field data never edit an approved baseline), **AI output is always cited + human-approved**, and **color carries meaning** (schedule health, criticality, float).

## About the design files
The files in this bundle are **design references created in HTML/React-via-Babel** — prototypes that show the intended look, layout, and behavior. **They are not production code to copy directly.** The task is to **recreate these designs in the target codebase** using its real stack and patterns.

Per the platform's own ADRs / roadmap the production frontend is **React + TypeScript**, with **Bryntum Gantt** (or equivalent) for the Gantt canvas and **xeokit / IFC.js** for the 3D BIM viewer. Recreate the prototypes as real React+TS components against that stack; do not ship the Babel-in-browser setup. Where a prototype stubs a heavy widget (e.g. the Gantt is hand-drawn here), use the production library but match the visual spec below.

## Fidelity
**High-fidelity.** Colors, typography, spacing, radii, shadows, and interactions are final and intentional. Recreate pixel-accurately using the codebase's component library, pulling exact values from `colors_and_type.css` (the single source of truth for tokens). The hand-rolled charts (probability distribution, tornado, Pareto, flowline, network) define the intended *visual design*; reimplement them with the team's charting/canvas approach.

---

## Design tokens
**`colors_and_type.css` is the canonical token sheet — port it verbatim** (as CSS custom properties, or transform into the team's theme system: Tailwind config, CSS-in-JS theme, design-tokens JSON, etc.). Highlights:

### Color
- **Neutral ramp** (`--n-0 … --n-900`): cool slate, faint blue cast. Canvas `--n-25`, ink `--n-800`.
- **Primary** steel azure `--primary-500 #2A6FDB` (+ 50–900 ramp). Actions, links, selection, the P80 commitment line. Never purple/neon/gradient-decoration.
- **Semantic health:** on-track green `--ok-500 #1F8A5B`, caution amber `--warn-500 #C77D14`, slip red `--bad-500 #C33B29` (+ `-50/-100/-600/-700`).
- **Critical path** `--crit-500 #D1342B` (its own red *thread*, distinct from "fail"), bg `--crit-bg`.
- **Negative float** `--negfloat-500 #8E1D16` — the most severe alarm.
- **Probability scale** `--prob-p10 #C5D8F3 → --prob-p50 → --prob-p80 #2A6FDB → --prob-p90 #163D80`; band fill `--prob-band`.
- **Criticality heat** (index 0→1): `#eef2f6 #cfe0d9 #e8dcb0 #e6b15e #d9722f #b3271f` (see `heatColor()` in `ui.jsx`).
- **Categorical (trades)** `--cat-1…--cat-8` (blue, teal, amber, violet, green, rose, steel, olive).
- **Semantic aliases** (theme-aware): `--bg-canvas / --bg-surface / --bg-sunken / --bg-hover / --bg-selected`, `--fg-1…--fg-4`, `--border-1…--border-3`, `--border-focus`.

### Dark theme
`[data-theme="dark"]` on the root overrides the aliases **and re-tunes semantic tints** (the light `-50` fills are replaced with translucent dark tints; tint text colors are lightened) so health/critical/float backgrounds don't glare. Toggle by setting `data-theme` on `<html>`; persist to `localStorage` (`tl-theme`).

### Type
IBM Plex superfamily (Google Fonts; self-host `.woff2` for production — OFL).
- `--font-sans` **IBM Plex Sans** — UI, headings, body (400/500/600).
- `--font-mono` **IBM Plex Mono** — *every number* (dates, durations, floats, %, IDs). **Always `font-variant-numeric: tabular-nums slashed-zero`.**
- `--font-serif` **IBM Plex Serif** — formal claim/variance narrative body only.
- Scale `--ts-micro 11 → --ts-5xl 48`; line heights `--lh-tight 1.15 … --lh-relaxed 1.65`; eyebrow tracking `0.08em` uppercase.

### Spacing / radius / elevation
- 4px base grid `--sp-1 4 … --sp-16 64`.
- Radii tight/technical: `--r-sm 4`, `--r-md 6` (buttons/inputs), `--r-lg 8` (cards), `--r-pill 999`.
- **Borders over float.** Cards = 1px `--border-1` + `--shadow-1`. Real elevation (`--shadow-2…4`) only for overlays. Focus ring `--ring-focus` (3px primary @30%), always visible (keyboard-driven tool).

---

## Screens / views — Web app (`ui_kits/web-app/`)

**Global chrome (`shell.jsx`).** Fixed left sidebar **222px**: logo (the "throughline" mark — line threading nodes to a milestone), project switcher, primary nav (Schedule / Schedule health / Forecast & risk / Optioneering / Baseline compare / Narrative), a "Workspace" group (Reality captures / Documents & RFIs / **Portfolio**), and a persona switcher (Controls engineer / Scheduler / PM / Executive-Owner) pinned bottom. Top bar **56px**: project name + data date + locked-baseline badge, search, Import, Run forecast, **theme toggle**, avatar. Main area scrolls. Most screens cap content at `max-width: ~1060–1180px` centered.

### 2. Schedule (`screen_schedule.jsx` + `screen_flowline.jsx`) — three views via a segmented control
- **Toolbar:** segmented Gantt / Network / Flowline; Filter; Compare baseline; a crit-path count badge; zoom.
- **Gantt:** left grid columns (ID 56 / Activity flex / Trade 110 / Dur 52 / Float 56) + right gantt panel (480px) with a faint 6-column month grid and a data-date vertical line at ~46%. Rows 38px, zebra. **Bars:** critical = `--crit-500`; else trade `--cat-*`; done = 45% opacity; in-progress shows a darker %-complete overfill; **total-float trail** = hatched bar (`--n-300` repeating-linear-gradient); **negative float** = dashed `--negfloat-500` overrun box; milestones = rotated square (diamond) in crit red. Float cell colored: neg=`--negfloat-500`, zero=`--crit-600`, positive=`--fg-3`. Sticky header. **(Use Bryntum in prod; match this spec.)**
- **Network (PERT logic):** layered DAG on a dot-grid canvas. Nodes 148×62: `--bg-surface`, 1px border, 3px left accent (crit red or trade color), mono ID + status swatch + "CP" tag for critical, 1-line name, dur + float footer. Edges = bezier curves with arrowheads; **critical edges** `--crit-500` 2px, others `--border-3` 1.25px; non-FS edges show a `SS+2`-style lag label chip at midpoint. Horizontal scroll.
- **Flowline / LBMS (`screen_flowline.jsx`, the `FlowlineFull` component):** the location-based view. SVG chart, y = location/zone bands (L1→Penthouse, bottom-up, zebra), x = months. Each task is a **planned** (solid) and **actual** (dashed, de-saturated) sloped polyline in trade color (critical `--crit-500`, thicker); slope = production rate, so a flatter actual vs steeper planned line *is* visible slippage. **Engine-flagged problems are drawn AND listed** in a right rail (not left for the eye): **collision** (two trades in one zone — red circle/users icon), **continuity break** (idle gap in a crew's flow — amber square/unlink icon), **slippage** (dashed-ring/trending-down). Sub-toolbar: group By level / By trade, trade filter, planned/actual toggles. Click a flowline → activity+zone detail card + "Open in Gantt". Note that zones share the *same location model* the reality-capture aggregation uses (one source of locations). Empty/loading/error and dense (group/collapse) states are specified in `uploads/flowline-lbms.md`.

### 3. Schedule health — DCMA-14 + GAO (`screen_health.jsx`)
- **Summary card:** big mono `11/14 checks pass`, an amber "3 checks need attention" badge, a "hygiene baseline · not proof of quality (Winter)" caveat, then **4 GAO rollup cards** (Comprehensive / Well-constructed / Credible / Controlled) each with a pass/fail status dot + the checks it covers.
- **14-point table:** rows with `## index` (mono), pass/fail **status dot**, check label, plain-language detail, **value** (mono, bold; red if fail), **threshold** (mono, muted), and a Pass/Fail badge. **Failing rows get a `--bad-50` row background.** Check names + thresholds mirror the backend `dcma.py` exactly (logic ≤5%, leads =0%, lags ≤5%, FS ≥90%, hard ≤5%, high-float ≤5%, neg-float =0%, high-dur ≤5%, invalid =0, resourced =100%, missed ≤5%, CPLI ≥0.95, BEI ≥0.95, critical-path test). Footer notes thresholds are ADR-pinned (don't drift).

### 4. Forecast & risk (flagship — `screen_forecast.jsx`)
- **Purpose:** answer "why did the finish date move."
- **Layout:** header (eyebrow + h1 + run-info badges); a row of 4 **metric tiles** (P50 / **P80 accent** / P90 / SPI(t)); a 2-col grid (1.35fr / 1fr) — left a **finish-date probability distribution** card, right the **driver-attribution tornado**; full-width "throughline" strip below.
- **Metric tile:** `--bg-surface`, 1px border (P80 tile uses `--primary-200`), radius 8, pad 13×15; mono eyebrow label; value in **mono 21px/500, tabular, nowrap**; sub-line mono 12px tinted by tone (ok/warn/bad).
- **Distribution:** skewed density area (gradient fill `--prob-*`, primary stroke 2px), P10–P90 band (`--prob-band`), vertical percentile markers with mono labels + dates, dashed baseline marker. P80 marker is strong/primary.
- **Driver row:** activity id (mono, 48px) · name + trade chip (230px) · **criticality chip** (heat color, mono `CI 0.74`) · horizontal bar (width ∝ contribution, filled with `heatColor(ci)`) · `+5.2 wd` mono right-aligned. Sorted desc by contribution.
- **Throughline strip:** crit-red eyebrow + sentence naming the controlling path; ends with a "Draft variance narrative →" link.

### 5. Baseline vs. current compare (`screen_baseline.jsx`)
- **Purpose:** change control + claim support — "what was the plan and what happened to it." Renders `cpm.diff()`.
- **Header band:** two halves — left the **baseline** (lock icon, "Reference · read-only", name + approved date, `--bg-sunken`), an arrow, right the **current/forecast** (primary dot, name + data date). Makes it unmistakable the baseline is fixed and only the current side moved.
- **Summary row:** six count tiles (Added / Removed / Shifted / Logic / Duration / Constraint), each with its change-type icon + mono count.
- **"What moved" callout:** crit-bg banner — "N changes moved the critical path and N moved substantial completion" — separating the claim-relevant changes from housekeeping.
- **Diff table grouped by WBS:** each change row = a type icon (added/removed/shift/logic/duration/constraint, color-coded), activity id (mono), name + type label, the detail (`Finish 12 May → 29 May`), a signed **working-day delta** (red +/green −), and **movers badges** (`critical path` / `finish`). **Finish-mover rows get a `--bad-50` background.** Segmented filter by change type. Footer reasserts ADR-0001 immutability (re-baselining is a separate governed action — out of scope here). Empty/identical, loading, error, and dense states specified in `uploads/baseline-compare.md`.

### 6. Optioneering — Pareto explorer (`screen_optioneering.jsx`)
- 2-col grid: left a **scatter** (x = working days saved, y = cost delta; bubble size = peak-crew delta; on-frontier points `--primary-500`, dominated `--n-300`, current `--n-500`; dashed primary frontier line; zero-cost dashed gridline); right a list of **scenario cards** (id, name, Pareto/Current badges, and Finish / Cost / Peak-crew deltas colored good/bad). Footer: a DCMA-gated "Promote to forecast" action — promotion creates a *forecast*, never a baseline edit.

### 7. Portfolio rollup (`screen_portfolio.jsx`)
- **Purpose:** cross-project risk for the executive/owner — which projects slip, where exposure concentrates, where productivity drifts — without opening each. Reached via Workspace > Portfolio.
- **As-of selector** (top right): a snapshot date picker — this is a **read projection over immutable snapshots, not a live recompute** (stated in the footer). Toggling it would show the trend.
- **Summary row:** Projects-at-risk tile, Total-delay-exposure tile (wd + ≈$ LDs, accent), Movers-since-last-snapshot tile, and a **delay-exposure-by-package** mini bar chart (trade-colored).
- **Project table:** RAG **status dot** · project name + id · **P80 finish vs contract milestone** (mono) · slip (signed wd, or a "low conf" badge) · **confidence-band** bar (width ∝ P-band; **low-confidence projects render a hatched band and say so honestly**) · **productivity drift** (trend icon + signed %) · top driver · chevron. Sortable by Risk / Exposure / Drift. Click a project → its forecast-risk dashboard (wired to the Forecast screen here). Specified in `uploads/portfolio-rollup.md`.

### 8. Narrative review (`screen_narrative.jsx`)
- 2-col grid (1.55fr / 1fr). **Left = the document:** a header band with the **method label** (e.g. `AACE RP 29R-03 · MIP 3.7`) + period, then sections (Summary / Cause / Effect) set in **IBM Plex Serif 16/1.7** with **inline citation chips** (`[c-0231]`, clickable, highlight the matching evidence). **Right rail:** a **Faithfulness gate** card (green "Hallucination rate 0.0", each claim `fact = value` with a check + citation chip), an **Evidence** list (capture / RFI / engine-fact, with kind + label), and the **Agent audit trail** (planner → retrieval → draft → validator → human_approval, vertical stepper). **Sticky approval bar:** baseline-immutability note + "Request changes" + "Approve & finalize" (sets status to finalized, stamps the approver into the audit trail). Mirrors backend `narrative.py`.

## Screens / views — Field app (`ui_kits/field-app/`)
Mobile (recreate as React Native / the team's mobile stack, or responsive web). Tap targets ≥ 44px, image-first, low-typing, offline.
- **Queue:** offline bar ("Offline · N reviews queued to sync"), project label, "Field review" h1, two stat tiles (N need review / N critical today), then **detection cards** — each a capture thumbnail (neutral technical frame with zone tag, timestamp, confidence pill) over activity id + trade swatch + AI %-complete + "AI suggests X/Y elements installed".
- **Detail:** full-bleed capture frame; back-to-queue link; activity + zone; an **AI detection** card (mono confidence pill colored by threshold, large % value, an adjustable %-complete slider, the review note); **tri-state confirm** — *Verify* (green) / *Flag rework* (amber) / *Not installed* (outlined red), each ≥64px; a footer note that the decision triggers a Bayesian re-forecast and **never edits the baseline**.
- **Done:** outcome icon + label, "saved offline, reforecast on reconnect", remaining count, "Next review / Back to queue".
- **Capture imagery** is represented by neutral dark technical frames (scan glyph + metadata), not fabricated photos. In production these are real capture stills; an `<image-slot>`-style placeholder can stand in.

---

## Interactions & behavior
- **Nav** swaps the main screen (client-side route). **Persona** select is wired (would gate role-specific data/RBAC in prod). **Theme toggle** flips `data-theme` on `<html>`, persisted to `localStorage`.
- **Schedule** segmented control swaps Gantt/Network/Flowline. **Narrative** citation chips ↔ evidence highlight on click; **Approve & finalize** transitions status and updates the audit trail. **Optioneering** scenario selection highlights in both list and scatter. **Field app** advances queue → detail → done → next.
- **Motion:** short (120–180ms), eased `cubic-bezier(0.2,0,0,1)`; fades + 2–4px settle only. No bounce/spring, no infinite loops. Honor `prefers-reduced-motion`. Hover = subtle bg wash / one-step-darker (never scale). Press = one step darker + remove shadow. Focus = visible `--ring-focus`.

## State management
Prototype state is local React (`useState`) + `localStorage` for theme. In production, bind to the platform services: schedule/CPM (activities, relationships, floats, critical path), risk/SRA (P10–P90, criticality indices, driver attribution), DCMA `HealthReport`, optimization (scenarios/Pareto), narrative (method, sections, claims, evidence, audit, approval state), and the field review queue (detections, confidence, capture refs). Heavy ops (import, run forecast/solve, reforecast) are **async job endpoints** — show pending/queued states. Mock shapes are in each kit's `data.js` (`window.TL`, `window.TLF`) and intentionally mirror the backend entities.

## Assets
- **Logo / wordmark / mark** in `assets/` (`logo-throughline.svg`, `mark-throughline.svg`, `mark-throughline-mono.svg`) — the "throughline" motif (line threading nodes → milestone diamond). Reproduced inline as `<Logo>` in `shell.jsx`.
- **Icons: Lucide** (CDN in the prototype; install `lucide-react` in prod). 1.5–1.9px stroke, `currentColor`, 16/18/20px. This is a **documented substitution** — no icon set existed in the source; swap for a licensed set if desired. Status uses **dots/badges**, not glyphs. No emoji.
- **Fonts: IBM Plex** (Sans/Mono/Serif) from Google Fonts in the prototype; **self-host `.woff2` for production** (OFL). See `fonts/README.md`.

## Files
- `colors_and_type.css` — **the token source of truth** (port verbatim).
- `DESIGN_SYSTEM_README.md` — full brand: content fundamentals (voice/tone/casing), visual foundations, iconography, manifest.
- `SKILL.md` — agent-skill manifest (for reuse in Claude Code).
- `assets/` — logo + marks.
- `ui_kits/web-app/` — `index.html`, `app.jsx`, `shell.jsx`, `ui.jsx` (shared primitives: `Button`, `Badge`, `StatusDot`, `Card`, `MetricTile`, `TradeChip`, `CriticalityChip`, `Mono`, `Eyebrow`, `Segmented`, `Icon`), `screen_*.jsx` (schedule / flowline / health / forecast / baseline / optioneering / portfolio / narrative), `data.js`, `README.md`.
- `briefs/` — the original design briefs for the flowline, portfolio, and baseline-compare screens (job-to-be-done, must-surface data, states, interactions, out-of-scope).
- `ui_kits/field-app/` — `index.html`, `field.jsx`, `data.js`, `ios-frame.jsx`, `README.md`.

> A reviewer who wasn't in the design conversation can implement from this README + `colors_and_type.css` + the kit files alone. When a detail isn't specified, default to the foundations: cool neutrals, one primary, color-as-signal, mono tabular numbers, borders over float, sentence case with a mono uppercase eyebrow.
