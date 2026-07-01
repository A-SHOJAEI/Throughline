"""G5 detection-seam bridge: a trained 3D segmenter's per-element predictions plug into the engine's
pluggable semantic-classifier hook `capture.detect(..., classifier=...)` (ADR 0004) WITHOUT pulling a
CV/torch stack into the engine. The bridge maps S3DIS class names into the IFC vocab (reusing
loaders.LABEL_MAPS) and yields a `(bim_guid, ifc_class, coverage) -> bool` confirmer. Live PTv3 inference
runs on the Pointcept worker; here the seam is tested with precomputed predictions (no torch needed)."""
from __future__ import annotations

import numpy as np
import pytest

from scheduling_platform.capture_ml import detect_bridge


def test_build_classifier_confirms_match_and_rejects_mismatch():
    clf = detect_bridge.build_classifier({"W1": "IfcWall", "C1": "IfcColumn"})
    assert clf(bim_guid="W1", ifc_class="IfcWall", coverage=0.9) is True       # predicted == declared
    assert clf(bim_guid="C1", ifc_class="IfcWall", coverage=0.9) is False      # predicted column != wall
    assert clf(bim_guid="ghost", ifc_class="IfcWall", coverage=0.9) is False   # no prediction -> reject
    assert clf(bim_guid="W1", ifc_class=None, coverage=0.9) is False           # no declared class -> reject


def test_s3dis_predictions_map_to_ifc_vocab():
    # reuses loaders.LABEL_MAPS["s3dis"]: wall->IfcWall, floor/ceiling->IfcSlab, column->IfcColumn,
    # and (Phase-1 extended vocab) door->IfcDoor, window->IfcWindow.
    ifc = detect_bridge.s3dis_predictions_to_ifc(
        {"W1": "wall", "F1": "floor", "Ce": "ceiling", "C1": "column", "D1": "door", "Wn": "window"})
    assert ifc == {"W1": "IfcWall", "F1": "IfcSlab", "Ce": "IfcSlab", "C1": "IfcColumn",
                   "D1": "IfcDoor", "Wn": "IfcWindow"}


def test_rohbau3d_predictions_map_to_ifc_vocab():
    # the richest construction vocab (capture3d-rohbau-v1): window/door/stair/column get their own IFC
    # class; cutouts + rough openings -> IfcOpeningElement; facade -> IfcCurtainWall; TGA services ->
    # proxy; background -> other. Uses loaders.LABEL_MAPS["rohbau3d"].
    ifc = detect_bridge.rohbau3d_predictions_to_ifc({
        "Wn": "Window", "Dr": "Door Rough Opening", "El": "Elevator Doors", "St": "Staircase",
        "Co": "Column", "Be": "Beam", "Fa": "Facade Element", "Tg": "TGA", "Wc": "Wall Cutout",
        "Pa": "Parapet", "Bg": "None"})
    assert ifc == {"Wn": "IfcWindow", "Dr": "IfcOpeningElement", "El": "IfcDoor", "St": "IfcStair",
                   "Co": "IfcColumn", "Be": "IfcBeam", "Fa": "IfcCurtainWall",
                   "Tg": "IfcBuildingElementProxy", "Wc": "IfcOpeningElement", "Pa": "IfcRailing",
                   "Bg": "other"}


def test_slabim_predictions_map_to_ifc_vocab():
    # capture3d-slabim-v1: the scan<->BIM 4-class confirmer (door/column are the bulletproof beat). Uses
    # loaders.LABEL_MAPS["slabim"].
    ifc = detect_bridge.slabim_predictions_to_ifc(
        {"W1": "walls", "C1": "columns", "F1": "floors", "D1": "doors", "X": "clutter"})
    assert ifc == {"W1": "IfcWall", "C1": "IfcColumn", "F1": "IfcSlab", "D1": "IfcDoor", "X": "other"}


def test_seam_integrates_with_capture_detect():
    capture = pytest.importorskip("scheduling_platform.capture")
    g = np.mgrid[0:1:0.05, 0:1:0.05].reshape(2, -1).T            # a dense 1m x 1m wall plane
    el = np.c_[g, np.zeros(len(g))]
    clf = detect_bridge.build_classifier({"W1": "IfcWall"})       # model predicts W1 is a wall
    good = capture.detect(bim_guid="W1", element_pts=el, scene_pts=el, ifc_class="IfcWall",
                          tau=0.03, theta=0.5, classifier=clf)     # fully covered + class confirmed
    assert good.detected is True and good.state == capture.VISIBLE_INSTALLED
    bad = capture.detect(bim_guid="W1", element_pts=el, scene_pts=el, ifc_class="IfcColumn",
                         tau=0.03, theta=0.5, classifier=clf)      # geometry ok but class rejected
    assert bad.detected is False and bad.quality == 0.0
