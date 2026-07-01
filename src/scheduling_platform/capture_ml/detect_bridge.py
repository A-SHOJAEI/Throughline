# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Detection-seam bridge (G5): plug a trained 3D segmenter's per-element predictions into the engine's
pluggable semantic-classifier hook `capture.detect(..., classifier=...)` (ADR 0004) WITHOUT importing a
CV/torch stack into the engine.

Live PTv3 inference runs on the Pointcept worker (a separate env with spconv/pointops/flash-attn); it emits a
`{bim_guid -> predicted class}` map (majority class over each element's points). This module turns that map
into the `(bim_guid, ifc_class, coverage) -> bool` semantic confirmer the engine expects, keeping the engine
dependency-light. S3DIS class names are folded into the IFC `CLASS_VOCAB` by reusing the SAME mapping the
training loaders use (`loaders.LABEL_MAPS["s3dis"]`), so inference and training share one vocabulary.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Callable

from . import loaders


def s3dis_predictions_to_ifc(per_element_s3dis_class: Mapping[str, str]) -> dict[str, str]:
    """Map per-element S3DIS class names -> IFC `CLASS_VOCAB` strings via `loaders.LABEL_MAPS["s3dis"]`
    (the exact mapping training used; anything unmapped -> "other"). With the Phase-1 extended vocab,
    window/door/stairs now map to IfcWindow/IfcDoor/IfcStair (confirmed against the BIM, no longer "other")."""
    m = loaders.LABEL_MAPS["s3dis"]
    return {guid: m.get(cls, "other") for guid, cls in per_element_s3dis_class.items()}


def rohbau3d_predictions_to_ifc(per_element_rohbau_class: Mapping[str, str]) -> dict[str, str]:
    """Map per-element Rohbau3D class names -> IFC `CLASS_VOCAB` strings via `loaders.LABEL_MAPS["rohbau3d"]`
    (capture3d-rohbau-v1's 18-class shell-construction vocab; anything unmapped -> "other"). Windows,
    doors (incl. elevator doors), stairs, columns and beams get their own IFC class; wall/window/ceiling
    cutouts and door rough-openings fold to IfcOpeningElement (the void, tracked distinctly from the
    installed element); facade panels -> IfcCurtainWall; building services (TGA) -> proxy."""
    m = loaders.LABEL_MAPS["rohbau3d"]
    return {guid: m.get(cls, "other") for guid, cls in per_element_rohbau_class.items()}


def slabim_predictions_to_ifc(per_element_slabim_class: Mapping[str, str]) -> dict[str, str]:
    """Map per-element SLABIM class names -> IFC `CLASS_VOCAB` via `loaders.LABEL_MAPS["slabim"]`
    (capture3d-slabim-v1's 4-class scan<->BIM vocab: walls->IfcWall, columns->IfcColumn, floors->IfcSlab,
    doors->IfcDoor; anything unmapped -> "other"). The door/column confirmation is this model's bulletproof
    strength vs the prior method (see the model card)."""
    m = loaders.LABEL_MAPS["slabim"]
    return {guid: m.get(cls, "other") for guid, cls in per_element_slabim_class.items()}


def build_classifier(predictions: Mapping[str, str], *, default: bool = False) -> Callable[..., bool]:
    """Build a semantic-confirmation callable for `capture.detect(..., classifier=...)`.

    `predictions` maps a BIM element GUID -> the model's predicted **IFC** class for that element (e.g. from
    the Pointcept PTv3 worker via majority-vote over the element's points + `s3dis_predictions_to_ifc`). The
    returned callable matches the engine hook signature `(bim_guid, ifc_class, coverage) -> bool` and confirms
    (True) iff the prediction for `bim_guid` equals the BIM-declared `ifc_class`. Elements with no prediction,
    or no declared class, return `default` (conservatively False — never confirm without evidence)."""
    preds = dict(predictions)

    def classify(*, bim_guid: str, ifc_class: str | None = None, coverage: float = 0.0, **_) -> bool:
        pred = preds.get(bim_guid)
        if pred is None or ifc_class is None:
            return default
        return pred == ifc_class

    return classify
