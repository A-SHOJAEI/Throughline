# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Async job queue (Phase A2, ADR 0012).

`InlineJobQueue` runs the executor synchronously in-process (offline/CI default, deterministic).
`RedisJobQueue` is the durable production path on Redis Streams + a consumer group: at-least-once
delivery (XREADGROUP/XACK), killed-worker recovery (XAUTOCLAIM of un-acked messages), idempotent submit
(SET NX reservation), and dead-lettering of a poison job after `max_deliveries`. Both keep the
`202 → job handle → poll → result` contract; the served app injects `RedisJobQueue`, CI uses the inline one.
"""
from __future__ import annotations

import json
import uuid

QUEUED = "queued"
RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"


class InlineJobQueue:
    """Synchronous queue: the executor runs at submit time. The offline/CI default (deterministic)."""

    def __init__(self, executor):
        self._executor = executor
        self._jobs: dict = {}
        self._idem: dict = {}

    def submit(self, kind, payload, idempotency_key=None):
        if idempotency_key and idempotency_key in self._idem:
            return self._idem[idempotency_key]
        jid = str(uuid.uuid4())
        p = payload if isinstance(payload, dict) else {}
        # carry the owning project + submitter so a job result is readable only within its project scope
        # (D2 authz: tenant alone is not enough — see api._job_access_ok / the IDOR regression test).
        meta = {"tenant": p.get("tenant"), "project": p.get("project_id"), "actor": p.get("actor")}
        try:
            self._jobs[jid] = {"status": SUCCEEDED, "kind": kind,
                               "result": self._executor(kind, payload), **meta}
        except Exception as exc:  # surfaced at poll, mirroring the async contract
            self._jobs[jid] = {"status": FAILED, "kind": kind, "result": None, "error": str(exc), **meta}
        if idempotency_key:
            self._idem[idempotency_key] = jid
        return jid

    def status(self, job_id):
        job = self._jobs.get(job_id)
        return job["status"] if job else None

    def result(self, job_id):
        job = self._jobs.get(job_id)
        return job.get("result") if job else None

    def job_tenant(self, job_id):
        job = self._jobs.get(job_id)
        return job.get("tenant") if job else None

    def job_project(self, job_id):
        job = self._jobs.get(job_id)
        return job.get("project") if job else None

    def job_actor(self, job_id):
        job = self._jobs.get(job_id)
        return job.get("actor") if job else None

    def process_one(self, *_a, **_k):
        return False                      # nothing to drain — inline runs at submit

    def run_worker(self, *_a, **_k):
        return 0


# Atomic submit: reserve the idempotency key, write the job hash, and enqueue in ONE round-trip, so a
# crash can never leave an orphaned idempotency key (key set but job never enqueued) or a job hash that
# was never enqueued. A losing racer returns the winner's job id; its (unwritten) job key is never created.
_SUBMIT_LUA = """
local idemkey, jobkey, stream = KEYS[1], KEYS[2], KEYS[3]
local jobid, kind, payload, idemttl, maxlen, tenant = ARGV[1], ARGV[2], ARGV[3], tonumber(ARGV[4]), tonumber(ARGV[5]), ARGV[6]
local project, actor = ARGV[7], ARGV[8]
if idemkey ~= '' then
  if not redis.call('SET', idemkey, jobid, 'NX', 'EX', idemttl) then
    return redis.call('GET', idemkey)
  end
