# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3 (2D HBD): the image-segmentation dataset pipeline wraps `loaders.load_hbd` + `loaders.rasterize`
into a torch `Dataset` over the NATIVE HBD element classes (Wall/Window/Door/Ceiling/Column/Beam/Floor/Roof
+ background). Tests are CPU-only, deterministic, and run against tiny VIA fixtures written to tmp (the GPU
box validates against the full HBD on T7). RED until `capture_ml.datasets2d` exists.
"""
from __future__ import annotations

import json
import pathlib

import pytest

pytest.importorskip("torch")
pytest.importorskip("PIL")

import numpy as np
import torch
from PIL import Image

from scheduling_platform.capture_ml import datasets2d


def _write(path: pathlib.Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _img(path: pathlib.Path, w=40, h=30):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.zeros((h, w, 3), dtype=np.uint8)).save(path)


def _via_building(root: pathlib.Path, *, facade, split, filename, regions, w=40, h=30):
    """Write one VIA-json + its image under <root>/<facade>/<split>/."""
    key = f"{filename}{w * h}"
    via = {key: {"filename": filename, "size": w * h, "regions": regions}}
    _write(root / facade / split / "ann.json", json.dumps(via))
    _img(root / facade / split / filename, w, h)


def _poly(cls, xs, ys):
    return {"shape_attributes": {"name": "polygon", "all_points_x": xs, "all_points_y": ys},
            "region_attributes": {"ClassName": cls}}


# --------------------------------------------------------------------------- class vocabulary
def test_hbd_classes_are_the_eight_native_elements_plus_background():
    # the runbook's 8 element classes; background is a dedicated id (0) — so NUM_CLASSES == 9.
    assert set(datasets2d.HBD_CLASSES) == {
        "Wall", "Window", "Door", "Ceiling", "Column", "Beam", "Floor", "Roof"}
    assert len(datasets2d.HBD_CLASSES) == 8
    assert datasets2d.NUM_CLASSES == 9
    assert datasets2d.BACKGROUND == 0
    # every native element maps to a foreground id in [1, 8]; ids are contiguous & unique.
    fg = [datasets2d.NATIVE_TO_ID[c] for c in datasets2d.HBD_CLASSES]
    assert sorted(fg) == list(range(1, 9))
    # Window and Door are the priority classes — they must be present as distinct foreground ids.
    assert datasets2d.NATIVE_TO_ID["Window"] != datasets2d.BACKGROUND
    assert datasets2d.NATIVE_TO_ID["Door"] != datasets2d.BACKGROUND
    assert datasets2d.NATIVE_TO_ID["Window"] != datasets2d.NATIVE_TO_ID["Door"]


def test_class_names_includes_background_first_in_order():
    # CLASS_NAMES is the ordered list written into metrics.json["classes"] (index == mask label).
    assert datasets2d.CLASS_NAMES[0] == "background"
    assert len(datasets2d.CLASS_NAMES) == datasets2d.NUM_CLASSES
    for c in datasets2d.HBD_CLASSES:
        assert datasets2d.CLASS_NAMES[datasets2d.NATIVE_TO_ID[c]] == c


def test_nontarget_native_classes_fold_into_background():
    # Opening / CurtainWall / Lift are NOT in the runbook's 8 — they must map to background, never crash.
    for extra in ("Opening", "CurtainWall", "Lift", "SomethingUnknown"):
        assert datasets2d.NATIVE_TO_ID.get(extra, datasets2d.BACKGROUND) == datasets2d.BACKGROUND


# --------------------------------------------------------------------------- split assembly (no leakage)
def test_load_split_iterates_all_buildings_and_respects_split_folders(tmp_path):
    # two buildings; each has an Exterior/train and Interior/train entry -> 2 records per building.
    for b in ("01_A", "02_B"):
        _via_building(tmp_path / b, facade="Exterior", split="train", filename="ex.JPG",
                      regions=[_poly("Wall", [0, 10, 10, 0], [0, 0, 10, 10])])
        _via_building(tmp_path / b, facade="Interior", split="train", filename="in.JPG",
                      regions=[_poly("Window", [2, 6, 6, 2], [2, 2, 6, 6])])
        # a test-split entry that must NOT appear when split="train"
        _via_building(tmp_path / b, facade="Exterior", split="test", filename="te.JPG",
                      regions=[_poly("Door", [1, 4, 4, 1], [1, 1, 4, 4])])
    recs = datasets2d.load_hbd_split(tmp_path, split="train")
    assert len(recs) == 4                                   # 2 buildings x (ex+in), test excluded
    imgs = [pathlib.Path(r["image"]).name for r in recs]
    assert "te.JPG" not in imgs and imgs.count("ex.JPG") == 2 and imgs.count("in.JPG") == 2


def test_split_sets_are_disjoint_by_image(tmp_path):
    b = tmp_path / "27_Main"
    _via_building(b, facade="Exterior", split="train", filename="tr.JPG",
                  regions=[_poly("Wall", [0, 9, 9], [0, 0, 9])])
    _via_building(b, facade="Exterior", split="val", filename="va.JPG",
                  regions=[_poly("Wall", [0, 9, 9], [0, 0, 9])])
    _via_building(b, facade="Exterior", split="test", filename="ts.JPG",
                  regions=[_poly("Wall", [0, 9, 9], [0, 0, 9])])
    tr = {r["image"] for r in datasets2d.load_hbd_split(tmp_path, split="train")}
    va = {r["image"] for r in datasets2d.load_hbd_split(tmp_path, split="val")}
    ts = {r["image"] for r in datasets2d.load_hbd_split(tmp_path, split="test")}
    assert tr and va and ts
    assert tr.isdisjoint(va) and tr.isdisjoint(ts) and va.isdisjoint(ts)   # no leakage across splits


# --------------------------------------------------------------------------- the torch Dataset
def _one_building(tmp_path):
    b = tmp_path / "27_Main"
    _via_building(b, facade="Exterior", split="train", filename="a.JPG",
                  regions=[_poly("Wall", [0, 20, 20, 0], [0, 0, 15, 15]),
                           _poly("Window", [5, 12, 12, 5], [3, 3, 9, 9]),
                           _poly("Door", [22, 30, 30, 22], [3, 3, 12, 12])])
    return datasets2d.load_hbd_split(tmp_path, split="train")


def test_dataset_yields_normalized_image_and_long_mask(tmp_path):
    recs = _one_building(tmp_path)
    ds = datasets2d.HBDSegDataset(recs, image_size=64, train=False, seed=0)
    assert len(ds) == len(recs) == 1
    img, mask = ds[0]
    assert img.shape == (3, 64, 64) and img.dtype == torch.float32
    assert mask.shape == (64, 64) and mask.dtype == torch.long
    assert torch.isfinite(img).all()
    # ImageNet-normalized: a black input image is normalized to (0-mean)/std, NOT raw zeros.
    assert not torch.allclose(img, torch.zeros_like(img))


def test_mask_labels_are_in_range_and_contain_foreground(tmp_path):
    recs = _one_building(tmp_path)
    ds = datasets2d.HBDSegDataset(recs, image_size=64, train=False, seed=0)
    _, mask = ds[0]
    assert int(mask.min()) >= 0 and int(mask.max()) < datasets2d.NUM_CLASSES
    present = set(mask.unique().tolist())
    # the three drawn polygons (Wall/Window/Door) must be rasterized into the mask.
    assert datasets2d.BACKGROUND in present                 # the un-painted region is background
    assert datasets2d.NATIVE_TO_ID["Wall"] in present
    assert datasets2d.NATIVE_TO_ID["Window"] in present
    assert datasets2d.NATIVE_TO_ID["Door"] in present


def test_dataset_eval_is_deterministic(tmp_path):
    recs = _one_building(tmp_path)
    a = datasets2d.HBDSegDataset(recs, image_size=48, train=False, seed=7)[0]
    b = datasets2d.HBDSegDataset(recs, image_size=48, train=False, seed=7)[0]
    assert torch.equal(a[0], b[0]) and torch.equal(a[1], b[1])


def test_dataset_train_is_deterministic_per_seed(tmp_path):
    recs = _one_building(tmp_path)
    a = datasets2d.HBDSegDataset(recs, image_size=48, train=True, seed=3)[0]
    b = datasets2d.HBDSegDataset(recs, image_size=48, train=True, seed=3)[0]
    assert torch.equal(a[0], b[0]) and torch.equal(a[1], b[1])   # same seed -> identical sample


def test_image_and_mask_resized_consistently(tmp_path):
    # non-square source image must come out at image_size x image_size for both image and mask.
    b = tmp_path / "27_Main"
    _via_building(b, facade="Exterior", split="train", filename="r.JPG",
                  regions=[_poly("Wall", [0, 30, 30, 0], [0, 0, 20, 20])], w=80, h=50)
    recs = datasets2d.load_hbd_split(tmp_path, split="train")
    img, mask = datasets2d.HBDSegDataset(recs, image_size=32, train=False, seed=0)[0]
    assert img.shape[1:] == (32, 32) and mask.shape == (32, 32)
    # nearest-neighbour mask resize keeps labels integral & in-range (no interpolation artifacts).
    assert set(mask.unique().tolist()) <= set(range(datasets2d.NUM_CLASSES))
