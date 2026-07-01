# Component: API Layer (FastAPI over the engine)  (Roadmap Phase 6 / UI, §6.1, §6.4)

## Purpose
A contract-tested HTTP surface over the verified engine (importer / cpm / dcma / sra / bayes / evm /
rcpsp / pareto / recipes / rag / agent / narrative) so the UI — and future integrations — can drive it.
Resource-oriented CRUD + explicit **job endpoints** for heavy/async work. The whole point: expose the
engine **without weakening any domain guarantee at the boundary** (baseline immutability, narrative
HITL, provenance).

## Behavior / interface
- **Resource endpoints (CRUD/read):** `projects`, `schedules`/`versions` (baseline vs forecast),
  `activities`, `wbs`, `calendars`, `resources`, `health` (DCMA/GAO report), `metrics` (EVM + Earned
  Schedule), `narratives`.
- **Job endpoints (async, heavy):** `POST /imports` (XER/MPP/IFC), `POST /scenarios` (RCPSP/optioneering),
  `POST /forecasts` (Monte Carlo SRA), `POST /narratives` (generate). Each **enqueues** and returns
  `202 {job_id, status_url}`; `GET /jobs/{id}` polls `{status, result_url?}`. (MVP queue may be a threaded
  executor; the *contract* is the handle pattern, not the backend.)
- **HITL:** `POST /narratives/{id}/approve` is the only finalize path — authorized approver only; mirrors
  `agent.approve`; cannot finalize a rejected/unvalidated run.
- **AuthN/Z:** OIDC bearer; role + project scoping (scheduler / controls / PM / superintendent / exec /
  owner), heading toward WBS-branch RBAC (NFR). OpenAPI 3.1 schema auto-generated; schema-first.

## Locked decisions that apply
ADR 0001 (no endpoint mutates an approved baseline), ADR 0005 + ADR 0009 (narrative endpoints enforce the
validator + human approval; no endpoint lets anything write the authoritative schedule unvalidated),
ADR 0002, ADR 0008. Heavy ops are async jobs, never synchronous request work.

## Tests to write FIRST
- **contract (endpoint):** request/response schema validation; status codes; the **job-handle pattern**
  (`202` + handle → poll → result); the generated OpenAPI schema matches the typed models.
- **contract (domain guarantees at the boundary — headline):**
  - **no endpoint mutates an approved baseline** — a PUT/PATCH targeting an approved `BaselineVersion`
    is rejected (ADR 0001); a forecast/scenario write never alters the baseline.
  - the narrative **finalize endpoint requires an authorized approver** and refuses to finalize a
    rejected/unvalidated run (ADR 0005/0009); the API exposes no LLM write path.
  - every auto-derived value in a response carries provenance.
- **auth/RBAC:** role/project-scoped requests only see/act on permitted resources; unauthorized → 403.
- **property (Hypothesis):** job submission is idempotent (same import twice is safe); job ids unique;
  polling a finished job returns a stable result.
- **benchmark:** CRUD latency budget; `POST` job endpoints return immediately (heavy work is async).

## Public data for validation
The committed fixtures drive the import/forecast/narrative endpoints in tests; synthetic for property.

## Definition of done
Full endpoint contract coverage; the three domain guarantees enforced at the API boundary
(baseline-immutability, narrative-HITL, provenance); OpenAPI 3.1 schema generated; auth/RBAC tested;
coverage ≥ 90% on the API module. Foundation for the UI.
