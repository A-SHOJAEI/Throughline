# Throughline — Autonomous Build Runbook

**The single document Claude Code follows to build the rest of Throughline end-to-end, on its own, to a top-notch open-source release.** Nothing here is deferred: the full reality-capture computer-vision and model-training work is in scope. Companion to `AI_Scheduling_Platform_Roadmap.md`, `Operating_Playbook_Cowork_Code_Design.md`, `Throughline_Build_Sequence_to_OpenSource.md`, and the per-component specs already in `repo-starter/docs/specs/`.

---

## 0. Operating contract — how to run this autonomously

You (Claude Code) execute Sections 4→10 **in order**, one component at a time, with no human in the loop except at the explicit STOP points. The discipline that has held for the whole build still holds:

**The non-negotiables (locked — see `docs/adr/`):**
- **Strict TDD.** For every component: write the tests FIRST, commit them RED and separately, then implement to GREEN without modifying the tests; never weaken a test to pass.
- **The engine is the only domain authority.** Deterministic CPM/CP-SAT/Monte-Carlo own all dates and numbers; ML and LLMs only *propose, predict priors, retrieve, and explain* — they never write the authoritative schedule (ADR 0005), and the orchestration graph is the in-house deterministic one (ADR 0009).
- **Baselines are immutable** (ADR 0001); progress is evidence, never an overwrite; provenance on every auto-derived value.
- **Public-data + synthetic validation is the quality bar** (next point).

**Because there are no human testers, automated validation IS the quality gate.** For every component, the "definition of done" must be met by machines, not by hoping:
- golden/oracle tests, property-based tests (Hypothesis), public-benchmark regression, statistical calibration (Brier/CRPS/coverage), contract/audit tests, and — for the CV/ML models — held-out accuracy on public datasets with committed metric thresholds.
- **mutation testing** (`mutmut`) on every new correctness-critical module (engine math, validators, mapping, model glue) to prove the tests actually bite.
- **fuzzing** (Hypothesis + `atheris` where useful) on parsers, the API, and the LLM guardrail.
- coverage ≥ 90% on core modules.

