# Component: Hardening — report download endpoint + ReportPackage UI

## Purpose
Surface the gated B2 report engine (`reports.py`) over HTTP + the UI. The report generators are already
gated (produce PDF/DOCX/XLSX from engine results, parse-back-verified); the remaining gap (logged in
`report-suite-exit.md`) is a **download surface**. This adds `GET /projects/{id}/reports/{kind}?format=` for
the reports the API can produce from the **project + store** without extra forecast inputs — **DCMA-14**,
**look-ahead** (project-only), and **narrative** (a stored `NarrativeResult`) — tenant-scoped + audited,
plus a **ReportPackage** UI screen with download buttons. (EVM/SRA reports need forecast curves/dists; they
are produced server-side via `build_monthly_package` and remain a documented follow-up for a scheduled-job
surface.) Strict TDD; dual self-review.

## Behavior / interface (`api.py`)
- **`GET /projects/{project_id}/reports/{kind}`** — query: `format` ∈ {`pdf`,`docx`,`xlsx`}, `weeks`
  (look-ahead, default 3), `narrative_id` (narrative). Tenant-scoped (`_check_project_access`), audited
  (`report.download`, with kind+format). Renders via `reports.build_*` + `reports.render_*` to a temp file,
  reads the bytes, unlinks in `finally` (no leak), and streams as an attachment (PDF →
  `application/pdf`; DOCX → `application/vnd.openxmlformats-officedocument.wordprocessingml.document`; XLSX →
  the sheet MIME) with `Content-Disposition: attachment; filename="<project>-<kind>.<ext>"`.
  - `kind="dcma"` → `build_dcma_report(project, status_date=<open period or data_date>)`.
  - `kind="lookahead"` → `build_lookahead_report(project, status_date=<…>, weeks=weeks)`.
  - `kind="narrative"` → requires `narrative_id`; `build_narrative_report(store.narratives[nid]["result"])`;
    the narrative's project is tenant-checked; unknown id → 404.
  - unknown `kind` or `format` → **422**.
- The look-ahead status date is the project's **current open status period** (B1) if any, else
  `project.data_date`.

## Behavior / interface (`ui/`)
- **`ui/src/screens/ReportPackage.tsx`** — lists the available reports (DCMA-14, 1/3/6-week look-ahead,
  delay narrative) with **format download buttons** (PDF/DOCX/XLSX) that hit the typed client; a typed
  client method `reportUrl(projectId, kind, {format, weeks, narrativeId})` (or a `downloadReport` that fetches
  the bytes). Bound to the real endpoint shape; wired into the app nav. (Vitest + RTL, no live server.)

## Tests to write FIRST
- **DCMA download:** `GET /projects/{id}/reports/dcma?format=pdf` → 200, `application/pdf`, non-empty bytes,
  attachment filename; `format=docx` re-opens with `python-docx` and contains a DCMA check name.
- **look-ahead download:** `?format=xlsx&weeks=3` → 200, loads with `openpyxl`; honors the open status
  period's status date when one exists.
- **narrative download:** with a stored narrative → `?format=docx&narrative_id=<id>` → 200, contains the
  method label; missing/unknown `narrative_id` → 404.
- **bad inputs:** unknown `kind` → 422; unknown `format` → 422.
- **tenant + audit:** cross-tenant → 403 (and 403 under strict for untagged); a `report.download` audit row
  is recorded with kind+format; no temp file leaks.
- **UI:** ReportPackage renders the report list + format buttons; clicking a button calls the client with
  the right (kind, format) args; error/empty states.

## Definition of done
A planner can download the DCMA / look-ahead / narrative reports as PDF/DOCX/XLSX from the API and the
ReportPackage screen; tenant-scoped + audited; bad inputs rejected; no temp leak; the existing suite stays
green; coverage ≥90% on the new endpoint + screen. EVM/SRA report surfacing (needs forecast inputs) stays a
documented follow-up.
