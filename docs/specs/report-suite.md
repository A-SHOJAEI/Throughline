# Component: Report / export suite (Phase B2 — report generators)

## Purpose
Produce the **monthly report package as files** — the deliverables a controls engineer hands to an owner /
PM — generated **in-app** from the deterministic engine, so every printed number reconciles to the engine
that produced it (ADR 0001 provenance; the LLM never authors a number). The schedule **export** half of B2
(XER + P6-XML round-trip) is already gated PASS (`docs/reports/schedule-export-exit.md`); this spec covers
the **report generators**.

## Scope — the five reports, each to PDF **and** DOCX
A single `reports.py` builds, for a project + the relevant engine result, a structured **ReportModel**
(title, metadata, ordered sections of headings + tables + paragraphs) and renders that ONE model to both
PDF (reportlab) and DOCX (python-docx). Rendering once from one model is what guarantees the two formats
agree and that both reconcile to the engine.

1. **DCMA-14 health report** — from `dcma.assess(project, status_date=, deadline=)` → `HealthReport`
   (14 named checks, each `value`/`threshold`/`passed`/offenders; overall `passed`; GAO summary). The
   report lists every check with its measured value, threshold, and PASS/FAIL, and the overall verdict.
2. **EVM / ES report (with S-curve)** — from `evm.evm(pv_curve, ev, ac, period)` → `EvmResult`
   (PV/EV/AC/BAC/SV/CV/SPI/CPI/TCPI/EAC/ETC) and `evm.earned_schedule(pv_curve, ev_now, at)` → `EsResult`
   (ES/SV(t)/SPI(t)/IEAC(t)/PD/AT). Includes an **S-curve** figure (PV vs EV vs AC over the periods),
   rendered as an embedded chart image in PDF and DOCX.
3. **SRA criticality / tornado report** — from `sra.simulate(project, dists, n=, seed=)` → `SraResult`
   (P10/P50/P80/P90 finish dates; per-activity criticality; `drivers` sorted by score). Includes the
   **tornado** figure (top drivers by score) and the percentile finish-date table.
4. **Look-ahead reports (1 / 3 / 6-week)** — from `cpm.compute(project)` early dates: the activities whose
   early-start window intersects `[status_date, status_date + N·7 days]`, listed with id / name /
   early-start / early-finish / total-float / critical-flag. Three windows (1/3/6). Also emitted to
   **XLSX** (the tabular field deliverable).
5. **Delay / variance narrative report** — from a `narrative.NarrativeResult` (the M3 artifact): the
   **method label** (e.g. "AACE RP 29R-03 MIP 3.7"), the prose sections, and the **cited claims** (each
   `fact_key = value [citation_id]`). Renders the method + prose + a claims/evidence table.

## Behavior / interface
- `build_dcma_report(project, *, status_date=None, deadline=None) -> ReportModel`
- `build_evm_report(evm_result, es_result, *, pv_curve, ev_curve, ac_curve) -> ReportModel`
- `build_sra_report(sra_result, *, project=None) -> ReportModel`
- `build_lookahead_report(project, *, status_date, weeks) -> ReportModel`
- `build_narrative_report(narrative_result) -> ReportModel`
- `render_pdf(model, path) -> None` / `render_docx(model, path) -> None` / `render_xlsx(model, path) -> None`
- `build_monthly_package(project, *, status_date, evm_inputs, sra_dists, narrative_result, out_dir) ->
  list[Path]` — produces the whole package (DCMA + EVM + SRA + 1/3/6-wk look-aheads + narrative) as PDF +
  DOCX files (+ look-ahead XLSX) in `out_dir`, returns the file paths.
- All figures are computed by the engine and only **read** here — reports never recompute or mutate the
  schedule, and never write a date back (ADR 0001/0005).

## Tests to write FIRST
- **golden / reconciliation (per report):** build the ReportModel from a known engine result; assert the
  model's printed figures **equal** the engine result's fields (DCMA check values + verdict; EVM SPI/CPI/
  EAC; SRA P50/P80 + top driver order; look-ahead = exactly the in-window activities; narrative method +
  every claim). The report cannot show a number the engine didn't produce.
- **parse-back (per report, both formats):** `render_pdf` then extract text with `pypdf` and assert the
  asserted figures are present in the PDF; `render_docx` then re-open with `python-docx` and assert the
  same figures appear in its paragraphs/tables. (PDFs/DOCX genuinely render and contain the numbers.)
- **look-ahead windowing:** an activity outside the N-week window is absent; one inside is present; the
  1-week ⊆ 3-week ⊆ 6-week sets.
- **S-curve / tornado present:** the EVM PDF/DOCX embeds an image; the SRA report lists drivers in
  score-descending order.
- **contract — read-only & provenance:** building any report does not mutate the project or any engine
  result (the project's network hash is unchanged after building the package); the narrative report
  carries the method label verbatim and never invents a claim not in `NarrativeResult.narrative.claims`.
- **package:** `build_monthly_package` writes all expected files (non-empty), each re-openable.

## Definition of done
The five reports render to PDF and DOCX (look-aheads also XLSX); every printed figure reconciles to the
engine result (golden) and is present in the rendered file (parse-back); the monthly package is produced
as files; building is read-only (network hash unchanged); the existing suite stays green; coverage ≥90%
on `reports.py`. New deps (`reportlab`, `python-docx`, `openpyxl`, `pypdf` for the parse-back test) go in
a `reports` extra + `dev`.
