# Scale & load (D4)

Two layers: the **engine** (measured here, real numbers) and the **HTTP stack** (load-tested on the deploy
lane). Construction schedules top out around 50k–100k activities; this is that envelope.

## Engine — measured (this host; pure FS chain = worst-case path depth, all-serial)

| N (activities) | `cpm.compute` | `near_critical(5)` | peak memory |
|---|---|---|---|
| 50,000 | **2.16 s** | ~1.4 s | 52 MB |
| 100,000 | **4.77 s** | **2.83 s** | 104 MB |

- **Linear in N** (100k ≈ 2× 50k) — no superlinear blow-up; the network is materialized into int-indexed
  arrays before the hot loops, so per-element ORM/UUID overhead doesn't dominate at scale.
- A pure chain is the **worst case** for critical-path depth; real mixed-topology schedules (parallel trades,
  shorter longest-paths) compute faster than these numbers.
- **Budgets** (enforced in `tests/scale/test_scale_engine.py`, `benchmark` marker, with headroom): compute
  50k < 5 s / 100k < 10 s; near-critical 100k < 7 s; peak < 400 MB @ 100k; 100k/50k time ratio < 3 (catches a
  superlinear regression). These run on the perf CI lane (no coverage tracer).

## HTTP stack — deploy-lane load plan

A real 50–100k **concurrent-HTTP** run needs the deployed Postgres + a load generator, so it runs on the
deploy lane (like trivy/GPU) — not the in-process test app. The harnesses are committed:
- **`loadtest/locustfile.py`** — `ControlsUser` (read-heavy mix: list / cpm / activities / metrics / export,
  + occasional forecast submit), bearer auth via `TL_LOAD_TOKEN`, against a seeded project `TL_LOAD_PROJECT`.
  `locust -f loadtest/locustfile.py --headless -u 200 -r 20 -t 5m --host https://<host>`.
- **`loadtest/k6-smoke.js`** — k6 equivalent (Go binary) with failing thresholds (`http_req_failed < 1%`,
  `p95 < 1.5 s`) for the deploy pipeline.

**Seeding a large project:** import a 50–100k-activity XER/P6-XML via `POST /imports`, or load a generated
network directly into the deployed store (a `recipes`/`_cpm`-style chain). Document the seeded project id +
token in the deploy job.

**Latency targets (read mix, against the deployed stack):** p50 < 300 ms, **p95 < 1.5 s**, error rate < 1%.
The heavy compute (forecast/scenario/full recompute) is async (202 + job handle, ADR 0012), so it never
blocks the request thread — the read endpoints serve the materialized/cached schedule. Record the achieved
p50/p95/throughput + any hotspot fix in the deploy-lane run output.

## Open / deferred
- **Deploy-lane HTTP load run** (50–100k concurrent) — blocker-logged; executes on the deployed stack.
- **D5 (post-launch, non-blocking):** third-party penetration test + SOC 2 / ISO 27001 → `SECURITY.md`. The
  automated D1 (supply-chain) + D2 (app-sec) + D3 (data-protection) + this scale baseline are the pre-launch
  security/perf floor.
