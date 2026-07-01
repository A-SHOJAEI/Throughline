# Component: D4 — Scale & load

## Purpose
Prove the system holds at the top end of real construction schedules — **50k–100k activities** (runbook §8
D4). Two layers: (1) the **engine** hot paths (CPM recompute, near-critical scan, DCMA) scale to 100k within
a wall-clock + memory budget — measurable **here**; (2) the **HTTP stack** under concurrent load — a
locust/k6 harness authored to run against the **deployed stack** with a seeded large project (the deploy
lane, like trivy/GPU; a real 50–100k concurrent-HTTP run needs the deployed Postgres + a load generator, not
the in-process test app). External pen-test / SOC2 are D5 (post-launch).

## Measured engine baseline (real, this host; pure chain = worst-case path depth)
- 50k: `cpm.compute` **2.16 s**, `near_critical` ~1.4 s, peak **52 MB**.
- 100k: `cpm.compute` **4.77 s**, `near_critical` **2.83 s**, peak **104 MB**. Linear in N (no superlinear
  blow-up); real mixed-topology schedules are faster than the all-serial chain.

## Behavior / deliverables
- **`tests/scale/test_scale_engine.py`** (marker `benchmark`; skipped under the coverage tracer like the
  other budget tests) — builds 50k and 100k networks and asserts: `cpm.compute` < budget, `near_critical` <
  budget, peak memory < budget, and **near-linear scaling** (the 100k/50k time ratio is ≤ ~3, catching a
  superlinear regression). Budgets carry headroom over the measured baseline (compute: 50k < 5 s, 100k <
  10 s; near_critical 100k < 7 s; peak < 400 MB @ 100k).
- **`loadtest/locustfile.py`** — a `locust` `HttpUser` exercising the read-heavy mix (list/cpm/metrics/
  export) + an occasional forecast submit, bearer-token auth, against a seeded large project; run headless on
  the deploy lane (`locust -f loadtest/locustfile.py --headless -u <users> -r <ramp> --host <url>`).
- **`loadtest/k6-smoke.js`** — a k6 script for the same endpoints (k6 is a Go binary → deploy/CI lane).
- **`docs/reports/scale-load.md`** — the measured engine numbers, the budgets, the deploy-lane HTTP load
  plan + how to seed a 50–100k project, latency targets (p50/p95), and the D5 external-test deferral.
- If a 50–100k hot path exceeds budget, profile + fix (the network is materialized into int-indexed arrays
  before the hot loops — see the engine-perf note); record the before/after.

## Tests to write FIRST (`tests/scale/`)
- The engine scale budgets above (real, on this host; skipped under coverage).
- A meta-test that `loadtest/locustfile.py` exists and defines a `locust` HttpUser with ≥1 `@task`
  (importable when `locust` is installed; skipped otherwise), and that `loadtest/k6-smoke.js` exists and
  hits the API.
- A meta-test that `docs/reports/scale-load.md` records the engine numbers + the deploy-lane plan.

## Definition of done
The engine scale benchmark passes at 50k and 100k within budget with near-linear scaling (real numbers, not
fabricated); the locust + k6 harnesses are authored and the locustfile is valid (smoke-imports when locust is
present); the scale-load report records the measured numbers + the deploy-lane HTTP plan + latency targets;
any hot-path regression found is profiled + fixed. The full HTTP 50–100k concurrent run executes on the
deploy lane (blocker-logged, like trivy/GPU). No fabricated number. Dual-gate + exit report. D5 (external
pen-test / SECURITY.md) is post-launch, non-blocking.
