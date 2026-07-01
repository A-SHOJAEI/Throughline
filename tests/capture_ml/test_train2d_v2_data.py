# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 trainer data plumbing: the v2 dataset must (a) optionally read pre-resized CACHED images (the
exfat-I/O speedup) and (b) consume CO-TRAIN external-facade (CMP) records in the SAME native-HBD label
space as the HBD polygon records. CPU-fast, tiny fixtures. RED until the plumbing exists.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("PIL")

from PIL import Image

from scheduling_platform.capture_ml import augment2d, datasets2d, train2d_v2


def _poly(cls, xs, ys):
    return {"shape_attributes": {"name": "polygon", "all_points_x": xs, "all_points_y": ys},
            "region_attributes": {"ClassName": cls}}


def _hbd_record(tmp_path, name="img.JPG", w=80, h=60):
    p = tmp_path / name
    Image.fromarray(np.zeros((h, w, 3), dtype=np.uint8)).save(p)
    return {"image": str(p), "facade": "Exterior", "split": "train",
            "regions": [{"class": "Wall", "class_id": 1, "native": "Wall",
                         "polygon": list(zip([0, 40, 40, 0], [0, 0, 30, 30]))},
                        {"class": "Window", "class_id": 2, "native": "Window",
                         "polygon": list(zip([10, 25, 25, 10], [8, 8, 20, 20]))}]}


def test_v2_dataset_uses_cached_image_when_index_present(tmp_path):
    # a cache index maps the original image path -> a (smaller) pre-resized file; the dataset must read
    # the CACHED pixels, not re-decode the original. We make the cached image visibly different (all 255)
    # so reading it (vs the all-zero original) is detectable after de-normalization.
    rec = _hbd_record(tmp_path)
    cached = tmp_path / "cached.jpg"
    Image.fromarray(np.full((32, 40, 3), 255, dtype=np.uint8)).save(cached)
    index = {rec["image"]: {"cached": str(cached), "orig_w": 80, "orig_h": 60}}
    aug = augment2d.SegAugment(image_size=48, num_classes=datasets2d.NUM_CLASSES, seed=0, train=False)
    ds = train2d_v2._HBDDatasetV2([rec], image_size=48, augment=aug, cache_index=index)
    img, mask = ds[0]
    assert img.shape == (3, 48, 48) and mask.shape == (48, 48)
    # the cached (white) image de-normalizes near the top of the ImageNet range, not the black original.
    assert img.mean() > 0.0
    # the mask still comes from the ORIGINAL-resolution polygons (Wall + Window present).
    present = set(mask.unique().tolist())
    assert datasets2d.NATIVE_TO_ID["Wall"] in present and datasets2d.NATIVE_TO_ID["Window"] in present


def test_v2_dataset_consumes_cmp_records_in_native_label_space(tmp_path):
    # a CMP co-train record (image + png label) must yield a valid (image, mask) in the HBD label space.
    from scheduling_platform.capture_ml import external_facade
    base = tmp_path / "base"
    base.mkdir()
    grid = np.array([[2, 3], [2, 4]], dtype=np.uint8)        # facade/window/door
    Image.fromarray(np.zeros((2, 2, 3), dtype=np.uint8)).save(base / "cmp_b1.jpg")
    Image.fromarray(grid, mode="L").save(base / "cmp_b1.png")
    cmp_recs = external_facade.load_cmp_facade(tmp_path)
    aug = augment2d.SegAugment(image_size=32, num_classes=datasets2d.NUM_CLASSES, seed=0, train=True)
    ds = train2d_v2._HBDDatasetV2(cmp_recs, image_size=32, augment=aug)
    img, mask = ds[0]
    assert img.shape == (3, 32, 32) and mask.shape == (32, 32)
    assert set(mask.unique().tolist()) <= set(range(datasets2d.NUM_CLASSES))
    # Window and Door (the priority classes CMP contributes) appear in the mask.
    present = set(mask.unique().tolist())
    assert datasets2d.NATIVE_TO_ID["Window"] in present and datasets2d.NATIVE_TO_ID["Door"] in present


def test_v2_dataset_mask_raster_cap_matches_uncapped_after_resize(tmp_path):
    # PERF lever: HBD originals are up to 4032x3024, and rasterizing polygons at that size dominates
    # __getitem__ (~360 ms/img). Since the mask is immediately NN-resized to image_size, rasterizing at a
    # capped resolution (then resizing) yields the SAME image_size² label map but ~10x faster. The cap must
    # not change the produced (small) mask vs the uncapped path, and labels must stay integral & in-range.
    rec = _hbd_record(tmp_path, w=400, h=300)
    aug = augment2d.SegAugment(image_size=48, num_classes=datasets2d.NUM_CLASSES, seed=0, train=False)
    ds_full = train2d_v2._HBDDatasetV2([rec], image_size=48, augment=aug)             # uncapped (orig res)
    ds_cap = train2d_v2._HBDDatasetV2([rec], image_size=48, augment=aug, mask_raster_cap=64)
    _, m_full = ds_full[0]
    _, m_cap = ds_cap[0]
    assert m_cap.shape == (48, 48)
    assert set(m_cap.unique().tolist()) <= set(range(datasets2d.NUM_CLASSES))
    # both must surface the same foreground classes (Wall + Window) at the eval resolution.
    assert datasets2d.NATIVE_TO_ID["Wall"] in set(m_full.unique().tolist())
    assert set(m_cap.unique().tolist()) == set(m_full.unique().tolist())
    # the two masks must agree on the vast majority of pixels (a capped rasterization differs only on a
    # few antialiasing-free polygon-edge pixels) — require >= 97% agreement.
    agree = (m_cap == m_full).float().mean().item()
    assert agree >= 0.97, f"capped mask diverges from uncapped: {agree:.3f} agreement"


def test_v2_cotrain_appends_external_records(tmp_path):
    # build_loaders with `cotrain_external` set must ADD the CMP records to the HBD train set (more
    # training data) WITHOUT touching the eval set (held-out HBD test stays clean).
    # minimal HBD on disk
    hbd = tmp_path / "hbd" / "01_A" / "Exterior"
    for split in ("train", "test"):
        d = hbd / split
        d.mkdir(parents=True)
        Image.fromarray(np.zeros((40, 40, 3), dtype=np.uint8)).save(d / f"{split}.JPG")
        via = {f"{split}.JPG1600": {"filename": f"{split}.JPG", "size": 1600,
               "regions": [_poly("Wall", [0, 30, 30, 0], [0, 0, 30, 30])]}}
        (d / "ann.json").write_text(json.dumps(via))
    # minimal CMP
    cmp = tmp_path / "cmp" / "base"
    cmp.mkdir(parents=True)
    Image.fromarray(np.zeros((8, 8, 3), dtype=np.uint8)).save(cmp / "cmp_b1.jpg")
    Image.fromarray(np.full((8, 8), 3, dtype=np.uint8), mode="L").save(cmp / "cmp_b1.png")

    cfg = dict(hbd_root=str(tmp_path / "hbd"), image_size=32, batch=2, num_workers=0,
               eval_split="test", cotrain_external=str(tmp_path / "cmp"))
    tl, el, n_train, n_eval, train_recs, hbd_train_n = train2d_v2._build_loaders(cfg, seed=0)
    # HBD train (1) + CMP (1) = 2 train records; eval is HBD test only (1), CMP not in eval.
    assert n_train == 2 and n_eval == 1
    assert hbd_train_n == 1                      # only the HBD record counts as HBD train
    assert any(r.get("dataset") == "cmp_facade" for r in train_recs)
