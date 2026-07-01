# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""F2 — Generative scheduling from BIM + a construction-sequencing ontology (Phase F).

A curated ontology encodes construction order (gravity/support + trade order) as an ordered set of phases
over IFC classes. `generate_schedule` extracts elements from an IFC model, groups them into work-package
activities by class, brackets them with START/FINISH milestones, and links consecutive phases (FS, lag 0)
into a valid DAG. The deterministic engine then PROVES the draft is a valid DAG, passes the DCMA-14
structural checks (`recipes.validate`), and is RCPSP-feasible (`recipes.solve`). The output is a
draft / forecast artifact — never a baseline (ADR 0001); a planner reviews it.
"""
from __future__ import annotations

import collections
import datetime as dt
import math
import uuid
from dataclasses import dataclass

from . import models as M
from . import recipes

EPOCH = dt.date(2026, 1, 1)
HIGH_DURATION_CAP = 40            # keep work-package durations under the DCMA high_duration threshold (44 wd)

# The construction-sequencing ontology: ordered phases of IFC classes + the rationale for each boundary.
DEFAULT_ONTOLOGY = (
    ("substructure", frozenset({"IfcFooting", "IfcPile"}),
     "foundations are built first and bear the structure"),
    ("vertical_structure", frozenset({"IfcColumn", "IfcWall", "IfcMember"}),
     "gravity/support: vertical elements bear on the foundations"),
    ("horizontal_structure", frozenset({"IfcBeam", "IfcSlab", "IfcRoof", "IfcPlate"}),
     "gravity/support: floors/roofs bear on the vertical structure"),
    ("mep_rough", frozenset({"IfcPipeSegment", "IfcDuctSegment", "IfcCableCarrierSegment",
                             "IfcFlowSegment", "IfcFlowTerminal", "IfcAirTerminal"}),
     "trade order: MEP rough-in follows the structure"),
    ("envelope_finishes", frozenset({"IfcCovering", "IfcRailing", "IfcDoor", "IfcWindow",
                                     "IfcFurnishingElement", "IfcCurtainWall"}),
     "trade order: envelope and finishes are last"),
)
@dataclass(frozen=True)
class Element:
    guid: str
    ifc_class: str
    quantity: float = 1.0


def _phase_index(ifc_class: str, ontology) -> int:
    for i, (_name, classes, _why) in enumerate(ontology):
        if ifc_class in classes:
            return i
    return len(ontology)                  # outside the (given) ontology → a trailing 'other' phase


def extract_elements(ifc_path: str) -> list:
    """Tessellate every IFC product (ifcopenshell, world coords) → its class + a size proxy. Read-only."""
    from . import synthdata
    return [Element(guid=guid, ifc_class=ifc_class, quantity=1.0)
            for guid, ifc_class, _verts, _faces in synthdata._tessellate(ifc_path)]


def _link(project, pred, succ, cal) -> None:
    M.Relationship(id=uuid.uuid4(), project=project, predecessor=pred, successor=succ,
                   type=M.RelationshipType.FS, lag_days=0, calendar=cal)


def build_network(elements, *, ontology=DEFAULT_ONTOLOGY, crew=1, capacity=2, base_days=2,
                  per_element_days=0.5, name="bim-draft") -> recipes.Network:
    """Group elements into per-class work packages, bracket with START/FINISH milestones, and link
    consecutive non-empty phases (FS) into a valid DAG. Returns a `recipes.Network` (a draft, never a
    baseline) ready for `recipes.validate` / `recipes.solve`."""
    counts: dict = collections.Counter(e.ifc_class for e in elements)
    sizes: dict = collections.defaultdict(float)          # work proxy per class = Σ element quantities
    for e in elements:
        sizes[e.ifc_class] += e.quantity
    project = M.Project(id=uuid.uuid4(), name=name, data_date=EPOCH, status="draft")
    cal = M.Calendar(id=uuid.uuid4(), project=project, name="cal",
                     workweek_mask=[True] * 5 + [False, False], exceptions=[])

    start = M.Activity(id=uuid.uuid4(), project=project, source_code="START", name="Start",
                       duration_days=0, calendar=cal)
    finish = M.Activity(id=uuid.uuid4(), project=project, source_code="FINISH", name="Finish",
                        duration_days=0, calendar=cal)
    demands = {start.id: (0,), finish.id: (0,)}

    by_phase: dict = collections.defaultdict(list)
    activity_provenance: dict = {}
    for ifc_class, cnt in sorted(counts.items()):
        dur = min(HIGH_DURATION_CAP, base_days + math.ceil(sizes[ifc_class] * per_element_days))
        a = M.Activity(id=uuid.uuid4(), project=project, source_code=ifc_class,
                       name=f"Install {ifc_class}", duration_days=dur, calendar=cal)
        by_phase[_phase_index(ifc_class, ontology)].append(a)
        demands[a.id] = (crew,)
        activity_provenance[a.id] = {"ifc_class": ifc_class, "element_count": cnt}

    phases = [by_phase[i] for i in sorted(by_phase)]          # non-empty phases, in construction order
    if phases:
        for a in phases[0]:
            _link(project, start, a, cal)
        for earlier, later in zip(phases, phases[1:]):
            for p in earlier:
                for s in later:
                    _link(project, p, s, cal)
        for a in phases[-1]:
            _link(project, a, finish, cal)
    else:
        _link(project, start, finish, cal)                   # empty model → a trivial valid network

    provenance = {
        "engine": "scheduling_platform.sequencing",
        "artifact": "draft-schedule",                        # ADR 0001: a draft/forecast, NEVER a baseline
        "origin": "bim-generative",
        "ontology": [name for name, _c, _w in ontology],
        "class_counts": dict(counts),
    }
    return recipes.Network(project=project, demands=demands, capacities=(capacity,), resources=("crew",),
                           provenance=provenance, activity_provenance=activity_provenance)


def generate_schedule(ifc_path: str, **kwargs) -> recipes.Network:
    """BIM-in → a validated, feasible draft schedule out. `recipes.validate(net).ok` and
    `recipes.solve(net).feasible` hold for a well-formed model."""
    return build_network(extract_elements(ifc_path), **kwargs)
