"""F2 generative scheduling from BIM + sequencing ontology — BIM-in → a VALIDATED, FEASIBLE draft
schedule out: the curated construction-sequencing ontology (gravity/support + trade order) turns an IFC
model into work-package activities linked into a valid DAG that passes the DCMA-14 structural checks and is
RCPSP-feasible. A draft / forecast artifact, never a baseline (ADR 0001).

RED until scheduling_platform.sequencing exists.
"""
from __future__ import annotations

import collections
import pathlib

import pytest

from scheduling_platform import recipes, sequencing

pytestmark = pytest.mark.contract

_IFC = (pathlib.Path(__file__).resolve().parents[1]
        / "fixtures/ifc/IFC 4.0.2.1 (IFC 4)/PCERT-Sample-Scene/Building-Structural.ifc")


def _elems(*specs):
    return [sequencing.Element(guid=f"g{i}", ifc_class=c, quantity=q) for i, (c, q) in enumerate(specs)]


def _reaches(network, a_code, b_code) -> bool:
    """True iff the activity for class a_code can reach the one for b_code in the precedence DAG."""
    succ = collections.defaultdict(list)
    for r in network.project.relationships:
        succ[r.predecessor.source_code].append(r.successor.source_code)
    seen, stack = set(), [a_code]
    while stack:
        n = stack.pop()
        for m in succ[n]:
            if m == b_code:
                return True
            if m not in seen:
                seen.add(m)
                stack.append(m)
    return False


def _codes(network):
    return {a.source_code for a in network.project.activities}


# --------------------------------------------------------------------------- end-to-end (real IFC)
def test_generate_valid_feasible_draft_from_bim():
    pytest.importorskip("ifcopenshell")
    net = sequencing.generate_schedule(str(_IFC))
    report = recipes.validate(net)
    assert report.ok and report.dag, f"invalid draft: {report.dcma_failures}"   # valid DAG + DCMA structural
    assert recipes.solve(net).feasible                                          # RCPSP-feasible
    assert len(net.project.activities) >= 3                                     # work packages + milestones


def test_extract_elements_returns_multiclass():
    pytest.importorskip("ifcopenshell")
    els = sequencing.extract_elements(str(_IFC))
    assert els and len({e.ifc_class for e in els}) >= 2


# --------------------------------------------------------------------------- ontology rules (controlled)
def test_footing_precedes_column():
    net = sequencing.build_network(_elems(("IfcColumn", 4), ("IfcFooting", 4)))
    assert _reaches(net, "IfcFooting", "IfcColumn")
    assert not _reaches(net, "IfcColumn", "IfcFooting")


def test_vertical_structure_precedes_horizontal():
    net = sequencing.build_network(_elems(("IfcSlab", 6), ("IfcColumn", 4), ("IfcWall", 4)))
    assert _reaches(net, "IfcColumn", "IfcSlab") and _reaches(net, "IfcWall", "IfcSlab")


def test_structure_precedes_mep_precedes_finishes():
    net = sequencing.build_network(_elems(("IfcSlab", 6), ("IfcPipeSegment", 8), ("IfcCovering", 10)))
    assert _reaches(net, "IfcSlab", "IfcPipeSegment")        # MEP rough after structure
    assert _reaches(net, "IfcPipeSegment", "IfcCovering")    # finishes after MEP


def test_all_phases_form_a_valid_dag():
    net = sequencing.build_network(_elems(
        ("IfcFooting", 3), ("IfcColumn", 4), ("IfcWall", 4), ("IfcBeam", 5), ("IfcSlab", 6),
        ("IfcPipeSegment", 8), ("IfcDuctSegment", 6), ("IfcCovering", 10), ("IfcRailing", 2)))
    report = recipes.validate(net)
    assert report.dag and report.ok, f"structural failures: {report.dcma_failures}"


def test_solved_schedule_respects_capacity():
    net = sequencing.build_network(_elems(("IfcColumn", 4), ("IfcWall", 4), ("IfcBeam", 5)), capacity=2)
    sched = recipes.solve(net)
    assert sched.feasible
    # peak concurrent crew usage never exceeds the capacity
    acts = list(net.project.activities)
    idx = {a.id: i for i, a in enumerate(acts)}
    dur = [a.duration_days for a in acts]
    horizon = sched.makespan
    for t in range(horizon):
        used = sum(net.demands[a.id][0] for a in acts
                   if sched.starts[idx[a.id]] <= t < sched.starts[idx[a.id]] + dur[idx[a.id]])
        assert used <= net.capacities[0]


# --------------------------------------------------------------------------- never a baseline / degenerate
def test_draft_is_never_a_baseline():
    net = sequencing.build_network(_elems(("IfcColumn", 4), ("IfcSlab", 6)))
    assert net.provenance.get("artifact") == "draft-schedule"
    assert "baseline" not in str(net.provenance.get("artifact"))


def test_custom_ontology_unknown_class_is_trailing():
    # a custom ontology longer than the default must still bucket unknown classes AFTER its last phase
    onto = tuple((f"p{i}", frozenset({f"C{i}"}), "") for i in range(6))
    net = sequencing.build_network(_elems(("C5", 2), ("ZZZUnknown", 2)), ontology=onto)
    assert _reaches(net, "C5", "ZZZUnknown")             # unknown trails the last real phase
    assert not _reaches(net, "ZZZUnknown", "C5")


def test_higher_quantity_yields_longer_duration():
    small = sequencing.build_network([sequencing.Element("g", "IfcColumn", 1)],
                                     per_element_days=1, base_days=1)
    big = sequencing.build_network([sequencing.Element("g", "IfcColumn", 20)],
                                   per_element_days=1, base_days=1)
    d = lambda net: {a.source_code: a.duration_days for a in net.project.activities}["IfcColumn"]
    assert d(big) > d(small)                             # quantity (size) drives the work-package duration


def test_single_class_and_empty_are_valid():
    one = sequencing.build_network(_elems(("IfcColumn", 4)))
    assert recipes.validate(one).ok and "IfcColumn" in _codes(one)
    empty = sequencing.build_network([])
    assert recipes.validate(empty).ok            # trivial network, no crash
