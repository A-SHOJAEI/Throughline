# ADR 0012: Async job queue on Redis Streams (consumer groups), not RQ/Arq

Status: Accepted (autonomous build, Phase A2)

## Context
Heavy work (import / forecast / optioneer / narrate / capture / reforecast) must run off the request
thread behind the existing `202 → job handle → poll → result` contract, durably: jobs survive a worker
restart, are idempotent, retry, and dead-letter. The runbook suggested "Redis + RQ or Arq."

## Decision
Use **Redis Streams with consumer groups** as the broker, driven by the **synchronous** `redis-py`
client, behind a small in-house `JobQueue` interface (`submit / status / result` + a `run_worker` loop).
Two implementations: `InlineJobQueue` (synchronous, in-memory — the offline/CI default, deterministic)
and `RedisJobQueue` (the durable production path). At-least-once delivery via `XREADGROUP` + `XACK`;
killed-worker recovery via `XAUTOCLAIM` of un-acked messages past a min-idle; a max-delivery threshold
routes a poison job to a **dead-letter stream**; idempotency via a `SET key job_id NX` reservation so a
resubmit returns the same job and enqueues no duplicate.

## Rationale
- **RQ uses `os.fork`** for its worker model, which is **unavailable on Windows** (a target dev/runtime
  here); **Arq is asyncio-only**, but the codebase and engine are deliberately synchronous/NumPy.
- Redis Streams + consumer groups provide exactly the required primitives natively — durable append,
  per-consumer pending-entries list (PEL), ack, reclaim, and dead-letter — with no fork and no async
  rewrite, and they are trivially testable against a real Redis container.
- A thin in-house interface keeps the queue swappable and the safety-relevant idempotency/retry logic
  owned and tested (consistent with ADR 0009's "own the trust path").

## Consequences
- New optional dependency `redis` (in the `api` + `dev` extras); a Redis service in the compose/Helm stack.
- The served path uses `RedisJobQueue`; offline CI uses `InlineJobQueue` (the same swap pattern as
  `SqlAlchemyStore` vs `InMemoryStore`). The `202 → handle → poll → result` contract is unchanged.
- Gate tests run against a real Redis (testcontainers): idempotent dedup, worker-restart recovery,
  dead-letter, and the end-to-end handle contract.

## Revisit trigger
If a managed queue (SQS/Cloud Tasks) or RQ/Arq is later preferred for ops reasons, the `JobQueue`
interface stays; only the implementation changes. Reconsider if Streams' at-least-once + manual reclaim
proves operationally heavier than a managed broker at scale.
