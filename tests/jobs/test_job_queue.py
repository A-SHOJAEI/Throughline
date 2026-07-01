"""A2 — durable async job queue (ADR 0012). Verified on a real Redis: idempotent dedup, the
202→handle→poll→result contract through the API, killed-worker recovery, and dead-lettering. RED until
scheduling_platform.jobqueue exists.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, jobqueue
from scheduling_platform import models as M


def _project():
    p = M.Project(id=uuid.uuid4(), name="Q", data_date=dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="A", duration_days=5, calendar=cal)
    return p

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def _ns():
    return f"t{uuid.uuid4().hex[:8]}"


def _ok_executor(kind, payload):
    return {"kind": kind, "echo": payload, "provenance": {"engine": "stub"}}


def test_idempotent_submit_dedupes(redis_url):
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=_ns())
    j1 = q.submit("forecast", {"p": 1}, idempotency_key="K")
    j2 = q.submit("forecast", {"p": 1}, idempotency_key="K")
    assert j1 == j2                          # same key → same job
    assert q.stream_len() == 1               # no duplicate enqueue


def test_handle_contract_through_a_worker(redis_url):
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=_ns())
    jid = q.submit("forecast", {"p": 7})
    assert q.status(jid) == jobqueue.QUEUED   # nothing run yet (no inline executor)
    assert q.process_one("w1") is True        # a worker drains one job
    assert q.status(jid) == jobqueue.SUCCEEDED
    assert q.result(jid)["echo"] == {"p": 7}


def test_killed_worker_mid_job_is_recovered(redis_url):
    ns = _ns()
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=ns)
    jid = q.submit("forecast", {"p": 9})
    # worker A claims the job (moves it to A's pending list) then "crashes" — never acks.
    q.claim_without_processing("A")
    assert q.status(jid) != jobqueue.SUCCEEDED
    # worker B reclaims the abandoned message and finishes it — the job is not lost.
    assert q.process_one("B", reclaim_min_idle_ms=0) is True
    assert q.status(jid) == jobqueue.SUCCEEDED
    assert q.result(jid)["echo"] == {"p": 9}


def test_poison_job_is_dead_lettered_after_max_deliveries(redis_url):
    def boom(kind, payload):
        raise RuntimeError("always fails")

    q = jobqueue.RedisJobQueue(redis_url, executor=boom, namespace=_ns(), max_deliveries=3)
    jid = q.submit("forecast", {"p": 0})
    for _ in range(6):                        # keep delivering/reclaiming; it must stop, not loop forever
        q.process_one("w1", reclaim_min_idle_ms=0)
    assert q.dead_letter_len() == 1           # isolated to the dead-letter stream
    assert q.status(jid) == jobqueue.FAILED
    assert q.stream_len_pending() == 0        # no longer redelivered


def test_inline_queue_runs_at_submit_and_reports_failure():
    # Offline default (no Redis): the executor runs at submit; a raising executor surfaces as failed.
    ok = jobqueue.InlineJobQueue(_ok_executor)
    jid = ok.submit("forecast", {"p": 1})
    assert ok.status(jid) == jobqueue.SUCCEEDED and ok.result(jid)["echo"] == {"p": 1}
    assert ok.status("nope") is None and ok.result("nope") is None
    assert ok.process_one() is False and ok.run_worker() == 0

    def boom(kind, payload):
        raise RuntimeError("nope")

    failed = jobqueue.InlineJobQueue(boom)
    fid = failed.submit("forecast", {})
    assert failed.status(fid) == jobqueue.FAILED and failed.result(fid) is None


def test_run_worker_drains_all_and_reinit_is_idempotent(redis_url):
    ns = _ns()
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=ns)
    ids = [q.submit("forecast", {"i": i}) for i in range(3)]
    # re-creating the queue on the SAME namespace must not fail (consumer group already exists).
    q2 = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=ns)
    assert q2.run_worker("w1", max_jobs=10, block_ms=0, reclaim_min_idle_ms=0) == 3   # drains all
    assert all(q.status(j) == jobqueue.SUCCEEDED for j in ids)


def test_reclaim_of_a_finished_job_does_not_rerun_or_overwrite(redis_url):
    # Review B1: a worker that finished (status SUCCEEDED + result written) but crashed before XACK leaves
    # the message pending. A reclaim must NOT re-run the executor or overwrite the reported result.
    import json as _json

    calls = []

    def once(kind, payload):
        calls.append(1)
        return {"n": len(calls)}

    ns = _ns()
    q = jobqueue.RedisJobQueue(redis_url, executor=once, namespace=ns)
    jid = q.submit("forecast", {})
    q.claim_without_processing("A")                     # claimed into A's PEL, not acked
    q._r.hset(q._job_key(jid), mapping={"status": jobqueue.SUCCEEDED, "result": _json.dumps({"n": 1})})
    assert q.process_one("B", reclaim_min_idle_ms=0) is True
    assert calls == []                                  # NOT re-run (terminal short-circuit)
    assert q.result(jid) == {"n": 1}                    # original result preserved
    assert q.stream_len_pending() == 0                  # PEL cleared


def test_corrupt_message_without_a_job_hash_is_dead_lettered(redis_url):
    # A message whose job hash is missing/evicted must dead-letter, not run the executor with kind=None.
    calls = []

    def track(kind, payload):
        calls.append(kind)
        return {}

    ns = _ns()
    q = jobqueue.RedisJobQueue(redis_url, executor=track, namespace=ns)
    q._r.xadd(f"{ns}:jobs", {"job_id": "ghost"})        # enqueue with no backing hash
    q.process_one("w1", reclaim_min_idle_ms=0)
    assert calls == []                                   # executor not invoked on a corrupt message
    assert q.dead_letter_len() == 1
    assert q.status("ghost") == jobqueue.FAILED


def test_job_tenant_round_trips_in_redis(redis_url):
    # The submitter's tenant is stored on the Redis job hash and read back (A4b job-result isolation).
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=_ns())
    jid = q.submit("forecast", {"project_id": "p1", "tenant": "acme"})
    assert q.job_tenant(jid) == "acme"
    jid2 = q.submit("forecast", {"project_id": "p2"})          # no tenant → None (legacy, unconstrained)
    assert q.job_tenant(jid2) is None


def test_idempotency_reservation_has_a_ttl(redis_url):
    # The reservation expires, so the keyspace is bounded and a lost-before-enqueue key self-heals.
    ns = _ns()
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=ns, idem_ttl_s=3600)
    q.submit("forecast", {}, idempotency_key="K")
    assert q._r.ttl(f"{ns}:idem:K") > 0


def test_api_served_path_enqueues_and_a_worker_completes(redis_url):
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    q = jobqueue.RedisJobQueue(redis_url, executor=_ok_executor, namespace=_ns())
    app = api.create_app(store=store, queue=q, jwt_secret=SECRET)
    client = TestClient(app)
    token = jwt.encode({"sub": "u1", "role": "controls", "projects": [str(p.id)]}, SECRET, algorithm="HS256")
    h = {"Authorization": f"Bearer {token}"}

    handle = client.post(f"/projects/{p.id}/forecasts", headers=h, json={}).json()
    jid = handle["job_id"]
    assert client.get(f"/jobs/{jid}", headers=h).json()["status"] == jobqueue.QUEUED  # not run inline
    assert q.process_one("w1") is True
    state = client.get(f"/jobs/{jid}", headers=h).json()
    assert state["status"] == jobqueue.SUCCEEDED and state["result_url"]
    assert client.get(state["result_url"], headers=h).json()["kind"] == "forecast"
