"""Property-based invariants for the canonical schema (Hypothesis).

Per docs/specs/canonical-schema.md. These are deliberately PURE (no per-example DB round-trip)
so Hypothesis can explore many cases fast; the DB-enforced versions of the same invariants are
covered once each in test_contract.py / test_golden.py.

RED until the models are implemented (Step 2): importing `scheduling_platform` fails, which is
the intended red for this component.
"""
from __future__ import annotations

import json

import pytest
from hypothesis import given, strategies as st

from scheduling_platform import baseline, network
from scheduling_platform import models as M

pytestmark = pytest.mark.property


# (b) Relationship.type accepts exactly {FS, SS, FF, SF} and nothing else.
def test_relationship_type_domain_is_exactly_four():
    assert {t.value for t in M.RelationshipType} == {"FS", "SS", "FF", "SF"}


@given(bad=st.text().filter(lambda s: s not in {"FS", "SS", "FF", "SF"}))
def test_relationship_type_rejects_anything_else(bad):
    with pytest.raises((ValueError, KeyError)):
        M.RelationshipType(bad)


# (c) lag_days is an integer column.
def test_lag_days_is_an_integer_column():
    from sqlalchemy import Integer

    assert isinstance(M.Relationship.__table__.c.lag_days.type, Integer)


# (a) A cycle can never be committed: the validated insert path's pure cycle detector must
# accept every acyclic edge set and reject any edge that closes a cycle.
@st.composite
def _dags(draw):
    n = draw(st.integers(min_value=2, max_value=12))
    edges = []
    for u in range(n):  # nodes are 0..n-1 in topological order; edges only go low -> high
        for v in range(u + 1, n):
            if draw(st.booleans()):
                edges.append((u, v))
    return n, edges


@given(_dags())
def test_forward_only_edge_sets_are_acyclic(data):
    _, edges = data
    assert network.detect_cycle(edges) is False


@given(_dags())
def test_a_back_edge_closes_a_cycle(data):
    _, edges = data
    if not edges:
        return  # no edge to reverse; nothing to close
    u, v = edges[0]
    assert network.detect_cycle(edges + [(v, u)]) is True


# (d) A BaselineVersion snapshot re-serializes to a byte-stable, equal payload.
_scalars = (
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text()
)
_json = st.recursive(
    _scalars,
    lambda children: st.lists(children, max_size=4)
    | st.dictionaries(st.text(max_size=8), children, max_size=4),
    max_leaves=15,
)


@given(payload=st.dictionaries(st.text(max_size=8), _json, max_size=6))
def test_canonical_snapshot_bytes_are_deterministic_and_roundtrip(payload):
    b1 = baseline.canonical_bytes(payload)
    b2 = baseline.canonical_bytes(payload)
    assert b1 == b2  # deterministic for identical input
    reparsed = json.loads(b1.decode("utf-8"))
    assert baseline.canonical_bytes(reparsed) == b1  # parse -> re-serialize is byte-stable
