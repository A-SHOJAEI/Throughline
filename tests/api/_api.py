"""Fixtures for the API contract tests: an in-memory store seeded with a project + an approved
baseline + an awaiting/rejected narrative, a deterministic stub job executor, JWT minting for
auth/RBAC, and a TestClient factory. Offline + deterministic (no Docker, no real model).
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
from fastapi.testclient import TestClient

from scheduling_platform import agent, api, narrative, rag
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType

TEST_SECRET = "test-secret-key-at-least-32-bytes-long"  # >=32 bytes -> no HS256 key-length warning
EPOCH = dt.date(2026, 6, 1)


def build_project(a_dur=5):
    p = M.Project(id=uuid.uuid4(), name="Tower A", data_date=EPOCH, status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="Excavate", duration_days=a_dur, calendar=cal)
    b = M.Activity(id=uuid.uuid4(), project=p, source_code="B", name="Pour", duration_days=3, calendar=cal)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=b,
                   type=RelationshipType.FS, lag_days=0, calendar=cal)
    return p


def build_evidence():
    return rag.build_index(
        (rag.Document(id="rfi-1", timestamp="2026-03-14",
                      text="The Zone A pour was delayed pending rebar inspection."),),
        seed=0,
    )


def _narratives():
    ev = build_evidence()
    cid = ev.chunks[0].citation_id
    scen = {"question": "why is it late", "method": "AACE RP 29R-03 MIP 3.7",
            "facts": {"delay_days": 5}, "required_sections": ("summary",)}
    good = narrative.Narrative(method=scen["method"],
                               sections=(("summary", "The project is 5 days behind schedule."),),
                               claims=(agent.Claim(fact_key="delay_days", value=5, citation_id=cid),))
    bad = narrative.Narrative(method=scen["method"],
                              sections=(("summary", "The project is 99 days behind schedule."),),
                              claims=(agent.Claim(fact_key="delay_days", value=5, citation_id=cid),))
    awaiting = narrative.generate(scen, llm=lambda *_a, **_k: good, evidence=ev)
    rejected = narrative.generate(scen, llm=lambda *_a, **_k: bad, evidence=ev)
    return awaiting, rejected, ev


def seeded():
    store = api.InMemoryStore()
    p = build_project()
    store.add_project(p)
    baseline_id = store.add_baseline(p.id, status="approved",
                                     snapshot={"activities": [{"code": "A", "dur": 5}, {"code": "B", "dur": 3}]})
    awaiting, rejected, ev = _narratives()
    ids = {
        "project": p.id,
        "baseline": baseline_id,
        "baseline_draft": store.add_baseline(p.id, status="draft", snapshot={"activities": []}),
        "narrative_awaiting": store.add_narrative(p.id, awaiting, evidence=ev),
        "narrative_rejected": store.add_narrative(p.id, rejected, evidence=ev),
        # compare baseline: same structure as the current project but A's duration is 4 (current = 5)
        "compare_baseline": store.add_compare_baseline(p.id, build_project(a_dur=4)),
    }
    # portfolio: immutable per-project projection rows (ADR 0002), + a second project for aggregation
    store.add_portfolio_snapshot({"project_id": str(p.id), "name": p.name, "milestone_confidence": 0.78,
                                  "delay_exposure_wd": 9, "productivity_drift": -0.05})
    store.add_portfolio_snapshot({"project_id": str(uuid.uuid4()), "name": "Tower B",
                                  "milestone_confidence": 0.62, "delay_exposure_wd": 14, "productivity_drift": -0.12})
    store.set_locations(p.id, ["L1", "L2", "L3", "Penthouse"])
    return store, ids


def make_owner():
    """A client + an owner (org-wide) token for the portfolio view."""
    client, ids = make_app()
    return client, ids, auth(mint(role="owner", projects=[]))


def stub_executor(kind, payload):
    """Deterministic canned job results (no real engine compute), each carrying provenance."""
    canned = {
        "forecast": {"p50_days": 8, "p80_days": 11,
                     "percentiles": {"p10": "2026-08-04", "p50": "2026-08-09",
                                     "p80": "2026-08-14", "p90": "2026-08-20"},
                     "drivers": [{"id": "A", "name": "Excavate", "criticality": 0.82, "score": 0.61},
                                 {"id": "B", "name": "Pour", "criticality": 0.55, "score": 0.30}],
                     "mean_finish_days": 8.6,
                     "provenance": {"engine": "sra", "model_version": "stub", "source": "forecast"}},
        "import": {"activities": 2,
                   "provenance": {"engine": "importer", "model_version": "stub", "source": "import"}},
        "scenario": {"makespan": 8,
                     "provenance": {"engine": "rcpsp", "model_version": "stub", "source": "scenario"}},
        "narrative": {"status": "awaiting_approval",
                      "provenance": {"engine": "narrative", "model_version": "stub", "source": "narrative"}},
    }
    return canned.get(kind, {"provenance": {"engine": kind, "model_version": "stub"}})


def mint(role="controls", projects=None, sub="u1", secret=TEST_SECRET):
    claims = {"sub": sub, "role": role, "projects": [str(x) for x in (projects or [])]}
    return jwt.encode(claims, secret, algorithm="HS256")


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_app(executor=stub_executor):
    store, ids = seeded()
    app = api.create_app(store=store, executor=executor, jwt_secret=TEST_SECRET)
    return TestClient(app), ids


# Convenience: a client + a controls-role token scoped to the seeded project.
def make_authed():
    client, ids = make_app()
    token = mint(role="controls", projects=[ids["project"]])
    return client, ids, auth(token)
