# A2 Exit Report — Async Job Queue + Workers

Phase A, component A2 (runbook §3; ADR 0012). Heavy jobs now run off the request thread on a **durable
Redis-Streams queue** behind the unchanged `202 → job handle → poll → result` contract: idempotent,
restart-recoverable, dead-lettering, with **no inline/stub executor in the served (production) path**.
Strict TDD; dual self-review gate. Verified on **real Redis** (testcontainers; Docker up).

## What changed
- `jobqueue.py`: `InlineJobQueue` (offline/CI, runs at submit, deterministic) + `RedisJobQueue` (Redis
  Streams + consumer group). **Atomic submit** via one Lua script — `SET NX EX` reservation + job-hash
  `HSET` + `XADD` (`MAXLEN ~`) in a single op (no orphan-key / stuck-queued crash window); at-least-once
  delivery (`XREADGROUP`/`XACK`); **killed-worker recovery** via `XAUTOCLAIM`; **dead-letter** after
  `max_deliveries`; terminal short-circuit in `_run` (a reclaim of a finished-but-unacked job never
  re-runs/overwrites); corrupt/missing-hash → dead-letter (never run the executor with `kind=None`).
- `api.py`: `_submit_job` → `queue.submit(...)`; `/jobs/{id}` + `/jobs/{id}/result` read
  `queue.status`/`queue.result`; `create_app(..., queue=None)` injects the queue (inline default offline;
  `RedisJobQueue` in production). `_default_executor` raises, so a misconfigured prod fails loudly.
- ADR 0012 (Redis Streams over RQ/Arq — Windows `os.fork` + sync stack); `redis>=5` in the `api`+`dev` extras.

## Acceptance numbers (real, measured on Redis)
| Gate | Result |
|---|---|
| **Idempotent dedup** | same key → same `job_id`, `XLEN == 1` (no duplicate enqueue); 20 concurrent submits → 1 job (verifier). |
| **Handle contract** | `submit` → `queued` → worker `process_one` → `succeeded` → result = executor output, end-to-end through the API. |
| **Killed-worker recovery** | worker A claims (PEL, `times_delivered=1`) then crashes unacked; worker B `XAUTOCLAIM`s and completes → `succeeded`, PEL→0, no phantom re-enqueue (verifier reproduced independently). |
| **Dead-letter** | poison job stops after exactly `max_deliveries` (3): dead stream `XLEN==1`, status `failed`, pending 0 — no infinite loop. |
| **No re-run after success (B1)** | a finished-but-unacked job, when reclaimed, is **not** re-executed and its result is preserved (terminal short-circuit). |
| **No inline executor in served path** | production injects `RedisJobQueue`; inline is the offline default only; missing queue → loud failure. |
| **Coverage** | `jobqueue.py` **95%** (≥90%). |
| **Full functional suite** | **343 passed, 1 skipped** (`-m "not benchmark"`); the API rewire broke nothing. |

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** — BLOCKER 1 (premature `SUCCEEDED` + non-idempotent re-run on
  reclaim after crash-before-`XACK`) + durability SHOULD-FIXes (idempotency-key TTL, orphan/stuck-queued
  crash windows, unbounded growth). Fixed (terminal short-circuit + atomic Lua submit + TTL + `MAXLEN` +
  corrupt-hash dead-letter); re-review **PASS** ("BLOCKER 1 CLEARED … non-tautological proving test").
- **verifier (falsification):** **GATE HOLDS** — independently reproduced real recovery (PEL hand-off +
  `XAUTOCLAIM`), bounded dead-letter (exactly `max_deliveries`, once), idempotency under 20-thread race,
  confirmed no acked-but-no-result window; 95% coverage; no weakened test (the 4 gate tests byte-identical
  RED→GREEN). The two single-op-crash windows it flagged were then closed by the atomic-submit fix.
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced (honest)
- A **worker container** + the **Redis service** land in **A6** (compose/Helm); this component delivers the
  queue + the in-process worker loop (`run_worker`) those will run.
- The Redis suite runs only in a Docker-enabled lane (it `importorskip`s without Docker); the ≥90% queue
  coverage is met there. Offline CI exercises `InlineJobQueue`.
- `at`-style result error detail for `failed` jobs is minimal (poller sees `failed` via `/jobs/{id}`); a
  richer error surface is a later polish.

**Gate: A2 — PASS.**
