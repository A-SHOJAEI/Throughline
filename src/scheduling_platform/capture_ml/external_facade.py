# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 external facade datasets (docs/specs/capture-ml-harness.md, v2 enhancement).

CO-TRAINING / PRETRAINING ONLY — the HBD `test` split is never touched. To lift the two priority HBD
classes the v1 baseline was weakest on (Window F1 0.52, **Door F1 0.20**), we co-train on public facade
datasets whose ontology aligns with HBD's window/door/wall:

- **CMP Facade Database** (CTU Prague, CC BY-SA; 606 rectified facade images, base+extended) — 12 classes
  encoded as integer PNG label maps. We map them into the NATIVE HBD element ids so the v2 image dataset
  can consume CMP images in the SAME label space:
      facade(2) -> Wall, window(3) -> Window, door(4) -> Door;
      background(1) + cornice/sill/balcony/blind/deco/molding/pillar/shop -> background.

This module only parses CMP into HBD-id records + provides a native-id mask getter; the trainer decides
whether to pretrain or co-train on them. External data is a backbone/feature prior, NOT an eval set.
"""
from __future__ import annotations

import pathlib

import numpy as np
from PIL import Image

# CMP PNG label id -> native HBD element name (anything not listed folds to background).
CMP_ID_TO_HBD = {2: "Wall", 3: "Window", 4: "Door"}
CMP_CLASS_NAMES = {1: "background", 2: "facade", 3: "window", 4: "door", 5: "cornice", 6: "sill",
                   7: "balcony", 8: "blind", 9: "deco", 10: "molding", 11: "pillar", 12: "shop"}


def load_cmp_facade(root, *, subdirs=("base", "extended")) -> list[dict]:
    """Scan CMP `base/` and `extended/` for `<name>.jpg` + `<name>.png` label pairs → records
    `{image, label_png, dataset:"cmp_facade"}`. An image with no matching label is skipped."""
    root = pathlib.Path(root)
    records: list[dict] = []
    for sub in subdirs:
        d = root / sub
        if not d.exists():
            continue
        for jpg in sorted(d.glob("*.jpg")):
            png = jpg.with_suffix(".png")
            if not png.exists():
                continue
            records.append({"image": str(jpg), "label_png": str(png), "dataset": "cmp_facade"})
    return records


def cmp_native_mask(record) -> np.ndarray:
    """Read a CMP PNG label map and remap it to NATIVE HBD element ids (background 0, Wall/Window/Door
    foreground), so it is in the exact label space the HBD segmenter trains on."""
    from . import datasets2d as _ds2d
    with Image.open(record["label_png"]) as im:
        cmp_ids = np.asarray(im, dtype=np.int64)
    out = np.zeros_like(cmp_ids, dtype=np.int64)          # default background (0)
    for cmp_id, hbd_name in CMP_ID_TO_HBD.items():
        out[cmp_ids == cmp_id] = _ds2d.NATIVE_TO_ID[hbd_name]
    return out
