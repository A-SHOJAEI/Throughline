"""Helpers that summarize a canonical Project graph for import / round-trip assertions.

They operate on in-memory canonical objects only (no application import), so importing this module
never depends on the not-yet-built importer.
"""
from __future__ import annotations


def source_codes(project):
    return {a.source_code for a in project.activities}


def relation_tuples(project):
    """{(predecessor_code, successor_code, type, lag_days)} — the precedence logic."""
    return {
        (r.predecessor.source_code, r.successor.source_code, r.type.value, r.lag_days)
        for r in project.relationships
    }


def date_map(project):
    return {a.source_code: (a.planned_start, a.planned_finish) for a in project.activities}


def _nonworking_exceptions(calendar):
    return frozenset(e["date"] for e in (calendar.exceptions or []) if e.get("working") is False)


def calendar_signatures(project):
    """{calendar_name: (workweek_mask tuple, frozenset of non-working exception dates)}."""
    return {c.name: (tuple(c.workweek_mask), _nonworking_exceptions(c)) for c in project.calendars}


def _wbs_depth(node):
    depth = 0
    cur = node
    while cur is not None and cur.parent is not None:
        depth += 1
        cur = cur.parent
    return depth


def wbs_structure(project):
    """Structural WBS signature: (node count, max depth, sorted per-activity WBS depth multiset).

    Structural rather than exact-code because PMXML re-derives WBS code strings on export; exact
    WBS codes are asserted in the golden test on the original import.
    """
    node_count = len(project.wbs_nodes)
    max_depth = max((_wbs_depth(n) for n in project.wbs_nodes), default=0)
    activity_depths = tuple(
        sorted(_wbs_depth(a.wbs) if a.wbs is not None else -1 for a in project.activities)
    )
    return (node_count, max_depth, activity_depths)
