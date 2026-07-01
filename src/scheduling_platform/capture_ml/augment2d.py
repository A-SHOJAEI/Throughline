# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 augmentation (docs/specs/capture-ml-harness.md, v2 enhancement).

A stronger, mask-preserving training augmentation than the v1 single-flip pipeline. Operates on a HWC
float32 image in [0,1] and an HxW int64 mask, returning both at `image_size × image_size`:

- **train**: random scale (zoom-in/out) + random crop, random horizontal flip, and photometric jitter
  (brightness/contrast/saturation). Geometry transforms apply IDENTICALLY to image (bilinear) and mask
  (nearest, so labels stay integral & in-range). All randomness is seeded by `(seed, idx)` → deterministic.
- **eval** (`train=False`): a plain deterministic resize, independent of idx — no augmentation.

Pure numpy + PIL (already a dataset dependency); no torch needed here so it stays import-light.
"""
from __future__ import annotations

import numpy as np
from PIL import Image


class SegAugment:
    """Callable `aug(image_hwc_float01, mask_hw_int, idx) -> (image, mask)` at `image_size²`."""

    def __init__(self, *, image_size: int, num_classes: int, seed: int = 0, train: bool = True,
                 scale_range=(0.7, 1.4), color_jitter: float = 0.3, flip_prob: float = 0.5):
        self.image_size = int(image_size)
        self.num_classes = int(num_classes)
        self.seed = int(seed)
        self.train = bool(train)
        self.scale_range = tuple(scale_range)
        self.color_jitter = float(color_jitter)
        self.flip_prob = float(flip_prob)

    # -- helpers ---------------------------------------------------------------------------------------
    def _resize(self, img_hwc, mask_hw, size_hw):
        h, w = size_hw
        im = Image.fromarray((np.clip(img_hwc, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB")
        im = im.resize((w, h), Image.BILINEAR)
        img = np.asarray(im, dtype=np.float32) / 255.0
        mk = Image.fromarray(mask_hw.astype(np.int32), mode="I").resize((w, h), Image.NEAREST)
        return img, np.asarray(mk, dtype=np.int64)

    def _eval_transform(self, img_hwc, mask_hw):
        return self._resize(img_hwc, mask_hw, (self.image_size, self.image_size))

    def _photometric(self, img, rng):
        # multiplicative brightness/contrast/saturation jitter, each in [1-j, 1+j], then clamp to [0,1].
        j = self.color_jitter
        if j <= 0:
            return img
        bright = 1.0 + rng.uniform(-j, j)
        contrast = 1.0 + rng.uniform(-j, j)
        sat = 1.0 + rng.uniform(-j, j)
        out = img * bright                                   # brightness
        mean = out.mean(axis=(0, 1), keepdims=True)
        out = (out - mean) * contrast + mean                 # contrast about the per-channel mean
        gray = out.mean(axis=2, keepdims=True)
        out = (out - gray) * sat + gray                      # saturation about luma
        return np.clip(out, 0.0, 1.0).astype(np.float32)

    # -- main ------------------------------------------------------------------------------------------
    def __call__(self, img_hwc, mask_hw, idx: int):
        img_hwc = np.asarray(img_hwc, dtype=np.float32)
        mask_hw = np.asarray(mask_hw, dtype=np.int64)
        if not self.train:
            return self._eval_transform(img_hwc, mask_hw)

        rng = np.random.default_rng(self.seed * 1_000_003 + int(idx))
        S = self.image_size

        # 1) random scale: resize the source to (scale*S) then random-crop / pad to S (zoom in or out).
        scale = float(rng.uniform(*self.scale_range))
        rh = max(1, int(round(S * scale)))
        rw = max(1, int(round(S * scale)))
        img, mask = self._resize(img_hwc, mask_hw, (rh, rw))

        canvas_img = np.zeros((S, S, 3), dtype=np.float32)
        canvas_mask = np.zeros((S, S), dtype=np.int64)        # pad value = background (0)
        if rh >= S:                                           # zoomed in -> random crop a SxS window
            top = int(rng.integers(0, rh - S + 1))
            left = int(rng.integers(0, rw - S + 1))
            canvas_img = img[top:top + S, left:left + S, :].copy()
            canvas_mask = mask[top:top + S, left:left + S].copy()
        else:                                                 # zoomed out -> paste into a SxS canvas
            top = int(rng.integers(0, S - rh + 1))
            left = int(rng.integers(0, S - rw + 1))
            canvas_img[top:top + rh, left:left + rw, :] = img
            canvas_mask[top:top + rh, left:left + rw] = mask
        img, mask = canvas_img, canvas_mask

        # 2) horizontal flip (image + mask together)
        if rng.random() < self.flip_prob:
            img = img[:, ::-1, :].copy()
            mask = mask[:, ::-1].copy()

        # 3) photometric jitter (image only)
        img = self._photometric(img, rng)
        return img.astype(np.float32), mask.astype(np.int64)
