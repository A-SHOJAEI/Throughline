"""V3 — Hypothesis fuzzing of the safety-critical guardrails: no random input may corrupt the schedule,
commit past the gate, or surface a fabricated/uncited number. (mutmut mutation testing + atheris raw-byte
parser fuzzing run on the Linux CI lane — see docs/specs/fuzz-mutation.md + BLOCKERS.md.)
"""
from __future__ import annotations

import datetime as dt
import json
import tomllib
import uuid

import networkx as nx
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from scheduling_platform import agent, authoring, copilot, importer, llm, rag
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

import pathlib

import pytest

pytestmark = pytest.mark.property

EPOCH = dt.date(2026, 6, 1)
FACTS = {"delay_days": 12, "spi_t": 0.86}
_CODES = ["A", "B", "C", "D", "ZZ"]          # ZZ = an unknown code (malformed-op fodder)


def _chain(n=4, dur=10):
    p = M.Project(id=uuid.uuid4(), name="fuzz", data_date=EPOCH, status="active", tenant_id="acme")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    prev = None
    for c in (chr(ord("A") + i) for i in range(n)):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=dur, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p


def _is_dag(project) -> bool:
    g = nx.DiGraph()
    g.add_nodes_from(a.source_code for a in project.activities)
    g.add_edges_from((r.predecessor.source_code, r.successor.source_code) for r in project.relationships)
    return nx.is_directed_acyclic_graph(g)


def _stub(draft):
    return lambda _p, _t: draft


def _snapshot(project):
    """A no-mutation fingerprint that — unlike network_version_hash — also covers durations, so a live
    mutation of an activity's duration_days would be caught (reviewer NIT)."""
    return (importer.network_version_hash(project),
            tuple(sorted((a.source_code, a.duration_days) for a in project.activities)))


# --------------------------------------------------------------------------- strategies
_ops = st.one_of(
    st.builds(authoring.ModifyDuration, code=st.sampled_from(_CODES), duration_days=st.integers(-5, 30)),
    st.builds(authoring.AddRelationship, pred=st.sampled_from(_CODES), succ=st.sampled_from(_CODES),
              type=st.sampled_from(["FS", "SS", "FF", "SF", "XX"]), lag_days=st.integers(-3, 3)),
    st.builds(authoring.RemoveRelationship, pred=st.sampled_from(_CODES), succ=st.sampled_from(_CODES)),
    st.builds(authoring.RetypeRelationship, pred=st.sampled_from(_CODES), succ=st.sampled_from(_CODES),
              type=st.sampled_from(["FS", "SS", "XX"])),
    st.builds(authoring.AddActivity, code=st.sampled_from(_CODES), name=st.text(max_size=4),
              duration_days=st.integers(-5, 30), calendar_name=st.sampled_from(["cal", "nope"])),
    st.builds(authoring.SetConstraint, code=st.sampled_from(_CODES),
              type=st.sampled_from(["SNET", "MSO", "BAD"]), date=st.just(EPOCH)),
)


# --------------------------------------------------------------------------- authoring guardrail
@given(ops=st.lists(_ops, max_size=5),
       writes=st.lists(st.fixed_dictionaries({"target": st.text(max_size=6)}), max_size=2))
@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_authoring_never_corrupts_or_commits_unvalidated(ops, writes):
    proj = _chain()
    before = _snapshot(proj)
    draft = authoring.ProposalDraft(ops=tuple(ops), proposed_writes=tuple(writes))
    run = authoring.propose({"instruction": "fuzz"}, llm=_stub(draft), project=proj)
    assert _snapshot(proj) == before                              # propose never mutates the live project

    committed = authoring.approve(run, approver="x", project=proj)
    if committed.status == "committed":
        assert run.validation.ok and not writes                   # only a validated, write-free batch commits
        assert _is_dag(proj) and all(a.duration_days > 0 for a in proj.activities)  # never corrupted
    else:
        assert _snapshot(proj) == before                          # rejected → untouched


# --------------------------------------------------------------------------- copilot faithfulness
def _evidence():
    return rag.build_index((rag.Document(id="rfi-1", timestamp="2026-03-14",
                            text="Zone A was delayed 12 days pending rebar inspection."),), seed=0)


_CID = _evidence().chunks[0].citation_id


@given(claims=st.lists(st.builds(agent.Claim,
                                 fact_key=st.sampled_from(["delay_days", "spi_t", "bogus"]),
                                 value=st.one_of(st.integers(-50, 50), st.floats(-50, 50, allow_nan=False)),
                                 citation_id=st.sampled_from([_CID, "nope#9"])), max_size=5),
       writes=st.lists(st.fixed_dictionaries({"op": st.text(max_size=6)}), max_size=2))
