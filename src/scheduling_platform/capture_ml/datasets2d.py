# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3 (2D) dataset pipeline for the HBD building-element segmenter.

Wraps the contract-tested `loaders.load_hbd` + `loaders.rasterize` primitives (docs/specs/dataset-loaders.md)
into a `torch.utils.data.Dataset` over the **native** HBD element classes — the runbook's eight
(Wall/Window/Door/Ceiling/Column/Beam/Floor/Roof) + a dedicated background id. Window and Door are the
priority classes, so unlike the 3D IFC vocab (which folds them into `other`) they stay distinct foreground
ids here. Non-target native classes that the runbook's eight omit (Opening/CurtainWall/Lift) fold into
background.

`load_hbd_split(hbd_root, split)` iterates `loaders.load_hbd(<building_dir>, split=...)` over EVERY building
directory under `hbd_root`, so the dataset's own train/val/test folders define the split with no leakage
(separate-call construction over disjoint folders — never a random per-image reshuffle of a merged set).

Images are read from disk (slow exfat on the GPU box), resized to a fixed square (default 512), and
ImageNet-normalized; masks are rasterized at native resolution then nearest-neighbour-resized so labels stay
integral and in `[0, NUM_CLASSES)`.
"""
from __future__ import annotations

import pathlib

import numpy as np
from PIL import Image

# torch is the isolated GPU-lane extra (ADR 0004 — base/CI never pulls the CV stack). Import it
# optionally so the pure-Python parts of this module (the native-element vocabulary + constants,
# rasterization, and the CMP-facade mapping in external_facade) import and run torch-free; only
# constructing the torch `HBDSegDataset` (the actual training tensor pipeline) requires torch.
try:
    import torch
    from torch.utils.data import Dataset
except ImportError:  # pragma: no cover - exercised in the torch-free base/CI env
    torch = None
    Dataset = object

from . import loaders as _loaders

# --- native HBD element vocabulary (the runbook's 8) + background -----------------------------------
# Ordered so the foreground ids 1..8 are contiguous; background is id 0. CLASS_NAMES[i] is the name for
# mask label i, and is exactly what metrics.json["classes"] records (index == label).
HBD_CLASSES = ("Wall", "Window", "Door", "Ceiling", "Column", "Beam", "Floor", "Roof")
BACKGROUND = 0
CLASS_NAMES = ("background",) + HBD_CLASSES
NUM_CLASSES = len(CLASS_NAMES)                       # 9 (background + 8 elements)
NATIVE_TO_ID = {name: i + 1 for i, name in enumerate(HBD_CLASSES)}   # Wall->1 ... Roof->8

# ImageNet normalization (the torchvision segmentation backbones are pretrained with these stats).
_MEAN = (0.485, 0.456, 0.406)
_STD = (0.229, 0.224, 0.225)


def load_hbd_split(hbd_root, split) -> list[dict]:
    """Assemble one split across ALL HBD building dirs, reusing `loaders.load_hbd` per building (which merges
    that building's Exterior + Interior for the given split folder). Returns the union of records; the split
    folders keep train/val/test disjoint (no leakage)."""
    hbd_root = pathlib.Path(hbd_root)
    records: list[dict] = []
    for building in sorted(p for p in hbd_root.glob("*") if p.is_dir()):
        records.extend(_loaders.load_hbd(building, split=split))
    return records


def _native_id_regions(record) -> list[dict]:
    """Re-key a record's regions to native-element ids for `loaders.rasterize` (which fills class_id+1).
    Passing class_id = NATIVE_TO_ID-1 makes rasterize paint the native element id; non-target classes
    (Opening/CurtainWall/Lift/...) are dropped so they remain background."""
    out = []
    for rg in record["regions"]:
        fg = NATIVE_TO_ID.get(rg.get("native"))
        if fg is not None:
            out.append({"class_id": fg - 1, "polygon": rg["polygon"]})
    return out


def rasterize_native_capped(record, orig_hw, *, cap: int | None) -> np.ndarray:
    """Rasterize a record's native-element polygons into an `(h, w)` label mask, optionally at a CAPPED
    resolution (max side `cap`) by scaling the polygon coordinates by the same factor.

    HBD originals reach 4032×3024, and rasterizing polygons at full res dominates the data pipeline
    (~360 ms/img). The trainer immediately NN-resizes the mask to `image_size`, so rasterizing at a capped
    resolution first (then letting the downstream resize finish the job) produces an essentially identical
    `image_size²` label map ~10× faster — labels stay integral (polygon fill, no interpolation) and the
    foreground classes are preserved. `cap=None` rasterizes at the original resolution (legacy path)."""
    oh, ow = int(orig_hw[0]), int(orig_hw[1])
    regions = _native_id_regions(record)
    if cap is None or max(oh, ow) <= cap:
        return _loaders.rasterize({"regions": regions}, (oh, ow))
    sc = float(cap) / max(oh, ow)
    th, tw = max(1, int(round(oh * sc))), max(1, int(round(ow * sc)))
    scaled = [{"class_id": rg["class_id"],
               "polygon": [(x * sc, y * sc) for x, y in rg["polygon"]]} for rg in regions]
    return _loaders.rasterize({"regions": scaled}, (th, tw))


class HBDSegDataset(Dataset):
    """Yields `(image[3,H,W] float32, mask[H,W] long)` for a list of HBD records.

    - image: RGB, resized to (image_size, image_size) bilinear, scaled to [0,1], ImageNet-normalized.
    - mask: polygons rasterized to native-element ids at source resolution (via `loaders.rasterize`), then
      nearest-neighbour-resized to (image_size, image_size); labels in `[0, NUM_CLASSES)`, background 0.

    Eval (`train=False`) is a plain deterministic read+resize. `train=True` adds a seeded random horizontal
    flip (the one augmentation that preserves polygon-label geometry under an x-mirror); both image and mask
    flip together, so a fixed (seed, idx) yields an identical sample (deterministic per seed)."""

    def __init__(self, records, *, image_size=512, train=True, seed=0):
        if torch is None:
            raise RuntimeError(
                "HBDSegDataset requires torch (the isolated GPU-lane extra). Install the CV deps "
                "(e.g. pip install -e '.[cv]') to use the training tensor pipeline; the pure-Python "
                "loaders/mapping in this module work without it.")
        self.records = list(records)
        self.image_size = int(image_size)
        self.train = bool(train)
        self.seed = int(seed)

    def __len__(self):
        return len(self.records)

    def _load_image(self, path) -> np.ndarray:
        with Image.open(path) as im:
            im = im.convert("RGB").resize((self.image_size, self.image_size), Image.BILINEAR)
            return np.asarray(im, dtype=np.float32) / 255.0          # (H,W,3) in [0,1]

    def _load_mask(self, record, src_shape) -> np.ndarray:
        full = _loaders.rasterize({"regions": _native_id_regions(record)}, src_shape)   # (H,W) native ids
        m = Image.fromarray(full.astype(np.int32), mode="I").resize(
            (self.image_size, self.image_size), Image.NEAREST)        # NN keeps labels integral
        return np.asarray(m, dtype=np.int64)

    def __getitem__(self, idx):
        record = self.records[idx]
        with Image.open(record["image"]) as im:
            w, h = im.size                                            # native (W,H) for rasterization
        img = self._load_image(record["image"])
        mask = self._load_mask(record, (h, w))

        if self.train:
            rng = np.random.default_rng(self.seed + idx)
            if rng.random() < 0.5:                                   # seeded horizontal flip (img + mask)
                img = img[:, ::-1, :].copy()
                mask = mask[:, ::-1].copy()

        img = (img - np.asarray(_MEAN, dtype=np.float32)) / np.asarray(_STD, dtype=np.float32)
        img_t = torch.from_numpy(np.ascontiguousarray(img.transpose(2, 0, 1)))   # (3,H,W) float32
        mask_t = torch.from_numpy(np.ascontiguousarray(mask)).long()             # (H,W) long
        return img_t, mask_t
