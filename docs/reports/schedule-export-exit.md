# B2 Exit Report — Schedule Export (XER + P6-XML, round-trip-isomorphic)

Phase B, component B2 (runbook §4). **A project exports to P6 XML (PMXML) and Primavera XER and
re-imports isomorphically** — leaf-activity identity, durations, planned dates, logic (rel type + lag),
multi-calendar masks, and WBS structure all survive the round trip — exposed as a tenant-scoped, audited
`GET /projects/{id}/export?format=pmxml|xer` endpoint. This is the export half of the "complement P6"
posture (ADR 0011): we read *and* write the industry interchange formats via MPXJ (ADR re: import). Strict
TDD; dual self-review (a verifier tasked with finding data the round trip silently drops).

## What changed
- **`importer.export_schedule(project, fmt, path)`** accepts `fmt="xer"` (in addition to
  `pmxml`/`xml`/`primavera`): the writer is selected at the end — `PrimaveraXERFileWriter` for XER,
  `PrimaveraPMFileWriter` otherwise.
- **`_stamp_dates_duration(task, activity, ...)`** now sets `setPlannedStart` / `setPlannedFinish` /
  `setPlannedDuration` alongside `setStart`/`setFinish`/`setDuration`. **MPXJ's XER writer persists target
  dates and the authored duration via the PLANNED fields**, not the current-date/current-duration fields —
  so without this, every activity's dates and duration were silently lost on XER export (see Blocker B1).
- **`_task_duration(task)`** returns `getDuration()` or falls back to `getPlannedDuration()` when the
  former is None (a re-imported XER carries the authored duration in the planned field). Used by
  `import_schedule` so the read side is symmetric with the write side.
- **`GET /projects/{project_id}/export?format=`** (`api.py`): resolves the project (404), enforces
  `_check_project_access` (403 cross-tenant, tenant-check-first), rejects unknown formats (422), exports to
  a temp file that is always unlinked in `finally` (no leak), records a `schedule.export` audit row, and
  returns the bytes as an attachment (`application/xml` for PMXML, `application/octet-stream` for XER).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| XER export → re-import preserves leaf identity + durations + planned dates + SS-lag logic + 2 calendar masks + WBS node | **verified on a rich project**; durations exact, dates to the day (reviewer + verifier each rebuilt 3 distinct rich projects: 0 failures) |
| Fix is load-bearing (not cosmetic) | verifier: on a re-imported XER raw `getDuration()→None` (pre-fix path → duration **0**, the exact prior break) while `getPlannedDuration()→40.0h` (post-fix → **5**); reviewer reverted the export to `setStart`-only → test FAILS with `A1000 duration lost: 0 != 5` |
| PMXML round-trip not regressed by the new `setPlanned*` calls | verified (`test_roundtrip_lossless`, 4 fixtures: codes/rels/calendars/planned-dates/WBS/hash all intact) |
| Endpoint tenant-scoped + audited + 422 on bad format + no temp leak | verified (`test_export_endpoint_returns_reimportable_file_and_audits`: 200 re-importable, cross-tenant 403, `schedule.export` audit row, bogus→422) |
| Test STRENGTHENED, not weakened | `git diff`: the weak `network_version_hash`-only assertion (which omits dates/durations and is confounded by the summary-task-as-activity modelling) was **replaced** by explicit per-activity duration + planned-date + logic + calendar + WBS assertions |
| Coverage on `importer.py` | **94%** (≥90) |
| Import suite | **19 passed** |
| Full functional suite | **391 passed, 1 skipped, 15 deselected (benchmarks)** |

## Self-gating result
- **code-reviewer:** **PASS** — confirmed B1 closed with a verified regression guard (reverted the fix →
  test fails with the B1 symptom; restored clean), test strengthened, PMXML not regressed, importer 94%,
  19/19 import tests pass.
- **verifier (falsification):** **GATE HOLDS** — re-attacked the prior break on 3 distinct rich projects
  (durations 5/3, 12/7, 1/20; FS/SS/FF + lag; Jun/Mar/Dec dates) → 0 losses; proved the fix is load-bearing
  via raw-MPXJ probing; PMXML not regressed; importer 94%; full suite green; test strengthened not weakened.
- **Blocker B1 — FOUND THEN FIXED (per the "fix what you find" standard):** the first implementation passed
  a hash-only oracle while XER export silently dropped **every** activity's planned dates and durations
  (5→0, dates→None). Both subagents falsified it. Root cause + fix above. The oracle itself was the defect —
  `network_version_hash` covers source codes / relationships / calendars but **not** dates or durations — so
  the gate's test was strengthened to assert the data the hash omits.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test — RED-first, strengthened
  in GREEN) — **met.**

## Out of scope (noted, not blocking)
- **Synchronous export on the request thread.** `GET /export` runs the MPXJ write inline. Fine for
  MVP-scale schedules; large exports should move to the job queue (same pattern as forecast/import). Logged
  as a follow-up, not a B2 blocker (B2 is "produce a re-importable file", which holds).
- **Calendar-exception `name` and exact WBS `code` strings do not round-trip** — the round trip asserts
  calendar *masks* and WBS *structure* (node presence), documented in both test docstrings. MPXJ/format
  fidelity limitation; out of the B2 gate.

**Gate: B2 (schedule export — XER + P6-XML, round-trip-isomorphic) — PASS.**
