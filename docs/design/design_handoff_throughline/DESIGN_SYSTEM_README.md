# Throughline — Design System

**Throughline** is an AI-native **construction scheduling & project-control platform**: a continuous, *explainable* schedule-risk-and-forecast layer that sits on top of the schedules teams already run in Primavera P6 / Microsoft Project. It ingests an existing schedule, runs objective health checks (DCMA-14 / GAO), produces a probabilistic finish date (P50/P80/P90) **with an attribution of which activities, paths, and trades are driving it**, and auto-drafts the monthly variance narrative — cited to evidence.

The name carries the product's two core ideas at once: the **critical path** is the line of logic that runs *through* a schedule, and the auto-generated **narrative** is the explanatory *through line* of *why* a forecast moved. Everything in the brand expresses one continuous line threading through nodes.

> **What this is NOT:** "an AI Gantt chart." Throughline is a *construction-controls operating system* with three hard properties — a **claim-safe immutable schedule core**, a **solver-and-probability engine** that makes the plan dynamic, and a **reality-linked evidence layer** — where **every AI suggestion must pass deterministic validation and human approval before it becomes operational truth.** The visual language exists to earn trust in a conservative, litigious industry: it is precise, auditable, calm, and quantitative.

---

## Product context

The platform is a modular control-plane plus specialist engines (CPM kernel, OR-Tools CP-SAT solver, Monte Carlo risk, Bayesian re-forecasting, RAG/LLM narrative). The backend is Python (FastAPI + PostgreSQL); the web client is React + TS (Gantt canvas, xeokit/IFC.js BIM viewer); a mobile field app serves superintendent review.

**Personas the product serves** (and that the UI must be role-correct for):
- **Scheduler** — graph integrity, traceable edits, DCMA health.
- **Controls engineer** — EVM / Earned Schedule, schedule-risk analysis, claims.
- **Project manager** — risk summaries, approved forecast changes, what-ifs.
- **Superintendent** — location look-aheads, low-confidence field review (mobile, offline, image-first).
- **Executive / Owner** — milestone confidence, delay exposure, defensible explanations.

**Core surfaces / screens** (from the roadmap):
- Gantt / network / **LBMS flowline** schedule views
- **Schedule-health report** (DCMA-14 + GAO 10 best practices)
- **Forecast / risk dashboard with driver attribution** — the flagship "why did the date move" screen
- **What-if / optioneering** Pareto explorer
- **Evidence-cited variance / claim narrative** review (AACE 29R-03 / SCL methods)
- **3D BIM progress overlay**, **portfolio / executive dashboards**, **mobile field review queue**

### Sources provided
This system was established from a backend codebase + product docs (no prior frontend or brand existed). Stored here in case the reader has access:
- `generative scheduling/AI_Scheduling_Platform_Roadmap.md` — scope, phases, algorithms, public-validation data.
- `generative scheduling/Operating_Playbook_Cowork_Code_Design.md` — the three-tool build process (this design-system task is "Step 5 — Establish the design system").
- `generative scheduling/repo-starter/` — Python Phase-0 starter (FastAPI + PostgreSQL + pytest/Hypothesis TDD scaffold; `src/scheduling_platform/` holds cpm, rcpsp, bayes, evm, dcma, narrative, etc.).
- `generative scheduling/report 1.md`, `report 2.md`, `report 3.md` — the three foundation reports.

> **There was no existing visual design, brand, logo, color, or type.** Throughline's identity (name, wordmark, palette, type, components) was authored here as the product's first design system.

---

## CONTENT FUNDAMENTALS — how Throughline writes

The product operates in a domain where words can end up in arbitration. Copy is therefore **precise, evidence-anchored, and never overclaiming.** Tone is that of a senior controls engineer who respects the reader's expertise but explains the math on demand.

**Voice principles**
- **Technical depth, plain-language on demand.** Default labels speak the industry's language — `Total Float`, `CPLI`, `BEI`, `P80`, `Free Float`, `As-built`. But every score, flag, and forecast has a one-line plain explanation a click away. (Blend tone: precise for the scheduler, legible for the owner.)
- **Quantified, not adjectival.** Prefer "P80 finish slipped 9 working days" over "the schedule is at risk." Numbers carry the message; color reinforces it.
- **Evidence-cited.** Claims-relevant statements name their method and cite timestamped evidence: *"Per AACE RP 29R-03, MIP 3.7 (Modeled / Additive / Multiple-Base)…"*; *"Driven by Activity A1180 (Level 3 slab), criticality 0.74."* Never assert without provenance.
- **Never overclaim.** No vendor-style "up to 50% faster." The product states what it measured, the confidence, and the source.
- **Second person for actions, system-neutral for findings.** "Review 3 low-confidence detections" (to the user). "Forecast updated from capture 2026-05-28" (system reporting fact).

