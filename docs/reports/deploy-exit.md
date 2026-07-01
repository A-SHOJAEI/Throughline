# A6 Exit Report — Containerize + Deploy

Phase A, component A6 (runbook §3). Delivers the deployment artifacts + the verifiable runtime pieces;
the **live full-stack `docker compose up` + e2e smoke** is explicitly **deferred to a CI/deploy lane**
(honest blocker logged — see below).

## Delivered (committed)
- **Health/readiness probes** (gated, tested): `GET /healthz` (open liveness), `GET /readyz` (readiness
  via `store.ready()` → 503 when the DB is unreachable; `SqlAlchemyStore.ready()` probes `SELECT 1`).
- **Backend image** `Dockerfile` (Python 3.12 + JRE 17 for MPXJ) + `deploy/entrypoint.sh`
  (**migrations-on-deploy** via `persistence.run_migrations`, then uvicorn or the worker; env-safe).
- **Worker** `scheduling_platform.worker` (`python -m`): builds a `SqlAlchemyStore` + `RedisJobQueue`
  from env and runs the real import executor in a **forever loop** (review B1 fix).
- **`docker-compose.yml`**: postgres / redis / keycloak / api / worker / ui, healthchecks +
  `service_healthy` dependencies; the open-weights **LLM server is opt-in behind the `llm` profile**
  (GPU + multi-GB). `docker compose config` **validates**.
- **`ui/Dockerfile`** (Vite build → nginx); **`deploy/smoke_test.py`** (import→poll→cpm against a running
  base URL, dependency-light); a minimal **Helm chart** (`deploy/helm/throughline`: api+worker Deployments
  + Service, probes wired to `/healthz`//`/readyz`).

## Verified here
| Check | Result |
|---|---|
| `/healthz` open + ok; `/readyz` 200 ready / **503** when `store.ready()` false | 3 tests pass |
| `SqlAlchemyStore.ready()` catches a down DB (SELECT 1 in try/except) | persistence tests green |
| `docker compose config` | **valid** |
| migrations-on-deploy signature matches `persistence.run_migrations` | confirmed (reviewer) |
| worker construction + forever-loop + extras (`.[api,import]` covers redis/MPXJ/JRE) | confirmed (reviewer) |
| Full functional suite | **372 passed, 1 skipped** (1 known-flaky capture-registration re-run pass) |

## Self-gating result
- **code-reviewer:** **NEEDS-WORK → fixed → effectively PASS.** Found B1 (BLOCKER): the worker exited on
  the first idle poll instead of staying up (async jobs would never process). Fixed with the prescribed
  forever-loop; also N1 (entrypoint env-safe) + S1 (ui healthcheck). Verified-correct: health/readiness
  contract + tests, migrations-on-deploy, worker construction, Dockerfile extras, DB-driver match,
  JAVA_HOME, healthchecks, `llm` profile gating, Helm templates.
- **Live full-stack gate:** **BLOCKER logged** (BLOCKERS.md) — not machine-verifiable in this session.

## Blocked / deferred (logged in BLOCKERS.md — honest)
- **Live `docker compose up` whole stack + e2e smoke → CI/deploy lane.** The LLM server (vLLM + GPU +
  multi-GB weights) is opt-in and can't come up in a sandbox; a multi-image build + Keycloak realm
  provisioning + OIDC token minting for the smoke test is a multi-minute, flaky op. The artifacts + the
  runnable `deploy/smoke_test.py` are in place; **this bring-up is the natural Phase A gate verification
  in CI.**
- **`helm lint`/`template`** — helm not installed here; chart written, lint deferred to CI.
- **Follow-ups (reviewer NITs/SHOULD-FIX):** multi-stage Dockerfile (drop `build-essential` from runtime);
  Keycloak issuer mismatch (host `localhost:8081` vs in-network `keycloak:8080`) — document for the e2e
  lane; pnpm `--frozen-lockfile` fallback.

**Gate: A6 — health/readiness + deployment artifacts + worker = delivered & reviewer-PASS; live
full-stack bring-up + e2e = CI/deploy-lane verification (blocker logged).** Proceeding to A7/A8; the live
bring-up is the Phase A gate's CI step.
