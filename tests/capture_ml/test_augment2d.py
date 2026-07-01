# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 augmentation: a stronger, mask-preserving training augmentation pipeline (random scale + crop,
horizontal flip, photometric jitter) for the HBD segmenter. Geometry transforms apply identically to
image + mask; masks stay integral & in-range. Deterministic per (seed, idx). RED until
`capture_ml.augment2d` exists.
"""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("PIL")

from scheduling_platform.capture_ml import augment2d


def _img_mask(h=40, w=60, nclass=9, seed=0):
    rng = np.random.default_rng(seed)
    img = rng.random((h, w, 3), dtype=np.float32)                 # HWC float [0,1]
    mask = rng.integers(0, nclass, size=(h, w)).astype(np.int64)  # HxW labels
    return img, mask


def test_augment_output_shapes_and_dtypes():
    img, mask = _img_mask()
    aug = augment2d.SegAugment(image_size=32, num_classes=9, seed=0)
    out_img, out_mask = aug(img, mask, idx=0)
    assert out_img.shape == (32, 32, 3) and out_img.dtype == np.float32
    assert out_mask.shape == (32, 32) and out_mask.dtype == np.int64


def test_augment_keeps_labels_integral_and_in_range():
    img, mask = _img_mask(nclass=9)
    aug = augment2d.SegAugment(image_size=48, num_classes=9, seed=1)
    for idx in range(8):
        _, out_mask = aug(img, mask, idx=idx)
        vals = set(np.unique(out_mask).tolist())
        assert vals <= set(range(9))                  # never introduces a non-integer / out-of-range label


def test_augment_deterministic_per_seed_and_idx():
    img, mask = _img_mask()
    a = augment2d.SegAugment(image_size=32, num_classes=9, seed=5)
    b = augment2d.SegAugment(image_size=32, num_classes=9, seed=5)
    ia, ma = a(img, mask, idx=3)
    ib, mb = b(img, mask, idx=3)
    assert np.array_equal(ia, ib) and np.array_equal(ma, mb)


def test_augment_varies_across_idx():
    # different idx -> different augmentation (otherwise it is not really augmenting the epoch).
    img, mask = _img_mask()
    aug = augment2d.SegAugment(image_size=32, num_classes=9, seed=0)
    i0, _ = aug(img, mask, idx=0)
    i1, _ = aug(img, mask, idx=1)
    assert not np.array_equal(i0, i1)


def test_augment_photometric_keeps_image_finite_and_bounded():
    img, mask = _img_mask()
    aug = augment2d.SegAugment(image_size=32, num_classes=9, seed=2, color_jitter=0.4)
    for idx in range(5):
        out_img, _ = aug(img, mask, idx=idx)
        assert np.isfinite(out_img).all()
        assert out_img.min() >= 0.0 - 1e-6 and out_img.max() <= 1.0 + 1e-6   # clamped to [0,1]


def test_eval_transform_is_plain_resize_no_randomness():
    # the eval transform must be deterministic & independent of idx (a plain resize, no aug).
    img, mask = _img_mask()
    ev = augment2d.SegAugment(image_size=32, num_classes=9, seed=0, train=False)
    a_img, a_mask = ev(img, mask, idx=0)
    b_img, b_mask = ev(img, mask, idx=99)
    assert np.array_equal(a_img, b_img) and np.array_equal(a_mask, b_mask)
