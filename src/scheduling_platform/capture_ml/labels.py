# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The unified target class vocabulary for the capture segmenters — the construction-relevant IFC
classes the detect-bridge confirms against, plus an `other` bucket. Deterministic int ids.

ids 0..8 are the original synthetic-baseline 9-class space and are FROZEN (capture3d-synth-v1 decodes
its output head through these exact ids). The extended construction classes (Window/Door/Stair/...)
were APPENDED after `other` when the real-data models gained them — never inserted — so existing
pinned models stay correct."""
from __future__ import annotations

CLASS_VOCAB = (
    # ids 0..8 — FROZEN original synthetic-baseline 9-class space (do not reorder/insert).
    "IfcWall", "IfcSlab", "IfcBeam", "IfcColumn", "IfcFooting", "IfcMember",
    "IfcPipeSegment", "IfcBuildingElementProxy", "other",
    # ids 9+ — extended construction set (S3DIS / HBD / SLABIM / Rohbau3D real-data models).
    "IfcWindow", "IfcDoor", "IfcStair", "IfcRailing", "IfcRoof", "IfcCovering",
    "IfcCurtainWall", "IfcOpeningElement",
)
_INDEX = {c: i for i, c in enumerate(CLASS_VOCAB)}
OTHER = _INDEX["other"]


def encode(ifc_class: str) -> int:
    """IFC class string → class id; any class outside the vocabulary maps to `other`."""
    return _INDEX.get(ifc_class, OTHER)


def decode(idx: int) -> str:
    return CLASS_VOCAB[idx]