end
redis.call('HSET', jobkey, 'status', 'queued', 'kind', kind, 'payload', payload, 'result', '', 'tenant', tenant, 'project', project, 'actor', actor)
redis.call('XADD', stream, 'MAXLEN', '~', maxlen, '*', 'job_id', jobid)
return jobid
"""


class RedisJobQueue:
    """Durable queue on Redis Streams + a consumer group (ADR 0012)."""

    def __init__(self, url, executor=None, *, namespace="tl", group="workers", max_deliveries=3,
                 idem_ttl_s=86400, stream_maxlen=100000):
        import redis

        self._redis = redis
        self._r = redis.Redis.from_url(str(url), decode_responses=True)
        self._executor = executor
        self._group = group
        self._max = max_deliveries
        self._idem_ttl = idem_ttl_s
        self._maxlen = stream_maxlen
        self._stream = f"{namespace}:jobs"
        self._dead = f"{namespace}:jobs:dead"
        self._ns = namespace
        self._submit_script = self._r.register_script(_SUBMIT_LUA)
        self._ensure_group()

    def _ensure_group(self):
        try:
            self._r.xgroup_create(self._stream, self._group, id="0", mkstream=True)
        except self._redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def _job_key(self, job_id):
        return f"{self._ns}:job:{job_id}"

    def _idem_key(self, key):
        return f"{self._ns}:idem:{key}"

    # ---- producer ----------------------------------------------------------------
    def submit(self, kind, payload, idempotency_key=None):
        job_id = str(uuid.uuid4())
        idem_key = self._idem_key(idempotency_key) if idempotency_key else ""
        # Reservation + job-hash write + enqueue happen atomically in one Lua call (no orphan/stuck window).
        p = payload if isinstance(payload, dict) else {}
        return self._submit_script(
            keys=[idem_key, self._job_key(job_id), self._stream],
            args=[job_id, kind, json.dumps(payload), self._idem_ttl, self._maxlen,
                  p.get("tenant") or "", str(p.get("project_id") or ""), str(p.get("actor") or "")])

    # ---- reads -------------------------------------------------------------------
    def status(self, job_id):
        return self._r.hget(self._job_key(job_id), "status")

    def result(self, job_id):
        raw = self._r.hget(self._job_key(job_id), "result")
        return json.loads(raw) if raw else None

    def job_tenant(self, job_id):
        return self._r.hget(self._job_key(job_id), "tenant") or None

    def job_project(self, job_id):
        return self._r.hget(self._job_key(job_id), "project") or None

    def job_actor(self, job_id):
        return self._r.hget(self._job_key(job_id), "actor") or None

    def stream_len(self):
        return self._r.xlen(self._stream)

    def dead_letter_len(self):
        return self._r.xlen(self._dead)

    def stream_len_pending(self):
        return self._r.xpending(self._stream, self._group)["pending"]

    # ---- worker ------------------------------------------------------------------
    def claim_without_processing(self, consumer):
        """Deliver one new message to `consumer`'s pending list WITHOUT acking — simulates a worker
        that claimed a job then crashed mid-process (for the recovery test)."""
        resp = self._r.xreadgroup(self._group, consumer, {self._stream: ">"}, count=1)
        return bool(resp and resp[0][1])

    def _run(self, msg_id, fields, _consumer):
        job_id = fields["job_id"]
        jk = self._job_key(job_id)
        # Already terminal (e.g. a worker finished but crashed before XACK): clear the PEL, never re-run —
        # so a reclaim cannot re-execute the job or overwrite an already-reported result (review B1).
        if self._r.hget(jk, "status") in (SUCCEEDED, FAILED):
            self._r.xack(self._stream, self._group, msg_id)
            return True
        kind = self._r.hget(jk, "kind")
        if kind is None:                      # corrupt/missing job hash — dead-letter, do not run with None
            self._r.xadd(self._dead, {"job_id": job_id, "error": "missing job hash"}, maxlen=self._maxlen, approximate=True)
            self._r.hset(jk, "status", FAILED)
            self._r.xack(self._stream, self._group, msg_id)
            return False
        payload = json.loads(self._r.hget(jk, "payload") or "{}")
        self._r.hset(jk, "status", RUNNING)
        try:
            res = self._executor(kind, payload)
            self._r.hset(jk, mapping={"status": SUCCEEDED, "result": json.dumps(res)})
            self._r.xack(self._stream, self._group, msg_id)
            return True
        except Exception as exc:
            pending = self._r.xpending_range(self._stream, self._group, min=msg_id, max=msg_id, count=1)
            delivered = pending[0]["times_delivered"] if pending else 1
            if delivered >= self._max:
                self._r.xadd(self._dead, {"job_id": job_id, "error": str(exc)})
                self._r.hset(jk, mapping={"status": FAILED, "error": str(exc)})
                self._r.xack(self._stream, self._group, msg_id)   # dead-lettered → stop redelivering
            # otherwise leave un-acked so it is reclaimed/retried
            return False

    def process_one(self, consumer="w1", *, reclaim_min_idle_ms=0, block_ms=0):
        # Recover an abandoned (un-acked) message first, then take a new one.
        claimed = self._r.xautoclaim(self._stream, self._group, consumer,
                                     min_idle_time=reclaim_min_idle_ms, start_id="0-0", count=1)
        msgs = claimed[1] if claimed and len(claimed) >= 2 else []
        if msgs and msgs[0][1]:
            return self._run(msgs[0][0], msgs[0][1], consumer)
        resp = self._r.xreadgroup(self._group, consumer, {self._stream: ">"},
                                  count=1, block=(block_ms or None))
        if not resp or not resp[0][1]:
            return False
        msg_id, fields = resp[0][1][0]
        return self._run(msg_id, fields, consumer)

    def run_worker(self, consumer="w1", *, max_jobs=None, reclaim_min_idle_ms=30000, block_ms=1000):
        n = 0
        while max_jobs is None or n < max_jobs:
            if not self.process_one(consumer, reclaim_min_idle_ms=reclaim_min_idle_ms, block_ms=block_ms):
                break
            n += 1
        return n
