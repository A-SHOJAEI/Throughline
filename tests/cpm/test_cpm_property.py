"""Property invariants for the CPM kernel (Hypothesis), over generated DAGs on a continuous
calendar (so working days == calendar days and the arithmetic is checkable).

RED until scheduling_platform.cpm is implemented.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _cpm import build_network
from scheduling_platform import cpm
from scheduling_platform.errors import ScheduleCycleError
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.property


@st.composite
def dags(draw):
    n = draw(st.integers(min_value=2, max_value=8))
    activities = [(f"A{i}", draw(st.integers(min_value=1, max_value=6))) for i in range(n)]
    edges = []
    for u in range(n):  # only low -> high edges => acyclic
        for v in range(u + 1, n):
            if draw(st.booleans()):
                edges.append((f"A{u}", f"A{v}", RT.FS, 0))
    return activities, edges


@settings(max_examples=50, deadline=None)
@given(dags())
def test_ef_equals_es_plus_duration(data):
    activities, edges = data
    proj, a = build_network(activities, edges)
    early = cpm.forward_pass(proj)
    for code, dur in activities:
        es, ef = early[a[code].id]
        assert (ef - es).days == dur - 1  # continuous calendar: span of `dur` working days


@settings(max_examples=50, deadline=None)
@given(dags())
def test_floats_nonnegative_and_some_activity_is_critical(data):
    activities, edges = data
    proj, a = build_network(activities, edges)
    fl = cpm.floats(proj)
    for code, _ in activities:
        tf, ff = fl[a[code].id]
        assert tf >= 0
        assert ff >= 0
    assert any(fl[a[c].id][0] == 0 for c, _ in activities)  # the longest path is critical


@settings(max_examples=50, deadline=None)
@given(dags())
def test_forward_and_backward_agree_on_project_length(data):
    activities, edges = data
    proj, a = build_network(activities, edges)
    early = cpm.forward_pass(proj)
    late = cpm.backward_pass(proj)
    assert max(ef for _, ef in early.values()) == max(lf for _, lf in late.values())


@settings(max_examples=30, deadline=None)
@given(dags())
def test_cycles_are_rejected(data):
    activities, edges = data
    if not edges:
        return  # no edge to reverse
    pred, succ, _, _ = edges[0]
    proj, _ = build_network(activities, edges + [(succ, pred, RT.FS, 0)])  # adds a back-edge
    with pytest.raises(ScheduleCycleError):
        cpm.forward_pass(proj)


@settings(max_examples=40, deadline=None)
@given(d_pred=st.integers(1, 8), d_succ=st.integers(1, 8), lag=st.integers(0, 5))
def test_fs_equivalent_to_ss_with_shifted_lag(d_pred, d_succ, lag):
    # Type symmetry: FS(lag) gives ES_B = EF_A + lag = ES_A + d_pred + lag == SS(d_pred + lag).
    fs_proj, fa = build_network([("A", d_pred), ("B", d_succ)], [("A", "B", RT.FS, lag)])
    ss_proj, sa = build_network([("A", d_pred), ("B", d_succ)], [("A", "B", RT.SS, d_pred + lag)])
    assert cpm.forward_pass(fs_proj)[fa["B"].id] == cpm.forward_pass(ss_proj)[sa["B"].id]
