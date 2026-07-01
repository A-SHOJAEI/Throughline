"""Persistence of pending-approval runs (ADR 0009): a gated run's deterministic snapshot survives
across sessions so the human-approval breakpoint is durable in PostgreSQL.

Three layers, by dependency:
- pure snapshot round-trip (offline) — to_snapshot/from_snapshot are byte-stable and lossless;
- the persist/load/approve_persisted glue against a session double (offline) — the orchestration logic;
- a real Postgres round-trip (Docker-gated via the root conftest's db_session) — the integration.
"""
from __future__ import annotations

import uuid

import pytest

from _agent import (
    FACTS, REQUEST, evidence, good_draft, invented_number_draft, stub_llm,
)
from scheduling_platform import agent
from scheduling_platform import models as M
from scheduling_platform.baseline import canonical_bytes

pytestmark = pytest.mark.contract


# --------------------------------------------------------------------------- pure snapshot (offline)


def test_run_snapshot_round_trips_losslessly():
    run = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    back = agent.from_snapshot(agent.to_snapshot(run))
    assert back.status == run.status == "awaiting_approval"
    assert back.draft.method == run.draft.method
    assert [c.value for c in back.draft.claims] == [c.value for c in run.draft.claims]
    assert [c.citation_id for c in back.draft.claims] == [c.citation_id for c in run.draft.claims]
    assert [a.node for a in back.audit_trail] == [a.node for a in run.audit_trail]
    assert back.validation.ok == run.validation.ok
    # idempotent: re-serializing the reconstructed run reproduces the snapshot byte-for-byte
    assert canonical_bytes(agent.to_snapshot(back)) == canonical_bytes(agent.to_snapshot(run))


def test_rejected_run_snapshot_preserves_failures():
    run = agent.run_narrative(REQUEST, llm=stub_llm(invented_number_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    back = agent.from_snapshot(agent.to_snapshot(run))
    assert back.status == "rejected"
    assert not back.validation.ok
    assert back.validation.failures   # the rejection reasons survive serialization


# --------------------------------------------------------------------------- glue (offline double)


class _FakeSession:
    """A minimal stand-in for a SQLAlchemy Session so the persist/load/approve glue is exercised
    offline; the real Postgres behavior is the Docker-gated test below."""

    def __init__(self):
        self._store = {}

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self._store[obj.id] = obj

    def flush(self):
        pass

    def get(self, _cls, ident):
        return self._store.get(ident)


def test_persist_load_approve_via_session_double():
    sess = _FakeSession()
    run = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    run_id = agent.persist_pending(run, sess)

    loaded = agent.load_run(sess, run_id)
    assert loaded.status == "awaiting_approval"
    assert [a.node for a in loaded.audit_trail] == ["planner", "retrieval", "draft", "validator", "human_approval"]
    assert loaded.draft.claims[0].value == 12

    final = agent.approve_persisted(sess, run_id, approver="alice")
    assert final.status == "finalized" and final.approver == "alice"
    nr = sess.get(M.NarrativeRun, run_id)
    assert nr.status == "finalized" and nr.approver == "alice"
    assert canonical_bytes(agent.to_snapshot(final)) == nr.snapshot_bytes()


def test_load_unknown_run_returns_none():
    assert agent.load_run(_FakeSession(), uuid.uuid4()) is None


# --------------------------------------------------------------------------- real Postgres (Docker)


def test_pending_approval_round_trips_through_postgres(db_session):
    run = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    run_id = agent.persist_pending(run, db_session)
    db_session.flush()
    db_session.expire_all()

    loaded = agent.load_run(db_session, run_id)
    assert loaded.status == "awaiting_approval"
    assert [a.node for a in loaded.audit_trail] == ["planner", "retrieval", "draft", "validator", "human_approval"]

    final = agent.approve_persisted(db_session, run_id, approver="alice")
    assert final.status == "finalized"
    db_session.expire_all()
    nr = db_session.get(M.NarrativeRun, run_id)
    assert nr.status == "finalized" and nr.approver == "alice"
    assert nr.snapshot_bytes() == canonical_bytes(nr.snapshot)   # byte-stable in JSONB
    assert canonical_bytes(agent.to_snapshot(final)) == nr.snapshot_bytes()