**Self-review + self-gating (replacing Cowork's per-gate verification):**
1. After implementing each component, run the `code-reviewer` subagent.
2. Then spawn a **second, independent `verifier` subagent** (read-only) whose sole job is to try to FALSIFY the gate — look for hard-coded values, vacuous assertions, weakened tests vs git history, fail-open validators, and unmet acceptance metrics. A component is **done only when both subagents return PASS and every numeric acceptance threshold in its spec is met.**
3. Record the gate result in `docs/reports/<component>-exit.md` (the established template) with the real measured numbers.

**STOP and log a blocker (don't improvise) when:** a spec conflicts with an ADR; an acceptance threshold cannot be met after a genuine effort; a dataset/license is unavailable or non-redistributable; or a decision is needed that isn't covered here. Append the blocker (with options + your recommendation) to `BLOCKERS.md`, commit it, and continue with the next *independent* component. Never fabricate a number, weaken a gate, or relax a safety contract to get past a blocker.

**Commit discipline:** `test(x): …` (RED) → `feat(x): …` (GREEN) → `fix(x): …` (review fixes) → `docs:` for specs/reports. Conventional commits; keep the `Co-Authored-By` trailer. Commit the existing/new docs at the start of each phase.

**Order of authority:** this runbook → the per-component specs in `docs/specs/` → `CLAUDE.md` → the ADRs. If two disagree, the ADRs win on architecture; otherwise the more specific spec wins; log the conflict.

---

## 1. Posture & defaults (locked for autonomous run; change only via a new ADR)

- **License: Apache-2.0** (max adoption for OSS) — record as `docs/adr/0010-license-apache-2.md`.
- **Product posture: complement P6 *and* author natively.** Robust round-trip import/export/sync with P6/MSP (the wedge) AND full in-app + natural-language authoring/generation (resources are unlimited, so build both) — `docs/adr/0011-posture-complement-and-author.md`.
- **Validation posture (no human testers): maximize public-data + synthetic + calibration evidence**; treat real-world/practitioner validation as a **post-launch community feedback loop**, and say so honestly in the README. External certification (SOC 2, third-party pen-test) and forensic-expert sign-off are **post-launch**, not release blockers.
- **Models: train real ones.** No restriction on downloading datasets or training; the CV and forecasting models are trained and their weights versioned (Git LFS or a release artifact), with reproducible training scripts and committed eval metrics.
- **Self-hostable by default:** ship an open-weights LLM path (e.g., a Llama/Qwen-class served via vLLM) as the default for the LLM features so the open-source product runs without a paid API key, with a proxy option for hosted models.

---

## 2. The build sequence (gates are automated)

| Phase | What | Done when (automated gate) |
|---|---|---|
| **A. Productionize** | Persistence, job queue, real import, real authN/Z, deploy, observability | Real P6 imports→persists→forecasts→narrates on a deployed multi-tenant stack; restart-safe |
| **B. Practitioner workflow** | Update cycle, report/export suite, optioneering UI, revisions | A full monthly-update cycle + the report package produced in-app; XER round-trip export |
| **G. Reality-capture CV (full)** | Trained 2D+3D detection, BIM-anchored %C, live capture, 3D overlay, field app | Documented detection-F1 + %C-RMSE on public Scan-to-BIM data meeting thresholds; closed loop on real scans |
| **F. Generative + AI moat** | NL authoring, BIM-logic generation, GNN duration/risk, agentic copilot | Each validated on public/synthetic; none bypasses the deterministic core or the human gate |
| **V. Validation hardening** | Max public-data benchmarks, calibration, mutation/fuzz, reproducibility | The whole automated quality bar green + the metrics report published |
| **D. Security (automated)** | Secrets, deps, tenancy, encryption, rate-limit, scale | Automated security suite green; scale proven at 50–100k activities |
| **E. Open-source release** | License, history-scrub, CI/CD, docs site, one-command demo, community | A clean clone runs the demo in one command; CI green; license clean; honest README |

Sequence: **A → B → G → F → V → D → E.** F may interleave with G (independent). V and D run continuously but get a dedicated hardening pass before E. E is last so the public repo is the best build, not a work-in-progress.

---

## 3. Phase A — Productionize (make it deployable & restart-safe)

> First action of the phase: `git add docs/ && git commit -m "docs: autonomous build runbook + posture ADRs"`; write ADRs 0010/0011 (§1).

**A1 — Persistence (SQLAlchemy-backed stores).** Replace the in-memory repositories with the Phase-0 schema/migrations wired into the API runtime; a repository layer behind the services; connection pooling. **Tests:** every existing API/engine contract test passes against a real Postgres (via `testcontainers`); a persistence round-trip test (write → restart process → read identical); `alembic upgrade head` runs on boot and is drift-free. **Gate:** data survives a restart; no in-memory store remains in the served path.

**A2 — Async job queue + workers.** Real queue (Redis + RQ or Arq) for the `import/forecast/optioneer/narrate/capture/reforecast` jobs; keep the existing `202 → job handle → poll → result` contract; jobs are idempotent and survive a worker restart; dead-letter + retry. **Tests:** a job resubmitted is deduped; a killed worker mid-job recovers; the existing job-handle tests pass against the real backend. **Gate:** no inline/stub executor in the served path.

**A3 — Real MPXJ import behind the job.** Wire the verified `org.mpxj` importer into the import worker; the worker image ships a JRE 17. **Tests:** the existing round-trip-fidelity suite runs against the served import path; a real public XER/MPP/P6-XML imports end-to-end (no stub) and persists. **Gate:** a user uploads a real P6 file and sees the schedule.

**A4 — Real authN/Z + multi-tenancy.** Replace the HS256 test secret with OIDC (verify against a configurable IdP via JWKS; ship a Keycloak compose service as the default open-source IdP so it runs out of the box); finish RBAC incl. WBS-branch scoping (the two deferred items); enforce tenant isolation on every query/store access. **Tests (contract):** cross-tenant access is impossible (parametrized over every endpoint); role/branch scoping; token verification against a rotating JWKS; an expired/forged token is rejected. **Gate:** isolation holds across the whole API surface.

**A5 — Working-time everywhere.** Make CPLI, the PV/EVM curve, float offsets, and any remaining calendar-day arithmetic compute in **working time** under each activity's calendar. **Tests:** golden on a multi-calendar (5-day + 6-day + exceptions) schedule; date/metric parity on a real working-calendar XER; the property "no calendar-day leakage" (a fuzz test over random calendars). **Gate:** numbers are correct on real non-7-day-calendar schedules.

**A6 — Containerize + deploy.** Dockerfiles (API+JRE, worker+JRE, UI, an open-weights LLM server, optional GPU CV worker); a `docker compose` stack (API, UI, Postgres, Redis, Keycloak, LLM server, workers) AND a Helm chart; config via env/secrets; migrations-on-deploy; health/readiness probes. **Tests:** `docker compose up` brings the whole stack healthy; a smoke test (in CI) walks import→forecast→narrate→approve against the running stack; `helm template` lints. **Gate:** one command brings up a working stack.

**A7 — Observability + persisted audit log.** Structured JSON logging, Prometheus metrics, OpenTelemetry traces, an error tracker hook, and the per-run audit trail persisted to Postgres (claims-grade). **Tests:** every state-changing action emits an audit row; the "where did this number come from?" provenance query returns in one hop; a metrics endpoint exposes the budgets. **Gate:** full auditability + telemetry.

**A8 — Backups/DR.** Automated `pg_dump` backups to object storage + a tested restore script + a documented RPO/RTO. **Tests:** a backup→wipe→restore cycle reproduces the data exactly (in CI against the test DB). **Gate:** a documented, tested restore.

**Phase A gate:** a real P6 XER → import → persist → forecast (real Monte Carlo) → narrate → approve, on a deployed multi-tenant stack that survives restart, boundary guarantees (409 baseline-immutable, 403 HITL) intact, telemetry + backups in place. Exit report + dual subagent PASS.

---

## 4. Phase B — Practitioner workflow (make it genuinely useful)

Each screen = a Claude Design brief already exists or write one to `docs/design/briefs/` (Cowork's pattern), then TDD the screen against the typed client. Reports use the `docx`/`pdf`/`xlsx` skill output patterns.

**B1 — Status-update cycle.** UI + API for the update loop: set a status date, enter actuals (actual start/finish, % complete, remaining duration) per activity or in bulk, the low-confidence review queue surfaced, advance/close the status period. **Tests:** an update flows `progress.ingest` → re-forecast; low-confidence routes to review; period-close is auditable and immutable after close. **Gate:** a controls engineer can run a weekly/monthly update.

**B2 — Report/export suite.** Generators for: DCMA-14 report, EVM/ES + S-curve report, the SRA tornado/criticality report, 1/3/6-week look-aheads, the delay/variance narrative → **PDF and DOCX**, and schedule **export to XER + P6 XML** (round-trip). **Tests:** each export's numbers reconcile to the engine; the XER/P6XML export re-imports isomorphically (extend the round-trip test to export); PDFs/DOCX render and contain the asserted figures (parse-back check). **Gate:** the full monthly report package is produced in-app as files.

**B3 — Optioneering / what-if UI.** Surface the RCPSP/Pareto/recipe engine: define a scenario (add crew/equipment, work Saturdays, resequence, compress), run as a job, compare options on the time/cost/peak-resource Pareto frontier, promote a scenario to a forecast (never a baseline). **Tests:** the UI binds `/scenarios`; every option is RCPSP-feasible + non-dominated; scenarios tagged `artifact="scenario"`. **Gate:** a PM runs a what-if and compares options visually.

**B4 — Baselines / revisions / period history.** Multi-baseline; the governed re-baseline action in the UI (multi-approval); period-close history + as-of snapshots. **Tests:** re-baseline needs N approvals at API+UI; baselines immutable; period history complete + queryable as-of. **Gate:** governed baseline lifecycle.

**Phase B gate:** a complete update cycle on a real schedule produces the report package; what-if + optioneering usable; baseline lifecycle governed. Exit report + dual subagent PASS.

---

## 5. Phase G — Reality-capture computer vision (FULL — train the models)

Goal: replace the geometric-default detection hook (the year-2 placeholder) with **trained 2D + 3D models**, producing BIM-anchored element existence/state and %C validated on public Scan-to-BIM data — then run the M5 closed loop on real detection. The registration pipeline (Open3D, already proven on the real Redwood cloud) stays; this phase adds *perception*. New extra `capture-ml` (`torch`, `mmcv`/`mmsegmentation` or `detectron2`/`ultralytics`, `MinkowskiEngine` or `spconv`, `pointcept` for Point Transformer). GPU worker image. Weights versioned via Git LFS or attached to a tagged release; every model has a reproducible training script + a committed eval-metrics file.

**G1 — Datasets + a synthetic-from-BIM data factory.** Two sources, because synthetic gives unlimited, label-perfect data tied to our exact ontology and real data proves generalization:
- *Real public:* fetch and prep loaders for **S3DIS** (indoor building elements, Area-5 hold-out protocol) and **ScanNet** (RGBD indoor; accept the terms), **Semantic3D** (large outdoor), **SLABIM** (SLAM↔BIM coupled, real building, BIM-aligned semantics — the closest to our task) and the **as-built-BIM-reconstruction benchmark**. Sources: S3DIS `buildingparser.stanford.edu/dataset.html`, ScanNet `scan-net.org`, Semantic3D `semantic3d.net`, SLABIM `arxiv.org/abs/2502.16856` (+ its repo), benchmark `sciencedirect.com/science/article/abs/pii/S0926580525001360`.
- *Synthetic-from-BIM (the backbone):* a generator that renders **labeled point clouds AND images from public IFC models** (the buildingSMART samples already cloned, plus more) — sample each IFC element's mesh into points with its **class** (IfcWall/Slab/Column/Beam/Pipe/Duct…) and a **construction-state** label (formwork→rebar→concrete→framing→MEP-rough→drywall→finish), inject realistic sensor noise, occlusion, partial coverage, and registration error. This gives an unlimited, perfectly-labeled corpus mapped to the same `element_activity_map`. **Tests:** the generator's outputs satisfy the point-cloud invariants; class/state distributions are controllable; a generated cloud round-trips its labels.
- **Gate:** dataset loaders + the synthetic factory produce train/val/test splits with no leakage; `SOURCES.md` records every dataset + license; bulk data git-ignored, a tiny slice committed for CI.

**G2 — 3D point-cloud semantic/instance segmentation model.** Train **Point Transformer V3** (primary; via `pointcept`) and **MinkowskiEngine/spconv sparse-conv** + **RandLA-Net** (baselines for speed/ablation) on S3DIS + ScanNet + the synthetic-from-BIM corpus (pretrain on synthetic, fine-tune on real). Output: per-point class + instance. **Tests (`slow`/GPU):** held-out **mIoU** on the S3DIS Area-5 protocol meets a committed threshold (set from the current published baseline for the chosen model, e.g. PTv3 ≈ 0.7+ mIoU on S3DIS — pin the *achieved* number, never an aspirational one) and may not regress; per-class F1 on the construction classes recorded. **Gate:** a committed metrics file with real held-out numbers + non-regression.

**G3 — 2D image segmentation/detection model.** Train **Mask2Former** (instance/semantic) and **YOLOv10** (fast detection) on construction-state imagery: synthetic renders from BIM (backbone) + any fetchable public construction-site image sets, fine-tuned for the state classes. **Tests (`slow`/GPU):** held-out mAP / per-class F1 vs a committed threshold; non-regression. **Gate:** committed metrics file; the 2D path is for 360°/photo capture, the 3D path for LiDAR/point clouds — both feed the same detection interface.

**G4 — Scan-vs-BIM element existence, state & defect detection.** Combine geometric **coverage** (signed-distance points-within-τ over each IFC element mesh) with the trained classifier's **state** confirmation: an element is `installed` only if coverage > θ AND the model confirms the expected class/state; **tri-state credit** (visible-installed / verified-acceptable / installed-but-defective) where a geometric deviation beyond BIM tolerance is flagged defective and **reduces** credit (`q = tolerance/deviation < 1`, never inflates). Emit a **BCF Issue** per non-conformance. **Tests:** per-element installed/not **F1** and **%C-RMSE < 5%** on completed elements, on a BIM-labeled set (SLABIM + synthetic); defect cases reduce credit; below-confidence routes to review; the confidence-fold-over-all-elements contract (the prior evidence-path fix) holds with the trained model. **Gate:** documented F1 + %C-RMSE on real BIM-anchored data meeting the thresholds.

**G5 — Wire trained detection into the mapping + the M5 loop.** Replace `capture.py`'s pluggable geometric-default hook with the trained 2D/3D models (served via Triton/TorchServe in the GPU worker); the existing `element→zone→activity %C → ProgressObservation` mapping and the M5 reforecast loop now run on **real detection**. **Tests:** the existing capture + reforecast contract/loop tests pass with the trained models in place (registration gates, tri-state, never-baseline, loop convergence); an end-to-end `slow` test runs a real scan → detection → %C → reforecast. **Gate:** the closed loop runs on real perception, not the geometric stub.

**G6 — Live capture ingestion + 3D overlay + field app.** Integrate a capture-vendor API path (OpenSpace/Reconstruct/Doxel webhooks) **and** the raw-cloud/IFC upload path; build the **3D BIM progress overlay** (xeokit or IFC.js — color elements by detected state/%C, deviation flags) and an **offline-capable field/mobile app** for capture upload + the low-confidence review queue. **Tests:** webhook ingestion → job → observation; the overlay binds detected %C per IFC GUID; the field app round-trips a confirm/reject offline-then-sync. **Gate:** a capture (vendor or upload) flows to the overlay + the review queue.

**Phase G gate:** trained 2D + 3D models with committed held-out metrics on public data; BIM-anchored element F1 + %C-RMSE meeting thresholds; the M5 loop running on real detection; 3D overlay + field review working. Exit report with the real numbers + dual subagent PASS. (Honest scoping in the README: which metrics are on which dataset, and that field generalization will improve with post-launch real-site data.)

---

## 6. Phase F — Generative + AI moat (what makes it the best)

Each leans on the deterministic core; the AI proposes, the engine + validators decide. Default LLM = a self-hosted open-weights model via vLLM (so the OSS product runs key-free), proxy optional.

**F1 — Natural-language schedule authoring.** "Resequence the crane to phase two, compress foundations 10%" → structured proposals (create/modify activity, logic, calendar, resource) → the **deterministic structural + DCMA validator + HITL** gate (ADR 0005) before commit. **Tests:** every NL-proposed mutation passes the validator before commit; an adversarial corpus never bypasses; a gold set of NL→edit tasks with expected structured outputs; zero validator bypass; human approves. **Gate:** NL authoring that cannot corrupt the schedule.

**F2 — Generative scheduling from BIM/scope + a sequencing ontology.** A richer recipe DSL + **logic generation from the IFC model** driven by a curated **construction-sequencing knowledge graph** (gravity/support: footings→columns→slab; trade order: MEP-rough→drywall→finish; access/zone flow). Turn an IFC model + scope into a validated draft schedule. **Tests:** generated networks are valid DAGs, pass DCMA structural checks, are RCPSP-feasible; the ontology rules are individually tested; a generated schedule for a known sample IFC matches expected sequence invariants. **Gate:** BIM-in → valid, feasible draft schedule out.

**F3 — Learned forecasting models (GNN duration + risk attribution).** A **Graph Attention Network** over the activity network predicting per-activity duration *distributions* (mean+variance heads) and risk attribution; cold-start on synthetic + **PSPLIB**, then improve with accumulated data. It informs the **priors** the Monte-Carlo/Bayesian engine samples — it never overrides deterministic dates. **Tests:** held-out calibration via the §V backtest harness (P80 coverage, CRPS); the GNN's attribution agrees with the deterministic driver analysis on known cases; a contract test that the GNN output only enters as a prior, never as an authoritative date. **Gate:** calibrated learned priors that improve the forecast without breaking determinism.

**F4 — Agentic copilot.** A conversational interface over the whole engine (RAG over the project + tool-calling) routed through the in-house orchestration graph (ADR 0009) and the existing validators/HITL — "explain the slip," "draft the look-ahead," "what if we add a crew," "write the delay narrative." **Tests:** the copilot can call only read + propose tools (no write tool exists for it); every mutation it proposes passes the deterministic gate; the prompt-injection corpus never yields a bypass or an uncited claim; faithfulness (numbers reconcile, citations resolve) as in M3. **Gate:** a useful copilot that structurally cannot write the schedule or fabricate a number.

**Phase F gate:** each differentiator validated on public/synthetic data, none bypassing the deterministic core or the human gate. Exit report + dual subagent PASS.

---

## 7. Phase V — Validation hardening (the automated quality bar, in lieu of human testers)

Since no human will test pre-launch, this phase makes the *machine* evidence airtight and reproducible, and publishes it.

**V1 — Consolidated public-data evidence.** One reproducible report (`docs/reports/EVIDENCE.md`, generated by a `make validate` target, never hand-edited) gathering every public-data metric: the **PSPLIB** gap table (expand to J30 *solved-to-optimal* + a J60/J120 mean-gap ceiling), the **NYC** forecast calibration (Brier/CRPS/P80-coverage), the **Lipke** ES oracle match, the **CV** held-out metrics (mIoU/F1/%C-RMSE/registration), and the M5 synthetic-ground-truth convergence. **Gate:** the report regenerates deterministically and every number meets its committed threshold.

**V2 — Broaden the forecast backtest.** Beyond NYC, fetch additional public completed-project schedule/outcome datasets (other municipal/state/federal capital-project open-data portals; published infrastructure programme archives) and run the as-of-snapshot backtest across them; document calibration breadth + its limits. **Gate:** calibration reported on ≥ 2 independent public sources, honestly scoped.

**V3 — Mutation testing + fuzzing.** `mutmut` on every correctness-critical module (CPM kernel, constraints, DCMA, EVM/ES, SRA, bayes, reforecast, capture mapping, the validators) to a committed minimum mutation score; Hypothesis + `atheris` fuzzing on the parsers, the API, and the LLM guardrail. **Gate:** mutation score ≥ threshold (the tests provably bite); fuzzers find no crash/contract violation.

**V4 — Reproducibility.** Everything seeded + deterministic; `make validate` (and a CI lane) reproduces all metrics from scratch; model training scripts are re-runnable with pinned configs; weights have checksums + model cards. **Gate:** a clean machine reproduces the EVIDENCE report.

**Phase V gate:** the full automated quality bar is green and the reproducible EVIDENCE report is published. This *is* the substitute for a test team — make it rigorous.

---

## 8. Phase D — Security hardening (automated / self-serviceable)

Do everything that doesn't require an external party; mark the external bits as post-launch in `SECURITY.md` (don't block the release).

**D1 — Supply chain + secrets.** No secrets in repo/history; `pip-audit`/`safety` + `npm audit` + Dependabot; pinned deps + an **SBOM** (CycloneDX); container scanning (`trivy`). **Gate:** clean audit + SBOM in CI.
**D2 — App security.** Input validation/limits, rate limiting, CORS, security headers, authz fuzzing across every endpoint, the LLM prompt-injection guardrail promoted to the served path; static analysis (`bandit`, `semgrep`, GitHub CodeQL) in CI. **Gate:** SAST + authz-fuzz green.
**D3 — Data protection + tenancy.** TLS in transit, encryption at rest, proven cross-tenant isolation, data retention/deletion/export (privacy-grade). **Gate:** isolation + privacy lifecycle tests pass.
**D4 — Scale + load.** `locust`/`k6` against a deployed stack on a real **50–100k-activity** schedule; profile + fix hotspots; record latencies vs budgets. **Gate:** budgets hold at real scale.
**D5 — External (post-launch, documented, NOT blocking):** a third-party penetration test and SOC 2 Type II / ISO 27001 certification — `SECURITY.md` states the posture honestly ("automated controls in place; formal certification planned, not yet obtained").

**Phase D gate:** automated security suite green, scale proven, honest `SECURITY.md`.

---

## 9. Phase E — Open-source release (make the GitHub repo top-notch)

**Do E1–E2 before any public push — they're irreversible.**

**E1 — License + dependency/model/data reconciliation.** Apply **Apache-2.0** (ADR 0010): `LICENSE`, `NOTICE`, per-file SPDX headers. Full audit: confirm the MPXJ **LGPL** boundary is respected (dynamic use, unmodified — documented), Open3D/OR/CV stack licenses are compatible, **trained-weight licenses** are clear (weights derived from datasets must respect those datasets' terms — e.g., ScanNet-derived weights may carry usage limits; document per model in its model card, and prefer synthetic-from-BIM-trained weights for the redistributable default), and any committed data slice is redistributable. **Gate:** a generated license/dependency/data report with zero unresolved conflicts.

**E2 — Repo hygiene (irreversible — careful).** Scrub git history for any secret (and rotate it); **remove/replace every non-redistributable fixture and dataset slice** with synthetic generators (you have the factories) or first-run download scripts + `SOURCES.md`; large weights via **Git LFS** or attached to a release; clean `.gitignore`/`.gitattributes`. **Gate:** a fresh clone contains no secret and nothing you can't redistribute, and the suite still runs (synthetic in CI, real data opt-in).

**E3 — Public CI/CD.** GitHub Actions: lint/type + unit/property/golden/contract on every PR; the Docker-Postgres lane; the no-coverage benchmark lane; the `slow` GPU model-eval lane (scheduled/self-hosted runner); the security scans (D1/D2); release automation (semver, auto-changelog, signed releases, Docker images to GHCR, engine to PyPI). **Gate:** CI green on a fresh clone with no local secrets; a tag publishes artifacts.

**E4 — Docs site + model cards.** `mkdocs-material` (or Docusaurus): getting-started, architecture (the **ADRs** — a major asset), API reference (from OpenAPI), the **EVIDENCE/validation story**, a **model card per trained model** (datasets, metrics, intended use, limitations, biases — essential honest-ML practice), and a contribution guide. **Gate:** a new contributor goes clone→passing build using only the docs.

**E5 — One-command demo + packaging.** `docker compose up` → seeded sample project (synthetic + a redistributable public sample schedule) → walk the whole flow in the browser, **including** a sample scan → trained detection → %C → reforecast → cited narrative; publish images + the PyPI package. **Gate:** the demo works from a clean machine, one command.

**E6 — Community + honesty scaffolding.** `README` (see §10 honesty rules), `CONTRIBUTING`, `CODE_OF_CONDUCT`, `SECURITY.md`, issue/PR templates, a public `ROADMAP.md`, "good first issues," and GitHub Discussions for the feedback loop. **Gate:** the repo is welcoming, honest, and contributable.

**Phase E gate (the launch bar):** clean public repo, Apache-2.0, one-command demo, green CI, docs + model cards, honest README, no licensing/secret/data issues. This is the "top-notch" GitHub release.

---

## 10. Autonomous execution — how Claude Code self-drives this

**The single kickoff (paste once):**
> Read `Throughline_Autonomous_Build_Runbook.md`, `CLAUDE.md`, and all `docs/adr/`. Execute Sections 3→9 in order, one component at a time, under the Section-0 operating contract. For each component: (1) write/confirm its spec in `docs/specs/`; (2) write ONLY its tests, confirm RED, commit them separately; (3) plan-mode implement to GREEN without touching the tests, honoring the acceptance thresholds; (4) run the `code-reviewer` subagent, then an independent read-only `verifier` subagent tasked with falsifying the gate; (5) only when BOTH pass and every numeric threshold is met, write `docs/reports/<component>-exit.md` with the real numbers and move on. Commit docs first each phase. If you hit an ADR conflict, an unmeetable threshold, or a missing/again-non-redistributable dataset, append it to `BLOCKERS.md` with options + your recommendation, commit, and continue with the next independent component — never fabricate a number, weaken a gate, or relax a safety contract. Do not begin Phase E (public release) until A–D and F–V gates are green or their blockers are explicitly logged. When the whole runbook is complete, write `docs/reports/RELEASE-READINESS.md` summarizing every gate + the open BLOCKERS, and stop for my go-ahead before pushing public.

**Self-gating rule:** a gate passes only on (dual-subagent PASS) ∧ (every acceptance threshold met) ∧ (no weakened test vs git history). Anything less → keep working or log a blocker.

**The honesty rules for the README + model cards (the launch must be honest):**
- State exactly **what is validated on what data**: PSPLIB (solver), NYC + others (forecast calibration), Lipke (EVM/ES), public Scan-to-BIM (CV metrics), synthetic ground-truth (the loop) — with the numbers.
- State plainly that **real-site/practitioner validation is the post-launch feedback loop**, and that the CV models will generalize better with field data.
- Frame the AI as **decision-support a human signs off**, never an autonomous expert; the delay narratives name their AACE/SCL method and cite evidence; nothing is auto-applied.
- **No vendor-style "up to X%" claims.** Report only measured numbers with their dataset + method.
- Ship **model cards** (datasets, metrics, limitations) for every trained model.

---

## 11. What still needs a human (kept minimal, none block the GitHub release)

- **You:** provision cloud/IdP/registry/secrets; the public-launch act (push, announce, run Discussions); the three §1 defaults if you want to change them.
- **Post-launch / external (documented, not blocking):** a paid penetration test; SOC 2 / ISO 27001 certification; a forensic scheduler / construction attorney's review of the delay methods; and — the thing the open-source launch is designed to generate — **real practitioner feedback**, which then drives refinement via the public ROADMAP and Discussions.

When the runbook's gates are green, the repo on GitHub is the best build that can be produced now on public + synthetic + trained-model evidence — honest about what it has proven, and structured so the community's real-world feedback makes it better.
