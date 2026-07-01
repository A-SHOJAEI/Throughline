# A3 Exit Report — Real MPXJ Import Behind the Job (+ persist)

Phase A, component A3 (runbook §3). A real P6/MSP file now flows through the served, **queued + persisted**
path — `POST /imports` → import job → real `org.mpxj` read (JVM) → canonical model → **persisted in
Postgres** → readable via the API → survives a process restart. No stub on the import path. Strict TDD;
dual self-review gate. Verified on **real MPXJ + real Postgres**.

## What changed
- `executors.py`: `import_executor(store, *, import_root)` — for `kind=="import"` runs
  `importer.import_schedule(uri)` and `store.add_project(project)`, returning `{project_id, activities,
  provenance:{engine:"mpxj",...}}`. The `uri` is **contained** to `import_root` (resolved containment via
  `is_relative_to`) — a path escaping the root is refused (`PermissionError`), closing the
  arbitrary-file-read / path-traversal surface.
- `api.py`: `ImportIn.uri` (the uploaded file's server-side path / object-store URI). `POST /imports`
  enqueues a real `import` job (routed through the A2 queue).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| **Real import (no stub)** | the committed `engineering-community-primavera-sample.xer` imports via the real JVM; result `provenance.engine == "mpxj"`. Verifier independently parsed it: **55 activities / 59 relationships / 2 calendars / 4 WBS nodes**. |
| **Persisted** | after the job, a **separate** connection counts `activity=55, relationship=59, calendar=2, wbs_node=4` on disk — exactly the reported activity count; no cascade gap (importer creates only Project/Activity/Calendar/Relationship/WBSNode, all cascaded). |
| **Readable + restart-safe** | `GET /projects/{id}/activities` returns 55; a fresh engine after dispose reloads the project AND its child graph (`len(activities)==55`, `relationships>0`). |
| **Path-traversal refused** | `/etc/passwd`, `..` traversal, absolute-outside, and a prefix-sibling dir are all refused with `PermissionError` (the committed XER under the root still imports). |
| **Coverage** | `executors.py` **100%**. |
| **Full functional suite** | **346 passed, 1 skipped**; existing `tests/import` fidelity suite green. |

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** — BLOCKER (unvalidated `uri` = arbitrary server-side file read
  reachable by an authenticated token) + SHOULD-FIX (restart test only checked the Project row). Fixed
  (mandatory `import_root` containment + child-graph restart assertions); re-review **PASS** ("prior
  BLOCKER cleared"; independently verified the prefix-sibling escape is also refused).
- **verifier (falsification):** **GATE HOLDS** — confirmed the real JVM ran, the graph is genuinely on
  disk via a separate connection, the restart is a true cold-engine read, the count parity cross-checks
  two independent paths (job payload vs a fresh DB SELECT), 100% coverage, no weakened test (clean TDD
  history).
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced (honest)
- **Upload → object storage** (multipart receipt, writable upload root under the same containment) → **A6**.
- **Tenant stamp on imported projects** + per-job-result access control → **A4** (authN/Z + multi-tenancy);
  currently imported projects inherit the same "org-wide roles see all" model as authored ones.
- Forecast / scenario / narrative **real executors** are wired in their own phases (A3 covers the import kind).
- A TOCTOU note for when A6 introduces a *writable* import root (containment resolves symlink state at
  call time).

**Gate: A3 — PASS.**
