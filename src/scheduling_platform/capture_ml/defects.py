# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Canonical structural-defect taxonomy for the capture lane — the union of defect TYPES the defect-seg
models (capture2d-defect-s2ds-v1, capture2d-defect-dacl10k-v1) predict, normalized to one set.

A defect is a QUALITY signal *on* an installed element, distinct from the element vocabulary
(`labels.CLASS_VOCAB`, which says *what* the element is). A model-native class that carries no defect
meaning — background, a survey marker, a drainage feature, a structural element — maps to ``None`` (no
defect). This keeps the engine free of any CV stack (ADR 0004): the defect-seg models run on the
Pointcept/torch worker and only their normalized per-element output crosses into `capture.detect`.
"""
from __future__ import annotations

# Canonical defect types (the severity-bearing signal fed to capture.detect(defect_class=...)).
DEFECT_VOCAB = (
    "crack",          # linear fracture (incl. alligator/map cracking)
    "spalling",       # surface concrete loss / delamination
    "corrosion",      # rust staining / reinforcement corrosion
    "efflorescence",  # salt deposit (moisture-transport indicator)
    "exposed_rebar",  # reinforcement no longer covered by concrete
    "cavity",         # void / rockpocket / hollow area
    "vegetation",     # biological growth on the surface
    "other_defect",   # a flagged anomaly outside the above (weathering, wet-spot, ...)
)

# Model-native defect name -> canonical DEFECT_VOCAB type. A native class ABSENT from a dataset's map is
# NOT a defect (-> None): background, control points, drainage, joints, intact structural classes, etc.
DEFECT_MAPS: dict[str, dict[str, str]] = {
    # S2DS — structural defects dataset (capture2d-defect-s2ds-v1). Native defect classes:
    "s2ds": {
        "crack": "crack",
        "spalling": "spalling",
        "corrosion": "corrosion",
        "efflorescence": "efflorescence",
        "vegetation": "vegetation",
        # background / control_point are not defects -> absent -> None
    },
    # dacl10k — bridge-inspection multi-label dataset (capture2d-defect-dacl10k-v1). Native defect classes:
    "dacl10k": {
        "Crack": "crack",
        "ACrack": "crack",            # alligator (map) cracking
        "Spalling": "spalling",
        "Rust": "corrosion",
        "Efflorescence": "efflorescence",
        "ExposedRebars": "exposed_rebar",
        "Cavity": "cavity",
        "Rockpocket": "cavity",
        "Hollowareas": "cavity",
        "Weathering": "other_defect",
        "Wetspot": "other_defect",
        "Restformwork": "other_defect",
        # Bearing / Drainage / Joint / Protective-equipment / Expansion-joint etc. are inspection FEATURES,
        # not defects -> absent -> None
    },
}


def to_canonical(dataset: str, native_class: str) -> str | None:
    """Map a model-native defect class to its canonical `DEFECT_VOCAB` type, or ``None`` when the class is
    not a defect (background, survey marker, drainage/joint feature, intact element, or an unknown dataset).
    """
    return DEFECT_MAPS.get(dataset, {}).get(native_class)
