"""Property (Hypothesis): percentages stay in [0,1]; offender counts never exceed the activity
count; CPLI/BEI >= 0; a clean schedule passes all 14; and injecting a single defect flips the
corresponding check. RED until scheduling_platform.dcma is implemented.
"""
from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _dcma import (
    CHECK_NAMES,
    EPOCH,
    PERCENT_CHECKS,
    add_activity,
    add_rel,
    build,
    clean_chain,
)
from scheduling_platform import dcma
from scheduling_platform import models as M
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.property


@st.composite
def schedules(draw):
    n = draw(st.integers(min_value=2, max_value=10))
    durs = draw(st.lists(st.integers(min_value=1, max_value=50), min_size=n, max_size=n))
    acts = [{"code": f"A{i}", "dur": durs[i]} for i in range(n)]
    rels = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(n - 1)]  # connected spine
    extra = draw(
        st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=n - 1),
                st.integers(min_value=0, max_value=n - 1),
                st.sampled_from(list(RT)),
                st.integers(min_value=-3, max_value=5),
            ),
            max_size=6,
        )
    )
    for (a, b, t, lag) in extra:
        if a < b:  # forward edges only -> stays a DAG
            rels.append((f"A{a}", f"A{b}", t, lag))
    proj, _ = build(acts, rels)
    return proj


# Leads/lags/relationship-type offenders are relationships, so they are bounded by the
# relationship count (which can exceed the activity count); the rest are bounded by activities.
REL_CHECKS = {"leads", "lags", "relationship_types"}


@settings(max_examples=60, deadline=None)
@given(schedules())
def test_metrics_stay_in_bounds(proj):
    report = dcma.assess(proj)
    total = len(proj.activities)
    rel_total = len(proj.relationships)
    for name in PERCENT_CHECKS:
        value = report.checks[name].value
        assert 0.0 <= value <= 1.0, f"{name} value {value} out of [0,1]"
        population = rel_total if name in REL_CHECKS else total
        assert len(report.checks[name].offenders) <= population
    assert report.checks["cpli"].value >= 0.0
    assert report.checks["bei"].value >= 0.0
    assert report.checks["invalid_dates"].value >= 0
    assert isinstance(report.checks["critical_path_test"].passed, bool)


@settings(max_examples=30, deadline=None)
@given(st.integers(min_value=2, max_value=8), st.integers(min_value=1, max_value=40))
def test_clean_chain_always_passes_all_14(n, dur):
    proj, _ = clean_chain(n=n, dur=dur)
    report = dcma.assess(proj)
    for name in CHECK_NAMES:
        assert report.checks[name].passed, f"{name} failed on a clean chain (n={n}, dur={dur})"


# --- single-defect isolation: injecting one defect flips exactly the matching check ----------


def _logic():
    proj, _ = clean_chain(n=6)
    add_activity(proj, "DANGLE")  # no predecessor, no successor
    return proj, {}


def _leads():
    proj, by = clean_chain(n=6)
    add_rel(proj, by, "A0", "A2", RT.FS, -1)
    return proj, {}


def _lags():
    proj, by = clean_chain(n=6)
    add_rel(proj, by, "A0", "A2", RT.FS, 2)
    return proj, {}


def _relationship_types():
    proj, by = clean_chain(n=6)
    add_rel(proj, by, "A0", "A2", RT.SS, 0)
    return proj, {}


def _hard_constraints():
    proj, by = clean_chain(n=6)
    by["A1"].constraint_type = M.ConstraintType.MFO
    return proj, {}


def _high_duration():
    proj, by = clean_chain(n=6)
    by["A2"].duration_days = 60
    return proj, {}


def _high_float():
    proj, by = clean_chain(n=12, dur=5)  # 60-day critical spine
    by["P"] = add_activity(proj, "P", dur=1)  # register the new node so add_rel can resolve it
    add_rel(proj, by, "A0", "P", RT.FS, 0)
    add_rel(proj, by, "P", "A11", RT.FS, 0)  # 1-day task floating in a 60-day window
    return proj, {}


def _negative_float():
    proj, _ = clean_chain(n=8, dur=5)
    return proj, {"deadline": EPOCH + dt.timedelta(days=20)}


def _resources():
    proj, _ = clean_chain(n=6)
    only_first = {proj.activities[0].id}  # resource-loaded, but most activities unassigned
    return proj, {"resourced": only_first}


def _invalid_dates():
    proj, by = clean_chain(n=6)
    by["A2"].planned_finish = dt.datetime(2026, 6, 6)  # forecast finish before the status date
    return proj, {"status_date": EPOCH + dt.timedelta(days=30)}


def _missed():
    proj, by = clean_chain(n=6)
    by["A2"].planned_finish = dt.datetime(2026, 6, 6)
    return proj, {"status_date": EPOCH + dt.timedelta(days=30), "actual_finishes": {}}


# (name, builder, must-still-pass checks). Builders return (project, assess_kwargs).
ISOLATED = [
    ("logic", _logic, ["leads", "lags", "high_duration", "relationship_types"]),
    ("leads", _leads, ["logic", "high_duration", "lags"]),
    ("lags", _lags, ["logic", "leads", "high_duration"]),
    ("relationship_types", _relationship_types, ["logic", "leads", "high_duration"]),
    ("hard_constraints", _hard_constraints, ["logic", "leads", "high_duration"]),
    ("high_duration", _high_duration, ["logic", "leads", "relationship_types"]),
    ("high_float", _high_float, ["logic", "leads", "high_duration"]),
    ("negative_float", _negative_float, ["logic", "leads", "hard_constraints"]),
    ("resources", _resources, ["logic", "leads", "high_duration"]),
    ("invalid_dates", _invalid_dates, ["logic", "leads", "high_duration"]),
    ("missed_tasks", _missed, ["logic", "leads", "hard_constraints"]),
]


@pytest.mark.parametrize("name,builder,still_pass", ISOLATED, ids=[c[0] for c in ISOLATED])
def test_single_defect_flips_its_check(name, builder, still_pass):
    proj, kwargs = builder()
    report = dcma.assess(proj, **kwargs)
    assert not report.checks[name].passed, f"injected {name} defect should fail the {name} check"
    for other in still_pass:
        assert report.checks[other].passed, f"{name} defect should not flip {other}"
