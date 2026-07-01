# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""CLASS_VOCAB contract: the unified IFC target vocabulary the detect-bridge confirms against.

Phase-1 extends the vocab from the original 9-class synthetic-baseline space to the full
construction set (Window/Door/Stair/Railing/Roof/Covering/CurtainWall/OpeningElement) so the
real-data models (S3DIS/HBD/SLABIM/Rohbau3D) can confirm windows, doors, stairs, etc. — which the
9-class vocab folded into `other`.

CRITICAL backward-compat invariant: the original ids 0..8 are FROZEN. `capture3d-synth-v1` is a
9-class model whose output head decodes through these exact ids; reordering them would silently
mislabel its predictions. New classes are therefore APPENDED after `other`, never inserted.
"""
from __future__ import annotations

from scheduling_platform.capture_ml import labels


# The original 9-class synthetic-baseline space — these ids must never move (capture3d-synth-v1).
FROZEN_BASELINE_9 = (
    "IfcWall", "IfcSlab", "IfcBeam", "IfcColumn", "IfcFooting", "IfcMember",
    "IfcPipeSegment", "IfcBuildingElementProxy", "other",
)


def test_baseline_9class_ids_are_frozen():
    """ids 0..8 are exactly the original synthetic-baseline vocabulary, in order."""
    for i, cls in enumerate(FROZEN_BASELINE_9):
        assert labels.CLASS_VOCAB[i] == cls, f"id {i} moved: {labels.CLASS_VOCAB[i]} != {cls}"
        assert labels.encode(cls) == i
    assert labels.OTHER == 8, "the synthetic 9-class head decodes id 8 -> 'other'; it must not move"


def test_extended_construction_classes_present():
    """the extended set the real-data models predict (Window/Door/Stair/... ) is in the vocab."""
    for cls in ("IfcWindow", "IfcDoor", "IfcStair", "IfcRailing", "IfcRoof",
                "IfcCovering", "IfcCurtainWall", "IfcOpeningElement"):
        assert cls in labels.CLASS_VOCAB, f"{cls} missing from the extended construction vocab"
        # appended after the frozen baseline (id >= 9), never inserted into 0..8
        assert labels.encode(cls) >= len(FROZEN_BASELINE_9)


def test_encode_decode_roundtrip_and_other_fallback():
    for i, cls in enumerate(labels.CLASS_VOCAB):
        assert labels.encode(cls) == i and labels.decode(i) == cls
    assert labels.encode("IfcNonsenseClass") == labels.OTHER   # unknown -> other (never raises)


def test_vocab_has_no_duplicates():
    assert len(labels.CLASS_VOCAB) == len(set(labels.CLASS_VOCAB))
