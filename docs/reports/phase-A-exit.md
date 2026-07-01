# Phase A Exit Report — Productionize (deployable & restart-safe)

Phase A makes the verified engine **deployable and restart-safe**: real persistence, a durable job queue,
real P6 import, real authN/Z + multi-tenancy, calendar-correct metrics, containerization, observability +
a claims-grade audit log, and tested backups. Every component was built strict-TDD (RED committed first,
never weakened) and gated by **two independent subagents** — a code-reviewer and a falsification verifier
whose sole job was to break the gate. Each component has its own exit report.

## Components + gates
| Component | Gate | Exit report |
|---|---|---|
| **A5 Working-time** | CPLI + PV/EVM curve in working days under the governing calendar; no-leakage property | `working-time-exit.md` — PASS |
| **A1 Persistence** | authoring + baselines survive a **process restart** on Postgres; migrations-on-boot drift-free; ADR-0001 immutability in the DB | `persistence-exit.md` — PASS |
| **A2 Job queue** | durable Redis-Streams queue: idempotent, killed-worker recovery, dead-letter; no inline executor in the served path | `job-queue-exit.md` — PASS |
| **A3 Real MPXJ import** | a real committed P6 XER imports through the served job, **persists**, is readable, survives restart; uri path-traversal-contained | `import-served-exit.md` — PASS |
| **A4a OIDC/JWKS** | RS256 verified against a JWKS (rotation, exp, iss/aud); alg:none + RS256→HS256 confusion blocked; fail-closed default | `oidc-auth-exit.md` — PASS |
| **A4b Tenant isolation** | cross-tenant access impossible across the project + job surface (even org-wide); imports tenant-bound | `tenant-isolation-exit.md` — PASS |
| **A6 Containerize + deploy** | health/readiness probes (gated) + Dockerfiles/compose/Helm/worker/smoke artifacts (`docker compose config` valid) | `deploy-exit.md` — PASS (artifacts); live bring-up → CI |
| **A7a Audit log** | every state change emits a persisted, tenant-scoped provenance row; one-hop query; restart-safe | `audit-log-exit.md` — PASS |
| **A7b Telemetry** | Prometheus `/metrics` (bounded cardinality, counts 5xx) + JSON logging + optional OTel/Sentry | `telemetry-exit.md` — PASS |
| **A8 Backups/DR** | backup → wipe → restore reproduces data exactly (incl. self-FK hierarchies); pg_dump scripts + RPO/RTO | `backup-dr-exit.md` — PASS |

**Full functional suite: 389 passed, 1 skipped** (`-m "not benchmark"`); the slow public-data CV run is the
single opt-in skip. All core modules ≥90% coverage.

## Phase A gate — the end-to-end flow
The runbook's Phase A gate is: *real P6 XER → import → persist → forecast (real Monte Carlo) → narrate →
approve, on a deployed multi-tenant stack that survives restart, with the boundary guarantees (409
baseline-immutable, 403 HITL) intact and telemetry + backups in place.*

This spine is proven **piecewise by the component gates**, on real Postgres / real MPXJ where applicable:
- **import → persist → readable → survives restart:** A3 served test (real XER + SqlAlchemyStore + fresh-engine read).
- **forecast (real Monte Carlo) → narrate → approve + 409/403 boundaries:** the MVP e2e (`tests/api/test_api_e2e_mvp.py`, real SRA/CPM) + the narrative HITL tests.
- **multi-tenant isolation:** A4b (parametrized cross-tenant 403, even for owner).
- **telemetry + backups in place:** A7b `/metrics` + A8 backup→restore round-trip.

The **single live deployed-stack walkthrough** (one `docker compose up` + `deploy/smoke_test.py` against
the running stack) is the **CI/deploy-lane** step — see `BLOCKERS.md`: the open-weights LLM server needs a
GPU + multi-GB weights (opt-in profile), `helm lint` needs helm (absent here), and a full multi-image
build + Keycloak realm + OIDC-token mint is not reliably verifiable in a single sandbox session. The
artifacts + the runnable smoke test are in place; this is where the live e2e runs.

## Posture / decisions locked this phase
ADR **0010** Apache-2.0, **0011** complement-P6-and-author, **0012** Redis-Streams queue. New isolated
extras: `capture` (open3d), plus `redis` / `pyjwt[crypto]` / `cryptography` / `prometheus-client` in the
api+dev sets. Dual-subagent self-gating caught (and we **fixed**, not deferred) a real defect in every
component — working-time axis, persistence re-run/immutability, queue crash-window, import path-traversal,
auth fail-open, tenant job-result leak, worker exit-on-idle, metrics-blind-to-5xx, empty-backup +
self-FK-restore.

## Open items (logged in BLOCKERS.md — all environment/CI-lane, none fabricated)
- Live full-stack `docker compose up` + e2e smoke + `helm lint` → CI/deploy lane.
- A4c WBS-branch RBAC; `tenant_id` backfill + fail-closed flip; `_check_project_access` double-load perf;
  portfolio-snapshot tenant tagging — sequenced follow-ups.

**Phase A: components A1–A8 all gated PASS; the live deployed-stack e2e is the CI step.** Next per the
runbook: **Phase B** (practitioner workflow) → G → F → V → D → E.
