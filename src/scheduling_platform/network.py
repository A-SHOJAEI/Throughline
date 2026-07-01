# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""In-memory graph helpers over the activity network (ADR 0002: traversal lives in code).

- ``detect_cycle`` is a pure DAG check used by both the validated insert path and the property
  tests.
- ``add_relationship`` is the validated write path: it refuses to commit an edge that would
  create a cycle.
- ``load_adjacency`` loads the full project network as an adjacency map (feeds the CPM kernel).
"""
from __future__ import annotations

import uuid
from typing import Hashable, Iterable

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import ScheduleCycleError
from .models import Activity, Relationship
from .models.enums import RelationshipType


def detect_cycle(edges: Iterable[tuple[Hashable, Hashable]]) -> bool:
    """Return True iff the directed edge set contains a cycle."""
    graph = nx.DiGraph()
    graph.add_edges_from(edges)
    return not nx.is_directed_acyclic_graph(graph)


def add_relationship(
    session: Session,
    predecessor: Activity,
    successor: Activity,
    type: RelationshipType,
    lag_days: int,
    calendar=None,
) -> Relationship:
    """Create a precedence relationship, rejecting it if it would introduce a cycle."""
    project_id = predecessor.project_id
    existing = session.execute(
        select(Relationship.predecessor_id, Relationship.successor_id)
        .join(Activity, Relationship.predecessor_id == Activity.id)
        .where(Activity.project_id == project_id)
    ).all()
    edges = [(p, s) for p, s in existing]
    edges.append((predecessor.id, successor.id))
    if detect_cycle(edges):
        raise ScheduleCycleError(
            f"relationship {predecessor.source_code} -> {successor.source_code} would create a cycle"
        )
    rel = Relationship(
        predecessor=predecessor,
        successor=successor,
        type=type,
        lag_days=lag_days,
        calendar=calendar,
    )
    session.add(rel)
    session.flush()
    return rel


def load_adjacency(session: Session, project_id: uuid.UUID) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Load the full successor adjacency for a project: {activity_id: [successor_id, ...]}.

    Every activity is a key (isolated activities map to an empty list), so ``len(result)`` equals
    the project's activity count. Uses two Core queries (no ORM hydration) for speed.
    """
    activity_ids = (
        session.execute(select(Activity.id).where(Activity.project_id == project_id))
        .scalars()
        .all()
    )
    adjacency: dict[uuid.UUID, list[uuid.UUID]] = {aid: [] for aid in activity_ids}
    edges = session.execute(
        select(Relationship.predecessor_id, Relationship.successor_id)
        .join(Activity, Relationship.predecessor_id == Activity.id)
        .where(Activity.project_id == project_id)
    ).all()
    for predecessor_id, successor_id in edges:
        adjacency.setdefault(predecessor_id, []).append(successor_id)
    return adjacency