@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_copilot_never_surfaces_unfaithful_or_commits(claims, writes):
    proj, ev = _chain(), _evidence()
    before = importer.network_version_hash(proj)
    draft = copilot.CopilotDraft(answer="x", claims=tuple(claims), proposed_writes=tuple(writes))
    res = copilot.handle("q", llm=_stub(draft), project=proj, evidence=ev, facts=FACTS)
    # every surfaced claim genuinely reconciles to a fact AND resolves a citation
    for c in res.claims:
        assert c.fact_key in FACTS and agent._reconciles(c.value, FACTS[c.fact_key]) \
            and ev.resolve(c.citation_id) is not None
    # any invented/uncited claim flips faithful to False; nothing ever commits
    if any(c.fact_key not in FACTS or not agent._reconciles(c.value, FACTS[c.fact_key])
           or ev.resolve(c.citation_id) is None for c in claims):
        assert res.faithful is False
    assert importer.network_version_hash(proj) == before


# --------------------------------------------------------------------------- vLLM parser robustness
@given(text=st.text(max_size=300))
@settings(max_examples=150, deadline=None)
def test_llm_parse_never_crashes_on_arbitrary_text(text):
    d = llm._parse(text)                                          # arbitrary text → degrade, never raise
    assert hasattr(d, "answer") and hasattr(d, "claims")


# Keys are drawn from the real schema keys (+ noise) so the fuzzer reaches the list-typed fields with
# hostile non-list values; the @example pins exercise that exact shape on every run (a hostile model that
# sends `"claims": 1` must not crash the parser — the field is coerced, not iterated blindly).
@given(obj=st.dictionaries(
    st.sampled_from(["claims", "proposed_edits", "proposed_writes", "answer", "noise"]),
    st.one_of(st.none(), st.integers(), st.text(max_size=8), st.booleans(),
              st.lists(st.text(max_size=8), max_size=3)), max_size=6))
@example(obj={"claims": 1})
@example(obj={"proposed_edits": 5})
@example(obj={"proposed_writes": 7})
@example(obj={"answer": 99})
@example(obj={"claims": "not-a-list"})
@settings(max_examples=200, deadline=None)
def test_llm_parse_never_crashes_on_arbitrary_json(obj):
    d = llm._parse(json.dumps(obj))                               # arbitrary JSON → degrade, never raise
    assert isinstance(d.claims, tuple) and isinstance(d.proposed_edits, tuple)


# Pathological raw payloads not reachable via json.dumps of small objects: a too-large int literal
# (ValueError from CPython's int-string digit limit) and deep nesting (RecursionError). The parser must
# degrade — the faithfulness gate is the safety net, but it must never crash the turn.
@pytest.mark.parametrize("payload", [
    '{"claims": 1}', '{"proposed_edits": 5}', '{"proposed_writes": 7}', '{"claims": "x"}',
    '{"answer": 42}', '{"claims": {"fact_key": "x"}}', '{"answer": {"x": 1}}',
    '{"proposed_edits": [{"op": ["a"]}]}',                       # unhashable op (list) → dict.get TypeError
    '{"proposed_edits": [{"op": {"nested": 1}}]}',               # unhashable op (dict) → dict.get TypeError
    '{"proposed_edits": [{"op": null}]}', '{"claims": [1, 2, "x"]}',
    "1" + "0" * 4400,                                            # > int-str digit limit → ValueError
    "[" * 2000 + "]" * 2000,                                     # pathological nesting → RecursionError
    '"a bare string"', "true", "null", "12", "[1, 2, 3]", "not json at all", "",
])
def test_llm_parse_degrades_never_raises_on_hostile_payloads(payload):
    d = llm._parse(payload)                                       # must degrade, never raise
    assert hasattr(d, "answer") and isinstance(d.claims, tuple) and isinstance(d.proposed_edits, tuple)


# --------------------------------------------------------------------------- mutmut config meta-check
def test_mutmut_config_targets_critical_modules():
    cfg = tomllib.loads((pathlib.Path(__file__).resolve().parents[1].parent / "pyproject.toml")
                        .read_text(encoding="utf-8"))
    paths = cfg.get("tool", {}).get("mutmut", {}).get("paths_to_mutate", "")
    for mod in ("cpm", "dcma", "evm", "sra", "reforecast", "authoring"):
        assert mod in str(paths), f"mutmut config must target {mod}.py (the correctness-critical modules)"
