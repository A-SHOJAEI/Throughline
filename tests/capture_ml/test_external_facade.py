# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 external facade datasets (CMP Facade) for Window/Door CO-TRAINING / PRETRAINING ONLY — the HBD
`test` split stays clean. The loader maps CMP's 12 PNG-encoded classes into the NATIVE HBD element names
(window->Window, door->Door, facade->Wall; the rest -> background), so the v2 image dataset can consume
external facade images under the SAME label space. CPU-fast, tiny fixtures. RED until the loader exists.
"""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PIL")

from PIL import Image

from scheduling_platform.capture_ml import external_facade


def _cmp_pair(root, name, label_grid):
    """Write a CMP-style (jpg image, png label) pair. `label_grid` is an HxW int array of CMP class ids."""
    root.mkdir(parents=True, exist_ok=True)
    h, w = label_grid.shape
    Image.fromarray(np.zeros((h, w, 3), dtype=np.uint8)).save(root / f"{name}.jpg")
    Image.fromarray(label_grid.astype(np.uint8), mode="L").save(root / f"{name}.png")


def test_cmp_maps_window_door_facade_to_native_hbd(tmp_path):
    # CMP ids: 2=facade -> Wall, 3=window -> Window, 4=door -> Door; 1=background & others -> background.
    grid = np.array([[1, 2, 2, 2],
                     [2, 3, 3, 2],
                     [2, 3, 3, 2],
                     [2, 4, 4, 2]], dtype=np.uint8)
    _cmp_pair(tmp_path / "base", "cmp_b0001", grid)
    records = external_facade.load_cmp_facade(tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["image"].endswith("cmp_b0001.jpg")
    assert rec["label_png"].endswith("cmp_b0001.png")
    # the record exposes a native-HBD-id mask getter (background 0, Wall/Window/Door foreground ids).
    mask = external_facade.cmp_native_mask(rec)
    from scheduling_platform.capture_ml import datasets2d as D
    present = set(np.unique(mask).tolist())
    assert D.NATIVE_TO_ID["Wall"] in present
    assert D.NATIVE_TO_ID["Window"] in present
    assert D.NATIVE_TO_ID["Door"] in present
    assert D.BACKGROUND in present              # the CMP background pixel stays background
    assert present <= set(range(D.NUM_CLASSES))  # only valid HBD ids


def test_cmp_ignores_non_aligned_classes_as_background(tmp_path):
    # CMP cornice(5)/sill(6)/balcony(7)/blind(8) have no HBD element -> must fold to background (0).
    grid = np.array([[5, 6], [7, 8]], dtype=np.uint8)
    _cmp_pair(tmp_path / "extended", "cmp_x0002", grid)
    rec = external_facade.load_cmp_facade(tmp_path)[0]
    mask = external_facade.cmp_native_mask(rec)
    assert set(np.unique(mask).tolist()) == {0}   # all background — no spurious foreground


def test_cmp_scans_both_base_and_extended(tmp_path):
    g = np.array([[2, 3], [2, 4]], dtype=np.uint8)
    _cmp_pair(tmp_path / "base", "cmp_b0001", g)
    _cmp_pair(tmp_path / "extended", "cmp_x0001", g)
    records = external_facade.load_cmp_facade(tmp_path)
    assert len(records) == 2                       # both subfolders scanned


def test_cmp_skips_image_without_label(tmp_path):
    # an image with no matching .png label must be skipped (not crash).
    (tmp_path / "base").mkdir(parents=True)
    Image.fromarray(np.zeros((4, 4, 3), dtype=np.uint8)).save(tmp_path / "base" / "orphan.jpg")
    assert external_facade.load_cmp_facade(tmp_path) == []
