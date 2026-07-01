---
name: throughline-design
description: Use this skill to generate well-branded interfaces and assets for Throughline, the AI-native construction scheduling & project-control platform, either for production or throwaway prototypes/mocks/etc. Contains essential design guidelines, colors, type, fonts, assets, and UI kit components for prototyping.
user-invocable: true
---

Read the `README.md` file within this skill, and explore the other available files.

Throughline is a claims-grade construction-controls operating system (CPM + DCMA-14 health, probabilistic forecasting with driver attribution, optioneering, and evidence-cited variance narratives). The visual language is **engineering-precise / institutional-trust**: calm, dense, gridded, defensible. Saturated color is signal (schedule health, criticality, float), never decoration. Numbers are first-class — always IBM Plex Mono, tabular, slashed zero.

## What's here
- `colors_and_type.css` — all design tokens (neutral ramp, primary, semantic health/critical/float, probability + criticality + categorical scales, spacing, radii, elevation, the IBM Plex type system, dark theme). **Import this in every artifact.**
- `README.md` — product context, content fundamentals (voice/tone/casing), visual foundations (motif, color, type, spacing, motion, hover/press, imagery), iconography (Lucide), and a file manifest.
- `fonts/` — IBM Plex loading notes (Google Fonts; self-host for production).
- `assets/` — the Throughline logo, wordmark, and mark (the "throughline" motif: a line threading nodes to a milestone).
- `preview/` — small HTML spec cards (colors, type, spacing, components, brand).
- `ui_kits/web-app/` — the desktop controls workspace (React): Forecast & risk dashboard (flagship), Schedule/Gantt, DCMA-14 health, Optioneering, Narrative review. Reusable primitives in `ui.jsx`.
- `ui_kits/field-app/` — the mobile superintendent review-queue app (React + iOS bezel).

## How to work
If creating visual artifacts (slides, mocks, throwaway prototypes, etc.), copy assets out and create static HTML files for the user to view, linking `colors_and_type.css` and the IBM Plex / Lucide CDNs. Reuse the UI-kit components (`Button`, `Badge`, `StatusDot`, `MetricTile`, `TradeChip`, `CriticalityChip`, the Gantt rows, the DCMA table) rather than reinventing them. If working on production code, copy assets and read the rules here to become an expert in designing with this brand.

If the user invokes this skill without other guidance, ask them what they want to build or design, ask a few focused questions (surface, audience, which screens/components), and act as an expert designer who outputs HTML artifacts _or_ production code, depending on the need. Hold the line on the non-negotiables: baseline immutability is visible in the UI, AI output is always cited + human-approved, and color means something.
