# Local load test (D4) — result + a real bottleneck fix

A local concurrency load test over the **real ASGI app** (`scripts/loadtest_local.py` — httpx `ASGITransport`
+ asyncio; sync endpoints run in Starlette's threadpool). Honest scope: this measures the **request-path cost
under concurrency on local hardware**, not production capacity (the committed `loadtest/locustfile.py` +
`k6-smoke.js` run against the deployed stack for that). Its job here: validate the harness and surface
app-path bottlenecks — and it did.

## The finding: `/metrics` was pathological (now fixed)
At **1,000 activities / concurrency 10**, the first run showed:

| endpoint | p50 | p95 | p99 | req/s |
|---|---|---|---|---|
| `/healthz` | 7 ms | 12 ms | 21 ms | 870 |
| `/projects` | 8 ms | 13 ms | 14 ms | 944 |
| **`/projects/[id]/metrics`** | **23,444 ms** | **32,900 ms** | **32,902 ms** | **0** |
| `/projects/[id]/activities` | 66 ms | 75 ms | 75 ms | 201 |
| `/projects/[id]/cpm` | 281 ms | 295 ms | 296 ms | 35 |

`/metrics` at **23 s** (≈80× slower than `/cpm`) — root cause in `api._planned_value_curve`: an **O(T×N)
double loop** (period × activity) with a **per-cell working-day calendar walk**; for a chain T scales with N,
so ~1M+ calendar computations per request. (Exactly the kind of thing the pure-engine benchmark misses and a
load test catches.)

## The fix
Rewrote the PV-curve as **O(N + T)**: each activity earns linearly between its working-day ES/EF offsets — a
slope "ramp" — so we accumulate per-period slope deltas (one calendar walk per *activity*, not per cell) and
prefix-sum. **Numerically identical** integer-period values (the EVM/Earned-Schedule golden + API tests pass
unchanged — same `ES = 4.5`, same EVM outputs). Guarded by `tests/scale/test_scale_engine.py::
test_planned_value_curve_is_not_quadratic` (10k chain < 2 s).

After the fix, at **5,000 activities / concurrency 20**:

| endpoint | p50 | p95 | p99 | req/s |
|---|---|---|---|---|
| `/healthz` | 12 ms | 20 ms | 27 ms | 1009 |
| `/projects` | 16 ms | 23 ms | 29 ms | 962 |
| `/projects/[id]/metrics` | **1,424 ms** | 1,544 ms | 1,941 ms | 14 |
| `/projects/[id]/activities` | 382 ms | 501 ms | 573 ms | 48 |
| `/projects/[id]/cpm` | 3,262 ms | 3,372 ms | 3,375 ms | 6 |

`/metrics` is now flat (~1.4 s @ 5k) and no longer the PV-curve — its cost is now just the shared
`cpm.compute`. **Measured before/after at 5k:** a pre-fix run (5k activities / 200 reqs) clocked `/metrics`
at **p50 ~1,530,000 ms (~25.5 minutes)**, p99 ~35 min, 0 req/s — the O(T×N) pathology in full; after the fix
the same endpoint is **~1.4 s** (a ~1000× reduction). The pure-engine benchmark never sees this (it doesn't
build the PV curve) — only a load test against the real endpoint surfaced it.

## Remaining (inherent) cost + recommendation
`/cpm` and `/metrics` **recompute CPM on every GET** (3.3 s @ 5k; scales per the engine numbers — 4.77 s @
100k). That's correct but expensive under read concurrency. **Recommendation for the deploy lane: cache the
computed CPM result per (project, version), invalidated on a schedule mutation**, so repeated reads serve the
materialized result instead of recomputing — the async-202 write path already keeps heavy compute off the
request thread; this does the same for heavy reads. `/activities` (382 ms @ 5k) would also benefit from
pagination. The light endpoints (`/healthz`, `/projects`) are ~1k req/s and fine.

## Deferred
The production-capacity 50–100k **concurrent-HTTP** run (real users, deployed Postgres) uses
`loadtest/locustfile.py` + `loadtest/k6-smoke.js` on the deploy lane (p95 < 1.5 s / errors < 1% thresholds);
`trivy` image scan on the Linux/CI lane. This local run validated the harness + the app path and fixed the
one real bottleneck it found.
