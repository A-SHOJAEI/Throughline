# Component: Schedule Import / Export via MPXJ  (Roadmap Phase 0)

## Purpose
Lossless ingestion of external schedules (Primavera XER, MS Project MPP, P6 XML, Asta) into
the canonical model, and export back out, preserving identity and logic exactly. This is the
"front door" of the platform and the first thing a customer tests, so fidelity is the bar.

## Runtime / Java binding (confirmed during Phase-0 bootstrap)
- Use **MPXJ** (Java) via the **`mpxj` Python package**, which drives it through **JPype1**
  (requires a **JRE 11+**; verified working on JDK 17). One library covers XER, MPP, P6
  PMXML/XER, Asta, MPX, MPD, and more.
- **Namespace: `org.mpxj.*` (mpxj 16.x) — NOT `net.sf.mpxj`.** The package root was renamed;
  old tutorials using `net.sf.mpxj` throw `Java package 'net' not found`. Working pattern:
  `import mpxj` → start the JVM with the classpath from `mpxj.mpxj_dir` →
  `jpype.JClass("org.mpxj.reader.UniversalProjectReader")`.
- **`JPype1` is required but undeclared by mpxj** — it is pinned in `pyproject.toml`
  (`[import]` + `dev` extras). Pin `mpxj>=16` so the code's `org.mpxj` namespace always matches.

## Behavior / interface
- `import_schedule(path) -> Project` (canonical graph); `export_schedule(project, fmt, path)`.
- **Preserve on import:** activity `source_code` (original task_id/code) AND assign internal
  UUID; relationship `type` + `lag_days`; calendars (workweek mask + exceptions); WBS hierarchy;
  resource assignments; constraints (Must-Finish-On, Start-No-Earlier-Than, etc.); planned dates.
- Compute and store a **version hash** of the imported network.

## Locked decisions that apply
ADR 0001 (preserve baseline fidelity), ADR 0002 (canonical store), ADR 0008 (TDD).

## Tests to write FIRST
- **golden:** for the committed sample XER, assert exact activity count (55 tasks in the
  Engineering-Community sample), a named relationship's `type` + `lag`, WBS depth, and a
  calendar's set of non-working days.
- **round-trip fidelity (headline test):** for EACH committed fixture, `parse → canonical →
  export → re-parse` must be lossless on IDs, relationship type, lag, calendar, WBS, and dates.
- **property (Hypothesis):** over imported/generated graphs — every activity has a unique UUID
  and a preserved `source_code`; every relationship references existing activities (no orphan
  logic); an exported-then-reimported graph is isomorphic to the original.
- **calendar fidelity:** dates recomputed under each activity's own calendar match the source
  dates (this is where naive importers fail).
- **edge cases:** negative lag; SS/FF/SF relationships; multiple calendars; hard constraints;
  out-of-sequence progress.
- **benchmark / slow:** import a 10k+-activity schedule within budget; an extended `slow` test
  may sweep many files from the full vendored clone when present.

## Fixtures (state after Phase-0 bootstrap)
Primary, reliable source is the **MPXJ test-resource clone** plus the buildingSMART IFC clone;
both are large and **git-ignored** (regenerate with `git clone --depth 1`). For **deterministic
CI**, commit a small curated subset under `tests/fixtures/committed/` and point the core tests
at it; reserve the full clone for `slow` sweeps.
- `tests/fixtures/mpxj-samples/` — git clone of https://github.com/joniles/mpxj (XER/MPP/XML/
  MPX/MPD/PMXML samples; ~283 MB; **git-ignored**). Richest source for round-trip coverage.
- `tests/fixtures/ifc/` — git clone of https://github.com/buildingSMART/Sample-Test-Files
  (23 `.ifc`; ~16 MB; **git-ignored**).
- `tests/fixtures/committed/` — **commit these** (small, deterministic):
  - `engineering-community-primavera-sample.xer` (53 KB real construction schedule; 55 tasks,
    2 calendars, 21 resources, 59 relationships) — from
    https://www.theengineeringcommunity.org/primavera-sample-project-schedule-xer-construction-file/
  - 2–3 small `.mpp` / `.xml` / `.mpx` copied from `mpxj-samples/` to cover MPP + P6 XML paths.
  - 1 small `.ifc` (e.g. `wall-with-opening-and-window.ifc`) copied from `ifc/`.
  - `SOURCES.md` recording the provenance + license of each committed file (so the repo can go
    public later without surprises).
- **Manual / skipped:** PlanAcademy WBS templates (email/form-gated; optional manual download);
  NAVFAC cpm-ss templates (**paid ~$97; skip** unless specifically needed).

## Performance budget
- Import a 10k-activity schedule < 30 s (excluding cold JVM start).
- Full round-trip < 60 s.

## Definition of done
Lossless round-trip on every committed fixture; golden assertions pass; calendar fidelity
verified; edge cases covered; coverage on the import module ≥ 90%.
