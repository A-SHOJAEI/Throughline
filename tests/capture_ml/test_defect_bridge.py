# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Defect-segmentation models (capture2d-defect-s2ds-v1, -dacl10k-v1) report a per-element defect class +
the surface fraction it covers. The defect_bridge maps the model-native defect names to a canonical defect
taxonomy and turns the covered fraction into a severity for `capture.detect(defect_severity=, defect_class=)`
— keeping the engine CV-stack-free (ADR 0004). Pure-Python (no torch/open3d)."""
from __future__ import annotations

from scheduling_platform.capture_ml import defect_bridge, defects


def test_canonical_defect_taxonomy_normalizes_model_natives():
    assert defects.to_canonical("s2ds", "crack") == "crack"
    assert defects.to_canonical("s2ds", "background") is None            # a non-defect class -> None
    assert defects.to_canonical("s2ds", "control_point") is None         # survey marker, not a defect
    assert defects.to_canonical("dacl10k", "Rust") == "corrosion"        # native naming normalized
    assert defects.to_canonical("dacl10k", "ACrack") == "crack"          # alligator crack -> crack
    assert defects.to_canonical("dacl10k", "ExposedRebars") == "exposed_rebar"
    for c in ("crack", "spalling", "corrosion", "efflorescence", "exposed_rebar"):
        assert c in defects.DEFECT_VOCAB


def test_build_defect_signals_severity_and_filtering():
    # {guid -> (native_defect, covered_fraction)} -> per-element {defect_class, severity}; non-defects dropped.
    sig = defect_bridge.build_defect_signals(
        {"W1": ("crack", 0.3), "C1": ("spalling", 0.8), "F1": ("background", 0.0),
         "S1": ("Rust", 0.5)}, dataset_for={"S1": "dacl10k"}, dataset="s2ds")
    assert sig["W1"] == {"defect_class": "crack", "severity": 0.3}
    assert sig["C1"] == {"defect_class": "spalling", "severity": 0.8}
    assert sig["S1"] == {"defect_class": "corrosion", "severity": 0.5}   # per-element dataset override
    assert "F1" not in sig                                               # background = no defect -> omitted


def test_severity_is_clamped_and_min_area_filters_noise():
    sig = defect_bridge.build_defect_signals(
        {"A": ("crack", 1.5), "B": ("crack", 0.5), "C": ("spalling", 0.01)},
        dataset="s2ds", min_area=0.05)
    assert sig["A"]["severity"] == 1.0       # covered-fraction clamped to [0,1]
    assert sig["B"]["severity"] == 0.5       # in-range severity passes through
    assert "C" not in sig                    # 0.01 < min_area 0.05 -> noise, no defect signal