**Mechanics**
- **Casing:** Sentence case for everything — buttons, headings, menus, table headers (`Total float`, not `Total Float` or `TOTAL FLOAT`). The only UPPERCASE is the mono **eyebrow / micro-label** (tracking +0.08em) used to tag sections and metric groups (e.g. `SCHEDULE HEALTH`, `FORECAST`). Acronyms keep their canonical casing (DCMA-14, P80, EVM, CPLI, BEI, IFC, WBS).
- **Numbers:** always mono, tabular, slashed zero. Dates `28 May 2026` or ISO `2026-05-28` in dense tables. Durations in **working days** ("9 wd"). Percentiles `P50 / P80 / P90`. Floats signed ("−4 wd" in red).
- **No emoji. No exclamation points.** Status is communicated with the status dot/badge system and color, not punctuation or icons-as-emotion.
- **Microcopy examples:**
  - Empty: "No schedule imported yet. Connect a P6 / MSP file to begin."
  - Caution: "12 activities exceed the 44-day high-float threshold (DCMA 6)."
  - Forecast: "P80 finish · 14 Aug 2026 · +9 wd vs. baseline. Top driver: structural frame, L3–L5."
  - Guardrail: "This change must pass the structural validator and DCMA-14 check before it can be committed. Requires your approval."

---

## VISUAL FOUNDATIONS

The look is **engineering-precise / institutional-trust**: a calm, gridded, information-dense workspace where saturated color is a *signal*, not decoration. Think the rigor of a Bloomberg terminal and the restraint of a government schedule-assessment guide, modernized.

**The throughline motif.** A single 2px line that threads horizontally through small circular nodes — the critical path made literal. It appears in the logo, as a section rule, and as the spine of timeline/Gantt components. Use sparingly and always horizontal/orthogonal; never decorative swooshes.

