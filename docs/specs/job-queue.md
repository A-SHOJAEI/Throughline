# Component: Async Job Queue + Workers (Phase A2)

## Purpose
Run heavy jobs off the request thread, durably, behind the existing `202 → job handle → poll → result`
contract. No inline/stub executor remains in the served path (ADR 0012).

## Locked decisions that apply
ADR 0012 (Redis Streams + consumer groups; `InlineJobQueue` offline / `RedisJobQueue` production),
ADR 0002 (Postgres remains the system of record; the queue is broker state, not domain truth). No conflict.

## Behavior / interface
A `JobQueue` with:
- `submit(kind, payload, idempotency_key=None) -> job_id` — enqueue; an idempotency key dedupes (same key
  ⇒ same job_id, **no** duplicate enqueue), reserved atomically (`SET … NX`).
- `status(job_id) -> "queued"|"running"|"succeeded"|"failed"|None` and `result(job_id) -> obj|None`.
- `process_one(consumer) -> bool` and `run_worker(consumer, …)` — a worker step/loop that **reclaims**
  abandoned (un-acked) messages first (killed-worker recovery), else reads new ones, runs the executor,
  records the result, and `XACK`s. A job that fails `max_deliveries` times is moved to a **dead-letter**
  stream and marked `failed` (poison-message isolation).
- `InlineJobQueue(executor)` runs synchronously in-process (offline/CI default, deterministic).
- `RedisJobQueue(url, executor, …)` is the durable production path; `create_app(queue=…)` injects it.

## Tests to write FIRST (real Redis via testcontainers — Docker required)
- **idempotent dedup:** two `submit`s with the same key ⇒ identical `job_id` and `XLEN == 1`.
- **handle contract end-to-end:** `submit` → status `queued` → a worker `process_one` → status
  `succeeded` → `result` is the executor output (through the API: `POST` → poll → `GET …/result`).
- **killed-worker recovery:** worker A claims a job (`XREADGROUP`) but never acks (simulated crash); worker
  B's `process_one` reclaims it (`XAUTOCLAIM`, min-idle 0) and completes it → `succeeded`. The job is never
  lost.
- **dead-letter after max retries:** an executor that always raises ⇒ after `max_deliveries` the message
  is on the dead-letter stream (`XLEN == 1`) and `status == "failed"`; it is not redelivered forever.
- **offline default unchanged:** the existing job-handle/API tests pass with the default `InlineJobQueue`.

## Definition of done
Durable, idempotent, restart-recoverable jobs with dead-lettering on a real Redis; the served path enqueues
(no inline executor in production); the `202 → handle → poll → result` contract holds; the existing API
suite stays green on the inline default. Coverage ≥90% on the queue module. (A worker container + the
Redis service land in A6's compose/Helm.)
