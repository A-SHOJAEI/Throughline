"""Property (Hypothesis): a generated canonical network survives export -> re-import.

For any small valid network, the exported-then-reimported graph is isomorphic to the original on
source codes and precedence logic. Marked slow (each example does a real PMXML round-trip via the
JVM). RED until scheduling_platform.importer is implemented.
"""
from __future__ import annotations

import datetime as dt
import os
import tempfile

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _factory import build_project
from canonical_sig import relation_tuples, source_codes
from scheduling_platform import importer
from scheduling_platform.models import RelationshipType

pytestmark = [pytest.mark.property, pytest.mark.slow]

_TYPES = list(RelationshipType)


@st.composite
def networks(draw):
    n = draw(st.integers(min_value=2, max_value=8))
    activities = [
        {
            "code": f"T{i:03d}",
            "dur": draw(st.integers(min_value=1, max_value=5)),
            "start": dt.datetime(2026, 1, 1, 8, 0),
            "finish": dt.datetime(2026, 1, 2, 17, 0),
        }
        for i in range(n)
    ]
    rels = []
    for u in range(n):  # only low->high edges => acyclic
        for v in range(u + 1, n):
            if draw(st.booleans()):
                rels.append((u, v, draw(st.sampled_from(_TYPES)), draw(st.integers(0, 5))))
    return activities, rels


@settings(max_examples=6, deadline=None)
@given(networks())
def test_generated_network_roundtrips(data):
    activities, rels = data
    project = build_project("generated", activities, rels)
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        importer.export_schedule(project, "pmxml", path)
        reimported = importer.import_schedule(path)
        assert source_codes(reimported) == source_codes(project)
        assert relation_tuples(reimported) == relation_tuples(project)
    finally:
        os.remove(path)
