# BLOCKERS

Append-only log of blockers hit during the autonomous build (per the Section-0 operating contract).
Each entry: what blocked, why, options, recommendation, and status. A blocker never licenses
fabricating a number, weakening a gate, or relaxing a safety contract — it parks a component and we move
to the next independent one.

Environment baseline (probed at run start, 2026-06-02):
- Docker installed (29.5.2) but **daemon DOWN**; `docker info` fails.
- Redis **absent** (`redis-server` not found).
- Java **17.0.12** present (MPXJ/JPype path viable).
- GPU **NVIDIA RTX 4090** present; PyTorch not yet installed.
- Network available (verified earlier by Open3D dataset fetch).

---

<!-- entries appended below, newest last -->

## A6 — full-stack `docker compose up` + e2e smoke: artifacts delivered, live verification deferred to CI/deploy lane
Logged 2026-06-03. The A6 *artifacts* are committed and the cleanly-verifiable parts pass (health/readiness endpoints gated green; `docker compose config` validates). The runbook's A6 gate ("one command brings up a working stack" + e2e against it) is **not machine-verified in this session** because:
- **Open-weights LLM server** (compose `llm` profile: vLLM + a multi-GB model + a GPU) cannot come up in a sandbox; it's deliberately opt-in (`--profile llm`). The core stack (api/worker/postgres/redis/keycloak/ui) does not require it.
- **`helm lint`/`helm template`** — `helm` is not installed in this environment, so the chart (`deploy/helm/throughline`) is written but not locally linted.
- A live multi-image build (API+JRE deps, UI/pnpm) + Keycloak realm provisioning + OIDC token minting for the smoke test is a multi-minute, flaky operation beyond a single session's reliable verification.
- **Options:** (a) run the bring-up + `deploy/smoke_test.py` in a CI/deploy lane (recommended — that's where `docker compose up` + the e2e smoke belong); (b) provision a Keycloak realm export (`deploy/keycloak/*.json`) so the OIDC path is exercised; (c) install helm in CI for chart lint/template.
- **Recommendation:** treat live full-stack bring-up + smoke as the **Phase A gate** verification in CI (the artifacts + the runnable smoke test are in place); proceed with A7/A8 meanwhile.

## ~~Known-flaky: capture registration translation-recovery assertion~~ — RESOLVED 2026-06-03
The brittle `np.allclose(transformation[:3,3], t, atol=0.03)` (sensitive to RANSAC rotation/translation
trade-off) was replaced with a robust **point-agreement** check: the solved transform must act like the
known (R,t) on the cloud (mean point error < the rmse gate). Confirmed stable **10/10** runs. The spec
gates (fitness>0.6, rmse<3cm) remain asserted. Fixed, not just logged.

## A4b tenant isolation — accepted residuals (not gate-blocking; tracked follow-ups)
Logged 2026-06-03. The A4b gate (cross-tenant impossible across the project-scoped surface + job results) is met; these are documented carry-forwards, not silent gaps:
- ~~**`tenant_id` backfill + fail-closed flip (S2).**~~ **RESOLVED 2026-06-03** (`docs/reports/tenant-fail-closed-exit.md`). `create_app(strict_tenant=True)` / `TL_STRICT_TENANT=1` flips tenant isolation to **fail-closed** via the unified `_tenant_value_ok` helper, applied uniformly across `_check_project_access` (every project-scoped endpoint incl. period/baseline checks), the `/projects` + `/portfolio` filters, and `_job_tenant_ok` (job status/result/promote). `persistence.backfill_tenant(engine, tenant=)` stamps legacy NULL-tenant projects (idempotent, real-PG tested). Default stays fail-open (single-tenant back-compat; 489 suite green). **Operator runbook:** backfill → set `TL_STRICT_TENANT=1`. (Out of scope by design: `/audit` is an always-fail-open provenance read of the principal's own-tenant events — cross-tenant audit is still excluded.)
- **`_check_project_access` double project load (N1).** Every project-scoped endpoint loads the project once for the 404 check and again inside the tenant check; on `SqlAlchemyStore` that's two full eager loads per request. Recommendation: pass the already-loaded `proj` object into `_check_project_access` (one load) — a perf refactor, correctness unaffected.
- ~~**A4c — WBS-branch RBAC scoping**~~ **RESOLVED 2026-06-03** (`docs/reports/wbs-branch-rbac-exit.md`): `Principal.wbs_scope` + `_wbs_visible_codes` subtree filter on /activities, /cpm, /relationships, /flowline (per-activity reads); CPM math whole-network; fail-closed on unknown scope; project-level aggregates (metrics/health/export) are the documented boundary.
- **Portfolio snapshot tenant tagging.** `/portfolio` filters by a snapshot's optional `tenant` field; the in-memory snapshot shim is legacy-untagged until portfolio persistence stamps `tenant` at the source (pairs with the deferred portfolio-persistence pass from A1).

## B1 status-update cycle — progress-subsystem persistence is the shared follow-up (not gate-blocking)
Logged 2026-06-03. The B1 gate (open period → bulk actuals → review queue → immutable audited close; ingest→re-forecast; baseline untouched) is met. The status-period lifecycle lives in the in-memory `progress.ProgressStore`, exactly as observations/actuals/transformations already do — `SqlAlchemyStore.progress` is also the in-memory store (the documented A1 progress-persistence carry-forward). So:
- **Durable persistence** of the whole progress subsystem (`ProgressObservation`/`ActualEvent` tables already exist in `models/observation.py`; a `StatusPeriod` table does **not** yet) is one coherent follow-up: wire `SqlAlchemyStore` to read/write observations + actuals + periods, add a `StatusPeriod` model + migration, so periods/actuals survive a restart.
- **Options:** (a) do the full progress-persistence pass (observations + actuals + transformations + periods) before Phase D production-hardening — recommended, it's one schema/repo pass; (b) persist periods alone now (smaller, but leaves the rest in memory — inconsistent). 
- **Recommendation:** (a), batched with the A1-carried progress/portfolio persistence, in the production-hardening pass before E. Until then periods are in-memory like their siblings (honest, consistent — not a silent gap).

## Phase G (reality-capture CV) — real datasets + model training are gated (synthetic factory is the runnable backbone)
Logged 2026-06-03. Phase G's CV model training (G2 PTv3 3D-seg, G3 Mask2Former/YOLO 2D, G4 scan-vs-BIM %C) cannot be machine-completed in this session for two reasons; the **G1 synthetic-from-BIM factory IS built + gated** (it needs none of these), and the real loaders share its output schema so a fine-tune swaps only the data source:
- **Signed data agreements / multi-GB downloads.** S3DIS (buildingparser.stanford.edu), ScanNet (scan-net.org — requires accepting terms + a signed form), Semantic3D, SLABIM (arxiv 2502.16856 + repo), and the as-built-BIM benchmark are gated behind registration/terms and are far too large to commit. **Options:** (a) a first-run download script + `SOURCES.md` (per dataset, with the terms link) run on a GPU/data lane — recommended; (b) ship only the synthetic-from-BIM corpus as the redistributable default (G1, done) and document real-data fine-tuning as opt-in. **Recommendation:** (a)+(b) — synthetic backbone in CI, real loaders behind a documented opt-in fetch.
- **GPU training stack not installed.** `torch` is absent here; G2/G3 also need `pointcept`/`MinkowskiEngine`-or-`spconv`/`mmsegmentation`-or-`ultralytics` (heavy, CUDA-specific). The RTX 4090 makes training HW-feasible, but the install + multi-hour/day training runs belong on a self-hosted `slow`/GPU CI runner. **The committed metrics file + non-regression gate (per the runbook) must pin the ACHIEVED held-out number, never an aspirational one** — so those gates are produced on the GPU lane, not fabricated here.
- **Net effect on the runbook:** G1 (synthetic factory) is delivered + gated now. G2–G6 (trained 2D/3D models, scan-vs-BIM F1/%C-RMSE, wiring trained detection into the M5 loop, live capture + 3D overlay + field app) are sequenced for the GPU/data lane and must not be marked PASS until their committed held-out metrics exist. `capture.py`'s pluggable geometric-default detection hook stays the honest default until trained weights land (ADR 0004 posture).

## V3 mutation testing (mutmut) + native fuzzing (atheris) — Linux/CI lane, not the Windows dev box
Logged 2026-06-04. V3's cross-platform half (Hypothesis fuzzing of the authoring guardrail, the copilot
faithfulness gate, and the vLLM parser) is **built + green now** (`tests/fuzz/test_fuzz_guardrails.py`, 700
random examples, no counterexample → no random input corrupts the schedule, commits past the gate, or
surfaces a fabricated number). The two tools that must run on Linux are blocked on this Windows host:
- **mutmut 3.5** prints *"To run mutmut on Windows, please use the WSL"* (native Windows unsupported — boxed/
  mutmut#397). It installs but refuses to mutate here.
- **atheris** fails to build a wheel on Windows (libFuzzer/Clang toolchain). Linux-only by design.
- **Resolution (committed, not fabricated):** the `[tool.mutmut]` config (paths = the correctness-critical
  modules cpm/dcma/evm/sra/bayes/reforecast/authoring; runner = their fast golden/contract subset) and the
  `tests/fuzz/atheris_targets.py` raw-byte fuzz target are committed and run on the GPU/CI **Linux lane**
  (same lane as the GPU model evals). The **mutation-score gate is pinned to the ACHIEVED number on the
  first Linux-lane run, then enforced non-regression** — never an aspirational number set here. Until that
  lane runs, the EVIDENCE report carries no fabricated mutation score; V3's machine-verifiable claim today
  is the Hypothesis result above.

## D1 trivy container scan — Linux/CI lane (Go binary, not on the Windows dev host)
Logged 2026-06-04. D1's dependency scanning is fully delivered + verified on this host: pip-audit (172
Python deps → 0 vulns) and pnpm audit (UI → 0 vulns after fixing 3 dev-only advisories: esbuild/vite/vitest
bumped, 62 UI tests still green). The CycloneDX Python SBOM is generated + committed. The only piece that
cannot run here is **trivy** (the container/filesystem scanner) — it is a Go binary not installed on
Windows, and it scans built Docker images. It runs on the GitHub Actions Linux lane (`.github/workflows/
security.yml`, `aquasecurity/trivy-action`, fail on HIGH/CRITICAL, both ./Dockerfile and ./ui/Dockerfile).
Same posture as the GPU/mutmut/atheris lanes: authored + wired, executed on CI, not fabricated here.

## D3 DB row-level security + persisted retention — depend on Track B (durable persistence)
Logged 2026-06-04. D3 (data-protection/tenancy) is delivered at the app layer: HTTPS enforcement
(TL_REQUIRE_HTTPS), tenant export (GET /tenant/export), tenant erasure (POST /tenant/erasure, owner-only,
confirm-token, audited tombstone), and a cross-tenant isolation sweep over the live route table — all on the
store interface (InMemoryStore now; SqlAlchemyStore equivalents = Track B). Two pieces require the persisted
store and are deferred to the Track B durable-persistence pass (before Phase E):
- **Postgres row-level-security** (a tenant_id RLS policy enforced in the DB, defense-in-depth beneath the
  app-level A4b gate) — needs the SQL store + migrations.
- **Enforced retention** (scheduled auto-purge + retention columns) — needs persisted rows; today erasure is
  on-demand via the endpoint. `export_tenant`/`purge_tenant` must also be implemented on SqlAlchemyStore.
These are app-correct now (the gate + on-demand erasure work); the deferral is the DB-enforced layer only.

## D4 HTTP 50-100k concurrent-load run — deploy lane (needs the deployed stack)
Logged 2026-06-04. D4's ENGINE scale is proven HERE with real numbers (cpm.compute 50k=2.16s/100k=4.77s,
near_critical 100k=2.83s, peak 104MB, linear; budgets enforced in tests/scale/). The HTTP-stack 50-100k
CONCURRENT-load run needs the deployed Postgres + a load generator, so it runs on the deploy lane (same
posture as trivy/GPU): the harnesses are committed (loadtest/locustfile.py + loadtest/k6-smoke.js) with
latency thresholds (p95<1.5s, errors<1%); the run seeds a 50-100k project on the deployed stack and records
achieved p50/p95/throughput. locust is a deploy-lane dep (absent in base/CI); k6 is a Go binary.

## B.3 Postgres row-level-security — defense-in-depth deferral (app-gate enforces + is tested)
Logged 2026-06-04. Track B.3 delivered SqlAlchemyStore.export_tenant/purge_tenant (the /tenant/* endpoints
now work on the production store; cascade-deletes projects+baselines+forecasts+progress+audit; restart-safe;
3 tests on testcontainers PG). Postgres ROW-LEVEL-SECURITY (a tenant_id RLS policy in the DB) is deferred as
defense-in-depth, NOT a functional gap: tenant isolation is already enforced at the app layer (A4b strict
_tenant_value_ok on every project-scoped read/write + the job-result IDOR fix) and proven by the D3
cross-tenant sweep over the live route table. A real RLS layer requires per-session `SET app.tenant` GUC +
policies on every tenant-scoped table + the store setting the GUC from the principal each session (else the
policy either returns nothing or is bypassed by the app role) — a deep query-path integration. It adds
belt-and-suspenders beneath an already-enforced+tested gate; sequenced as a future hardening, not a release
blocker.
