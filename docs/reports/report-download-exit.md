# Hardening Exit Report — Report download endpoint + ReportPackage UI

Hardening pass (pre-V/D), sub-component 2. Surfaces the gated B2 report engine (`reports.py`) over HTTP +
the UI — closing the logged gap in `report-suite-exit.md` ("a thin HTTP download surface + a ReportPackage
screen is the remaining bit"). A planner can now download the DCMA / look-ahead / narrative reports as
PDF/DOCX/XLSX. Strict TDD; dual self-review.

## What changed
- **`GET /projects/{id}/reports/{kind}`** (`download_report`, `api.py`) — renders `dcma` / `lookahead` /
  `narrative` via `reports.build_*` + `render_*` and streams as an attachment. `format` ∈ {pdf,docx,xlsx}
  (correct MIME each); `weeks` for look-ahead; `narrative_id` for narrative (tenant-checks the narrative's
  OWN project). Look-ahead status date = the open status period (B1) else `data_date`. Tenant-scoped
  (`_check_project_access`, honors strict), audited (`report.download`), temp file unlinked in `finally`.
  Unknown kind/format → 422; missing/unknown narrative → 404.
- **`ui/src/screens/ReportPackage.tsx`** + `downloadReport` typed-client method — report list with format
  download buttons (weeks selector for look-ahead, id field for narrative); browser-download trigger
  (jsdom-guarded); surfaces failed downloads. Wired into the app-shell nav.
- **`reports.render_xlsx`** sheet-title sanitization (review fix) — strips Excel-forbidden `[]:*?/\` +
  caps at 31 (fixes `narrative?format=xlsx` 500).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Valid artifacts + content types | verifier: dcma pdf `%PDF` + `application/pdf`; docx re-opens (python-docx) with a DCMA check name; lookahead xlsx loads (openpyxl); narrative docx has the AACE method label |
| Tenant/authz | cross-tenant → 403; under strict, untagged → 403; **cross-tenant narrative via your own project id → 403** (the narrative's own project is tenant-checked); 401 unauth |
| No temp-file leak / no crash-leak | 60 sequential downloads → temp delta **0**; a forced render error → delta 0, generic error, no path disclosed |
| Bad inputs | unknown kind/format → 422; missing/unknown narrative_id → 404 |
| UI | format buttons call `downloadReport(projectId, kind, format, {weeks/narrativeId})` with the right args; failed download surfaced; 62 UI tests, tsc clean, vite build green |
| Suite | full `-m "not benchmark and not slow"` **494 passed**; report-download 6 + reports 7 green |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — correct kind→builder/format→renderer mapping,
  narrative-own-project tenant check, temp-file cleanup, gated-engine reuse, honest EVM/SRA deferral, UI
  binds the real client, RED-first. Two NITs.
- **verifier (falsification):** **GATE HOLDS** — no tenant bypass, no temp leak, valid artifacts, bad
  inputs rejected. Found one robustness bug (`narrative?format=xlsx` → 500 via the slashed title), which
  leaked nothing (temp cleaned, no path) and was out of the documented matrix.
- **Finding addressed (test-first):** `render_xlsx` now sanitizes the sheet title → `narrative?format=xlsx`
  returns 200 (the root fix benefits every report). NITs (un-sanitized Content-Disposition filename
  [operator-controlled, cosmetic]; the open-period look-ahead branch lacks a dedicated test) noted, non-blocking.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced
- **EVM/SRA report download** needs forecast curves/dists assembled (a scheduled-job surface) — documented
  follow-up; `build_monthly_package` already produces them server-side when inputs exist.
- Remaining hardening: **durable persistence** (the deep refactor — its own pass) + **A4c WBS-branch RBAC**.
  Then V → D → E.

**Gate: report download endpoint + ReportPackage UI — PASS.**
