# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Defect-seam bridge (Phase 4): plug a trained 2D defect-segmenter's per-element output into the engine's
semantic-defect signal `capture.detect(..., defect_severity=, defect_class=)` (ADR 0004) WITHOUT importing a
CV/torch stack into the engine.

The defect-seg models (capture2d-defect-s2ds-v1, -dacl10k-v1) run on the perception worker (DINOv3 + a seg
head, a separate env). Per BIM element they emit `(native_defect_class, covered_fraction)` — the dominant
defect on that element's visible surface and the fraction of the surface it covers. `build_defect_signals`
normalizes the native class to the canonical `defects.DEFECT_VOCAB` and uses the covered fraction as a
severity ∈ [0,1], dropping non-defect classes and sub-`min_area` noise so the engine receives only real,
quantified defect signals — mirroring how `detect_bridge` feeds the semantic-class confirmation.
"""
from __future__ import annotations

from collections.abc import Mapping

from . import defects


def build_defect_signals(per_element: Mapping[str, tuple], *, dataset: str = "s2ds",
                         dataset_for: Mapping[str, str] | None = None,
                         min_area: float = 0.0) -> dict[str, dict]:
    """Turn a defect model's per-element output into a per-element defect signal for `capture.detect`.

    `per_element` maps ``bim_guid -> (native_defect_class, covered_fraction)``. Returns
    ``{bim_guid -> {"defect_class": <canonical>, "severity": <fraction clamped to [0,1]>}}`` for every
    element carrying a *real* defect that covers at least `min_area` of its surface. `dataset` names the
    source model whose native vocabulary applies; `dataset_for` overrides it per element, so predictions
    from different defect models (S2DS vs dacl10k) can be merged in one call. Elements whose native class
    is not a defect (`defects.to_canonical` -> None) or whose coverage is below `min_area` are omitted —
    no defect signal, so `capture.detect` keeps their full earned credit.
    """
    overrides = dataset_for or {}
    signals: dict[str, dict] = {}
    for guid, (native, fraction) in per_element.items():
        canonical = defects.to_canonical(overrides.get(guid, dataset), native)
        if canonical is None:
            continue                                       # not a defect class -> no signal
        severity = max(0.0, min(1.0, float(fraction)))     # covered fraction -> severity, clamped to [0,1]
        if severity < min_area:
            continue                                       # below the area floor -> noise, no signal
        signals[guid] = {"defect_class": canonical, "severity": severity}
    return signals