**Color.**
- **Base is cool and neutral** — a slate ramp with a faint blue cast (`--n-25` drafting-paper canvas → `--n-900` ink). Most of any screen is white surfaces on a near-white canvas, separated by hairline borders.
- **One primary — steel azure `--primary-500` (#2A6FDB)** for actions, links, selection, and the P80 commitment line. Never purple, never neon, never gradient-for-decoration.
- **Saturated color = meaning only.** Health: green `--ok` / amber `--warn` / red `--bad`. **Critical path** has its own red thread (`--crit`), distinct from "bad". **Negative float** is the deepest alarm (`--negfloat`). Probability uses a sequential blue scale (`--prob-p10…p90`); criticality uses a cool→warm **heat** scale; trades use a muted **categorical** set.
- Palette tokens live in `colors_and_type.css`.

**Type.** The **IBM Plex** superfamily — chosen because it was literally designed to express the relationship between humans and machines, which is exactly this product's premise.
- **IBM Plex Sans** — all UI, headings, body. Weights 400/500/600 (700 rare).
- **IBM Plex Mono** — *every number*: dates, durations, floats, percentiles, costs, IDs, codes. Always tabular + slashed zero. Also the uppercase eyebrow label.
- **IBM Plex Serif** — reserved exclusively for the **formal claim / variance narrative** document body, where the output reads like a controls report and the serif signals "this is the record."

**Spacing & density.** 4px base grid. The product is intentionally **dense** — table rows ~32px, comfortable rows ~40px, control height 32px (sm) / 28px (compact). Generous whitespace is spent on hierarchy (section gaps, card padding 16–24px), not on padding out data.

**Borders, radii, elevation.** Crisp **1px hairlines** (`--border-1`) do most of the structural work — this is a borders-over-shadows system. Radii are tight and technical (3–8px; cards 8px, inputs/buttons 6px, chips pill). Elevation is restrained: cards usually sit flat with a border; shadows (`--shadow-1…4`) appear only on true overlays (menus, popovers, modals, dragged items). No floating drop-shadow cards.

**Cards.** White surface, 1px `--border-1`, radius 8px, padding 16–24px, optional `--shadow-1`. A card may carry a mono eyebrow label and a hairline divider. No colored left-border accent cards, no rounded-blob gradients.

**Backgrounds.** Flat. The canvas is a near-white neutral; panels are white or `--bg-sunken`. The only "texture" permitted is a faint **engineering dot/line grid** behind canvas/Gantt/network surfaces (very low contrast), echoing graph paper. No photographic hero backgrounds in the app; no mesh gradients.

**Data visualization.** Charts are gridded and labeled, axis lines hairline, ink-on-paper. Probability fans use the blue prob-scale with a translucent band; tornado/sensitivity bars use criticality heat; Gantt bars are neutral with the critical path drawn in `--crit` and float shown as a lighter trailing bar. Always show the number, not just the bar.

**Motion.** Minimal and functional. Transitions are short (120–180ms) and eased (`cubic-bezier(0.2, 0, 0, 1)` — a calm decelerate). Fades and 2–4px translate/settle only. No bounce, no spring, no infinite decorative loops. The critical-path throughline may *draw in* once (left→right) on first load of a schedule view; nothing loops. Respect `prefers-reduced-motion`.

**Hover / press / focus.**
- Hover: subtle background wash (`--bg-hover`) or a one-step-darker fill on primary; never scale-up.
- Press: one step darker again + remove shadow (a slight "settle"); no shrink-bounce.
- Focus: a 3px primary focus ring (`--ring-focus`) — always visible for keyboard, since this is a pro tool driven heavily by keyboard.
- Disabled: `--fg-4` text on `--bg-sunken`, no shadow, cursor default.

**Transparency / blur.** Sparing. Used for overlay scrims (`rgba(18,24,33,0.4)`) behind modals, and a thin backdrop-blur on the sticky app header over scrolling data. Not used decoratively.

**Imagery vibe.** When real imagery appears (field captures, BIM thumbnails, site photos) it is shown matter-of-factly in neutral frames — cool, true-to-life, no warm filters, no duotone. Captures may carry a thin status border (verified / pending review). The brand does not use illustrative spot art.

---

## ICONOGRAPHY

There was **no icon set in the codebase**, so Throughline standardizes on **[Lucide](https://lucide.dev)** — an open, MIT-licensed icon library with a consistent 1.5px stroke and geometric construction that matches the precise/calm aesthetic. *(Substitution flagged: this is a chosen default, not extracted from the product; swap to a licensed set later if desired.)*

**Rules**
- **Stroke, not fill.** Default 1.5px stroke (Lucide default), `currentColor`, 16px or 20px box. 18px in dense toolbars.
- **Functional only.** Icons label actions and object types (activity, milestone, baseline, resource, capture, document). They are never decorative or emotional, and never replace a number.
- **Color follows text/semantic tokens** — idle `--fg-3`/`--fg-4`, active `--fg-1` or `--primary-500`, semantic states use the health colors.
- **Status uses dots/badges, not glyphs** — a filled status dot (green/amber/red) is the primary health indicator; icons supplement.
- **No emoji, ever. No unicode pictographs as icons.** The only non-Lucide marks are: the **status dot**, the **criticality heat chip**, and the **throughline node** motif.
- **Domain glyphs** (drawn from Lucide): `git-commit-horizontal`/`milestone` (milestone), `chart-gantt`/`bar-chart-horizontal` (Gantt), `waypoints`/`workflow` (network logic), `shield-check` (DCMA pass), `triangle-alert` (caution), `git-branch` (scenarios), `scan-line`/`box` (capture/element), `file-text` (narrative/doc), `lock` (immutable baseline), `activity` (risk).
- Load via CDN: `<script src="https://unpkg.com/lucide@latest"></script>` then `lucide.createIcons()`, or per-icon SVG.

Logo assets live in `assets/` (`logo-throughline.svg` wordmark+mark, `mark-throughline.svg` standalone). The mark is a simple geometric construction of the throughline motif (a line threading three nodes, the middle node emphasized) — see `assets/`.

---

## Index / manifest

| File / folder | What it is |
|---|---|
| `README.md` | This file — product context, content + visual foundations, iconography, manifest. |
| `colors_and_type.css` | All design tokens: neutral ramp, primary, semantic (health/critical/float), probability + criticality + categorical scales, spacing, radii, elevation, the IBM Plex type system, and a dark theme. **Import this in every artifact.** |
| `SKILL.md` | Agent-Skill manifest so this system can be downloaded and used in Claude Code. |
| `assets/` | Logo + wordmark + mark (the throughline motif), any brand marks. |
| `fonts/` | Font note (IBM Plex is loaded from Google Fonts; see `fonts/README.md`). |
| `preview/` | Small HTML cards rendered in the Design System tab (colors, type, spacing, components). |
| `ui_kits/web-app/` | The core controls workspace UI kit — React/JSX components + interactive `index.html`. |
| `ui_kits/field-app/` | The mobile superintendent field-review UI kit — JSX + interactive `index.html`. |

**Caveats / open items** are tracked at the end of this file as I build, and surfaced to you at the end.
