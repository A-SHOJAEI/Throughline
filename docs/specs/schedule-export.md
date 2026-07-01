# Component: Schedule Export — XER + P6-XML round-trip (Phase B2, export wedge)

## Purpose
The P6/MSP **complement** wedge (ADR 0011): export a canonical project back out to **P6 XML (PMXML)** and
**Primavera XER** so a planner can round-trip through Throughline without leaving their system of record.
The export must re-import **isomorphically** (no loss of identity, logic, calendars, or WBS structure).
This is the schedule-export half of B2; the formatted PDF/DOCX/XLSX report package is a sequenced
sub-track (needs the report libraries + a reports screen).

## Locked decisions that apply
ADR 0011 (complement + author — robust round-trip), the MPXJ import/export decision (org.mpxj via JPype).
No conflict.

## Behavior / interface
- **`importer.export_schedule(project, fmt, path)`** gains `fmt="xer"` (Primavera XER via
  `PrimaveraXERFileWriter`) alongside the existing `pmxml`/`xml`/`primavera` (PMXML). An unknown fmt raises.
- **`GET /projects/{id}/export?format=pmxml|xer`** — tenant-scoped + access-checked; exports the project to
  a temp file via MPXJ and returns the bytes (`Content-Disposition: attachment`); records a
  `schedule.export` audit row (A7a). The engine remains the source of truth; export is read-only.

## Tests to write FIRST
- **engine round-trip (XER):** build a project (activities + FS/SS/FF rels with lag + a multi-calendar +
  WBS) → `export_schedule(..., "xer", f)` → `import_schedule(f)` → `network_version_hash` is **identical**
  (source codes, relationship type + lag, calendars, WBS structure preserved). PMXML round-trip already
  covered.
- **export endpoint:** `GET /export?format=pmxml` returns a non-empty attachment whose bytes re-import to
  the **same** `network_version_hash`; the endpoint is tenant-scoped (cross-tenant → 403) and emits a
  `schedule.export` audit row; an unknown format → 400/422.

## Definition of done
A project exports to XER and P6-XML and re-imports isomorphically (round-trip hash identical); the export
endpoint is access/tenant-scoped, audited, and returns a downloadable file; the existing import/round-trip
suite stays green. Coverage on the touched code ≥90%. (Formatted DCMA/EVM/SRA PDF/DOCX reports → B2b.)
