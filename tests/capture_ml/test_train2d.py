# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3 (2D HBD) trainer: a seeded, config-driven loop that fine-tunes a torchvision segmentation backbone
on the HBD `train` split, evaluates on the held-out `test` split via `metrics.segmentation_metrics`, and
writes the artifact set (`metrics.json` + `MODEL_CARD.md` + `model.pt`) mirroring capture3d-real-v1.

The smoke test is CPU-only on a tiny VIA fixture (seconds, no GPU): 2 epochs, loss must DECREASE, the
returned dict's mIoU/accuracy live in [0,1], and the JSON + card are written. RED until `train2d` exists.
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

from scheduling_platform.capture_ml import datasets2d, train2d, train2d_hbd


def _write(path: pathlib.Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _img(path: pathlib.Path, w, h, seed):
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    Image.fromarray(rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)).save(path)


def _via_building(root, *, facade, split, filename, regions, w=48, h=36, seed=0):
    key = f"{filename}{w * h}"
    via = {key: {"filename": filename, "size": w * h, "regions": regions}}
    _write(root / facade / split / "ann.json", json.dumps(via))
    _img(root / facade / split / filename, w, h, seed)


def _poly(cls, xs, ys):
    return {"shape_attributes": {"name": "polygon", "all_points_x": xs, "all_points_y": ys},
            "region_attributes": {"ClassName": cls}}


def _tiny_hbd(tmp_path):
    """A 2-building HBD with train + test splits; each image carries Wall/Window/Door polygons."""
    for i, b in enumerate(("01_A", "02_B")):
        for split in ("train", "test"):
            _via_building(tmp_path / b, facade="Exterior", split=split, filename=f"{split}.JPG",
                          regions=[_poly("Wall", [0, 40, 40, 0], [0, 0, 28, 28]),
                                   _poly("Window", [6, 16, 16, 6], [4, 4, 12, 12]),
                                   _poly("Door", [30, 44, 44, 30], [4, 4, 22, 22])],
                          seed=i * 10 + (0 if split == "train" else 5))
    return tmp_path


def test_train_smoke_decreases_loss_and_writes_artifacts(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    cfg = dict(hbd_root=str(data_root), image_size=64, epochs=2, lr=1e-3, batch=2,
               backbone="fcn_resnet50", device="cpu", seed=0, pretrained=False,
               out_dir=str(out), name="capture2d-hbd-test")
    result = train2d.train(cfg)

    # returns a metrics dict with mIoU/accuracy in [0,1]
    assert 0.0 <= result["mean_iou"] <= 1.0
    assert 0.0 <= result["overall_accuracy"] <= 1.0
    # the model learned something across the 2 epochs (loss decreased)
    assert result["final_loss"] < result["initial_loss"]
    # per-class metrics cover every class (background + 8 elements)
    assert len(result["per_class_f1"]) == datasets2d.NUM_CLASSES
    assert len(result["per_class_iou"]) == datasets2d.NUM_CLASSES
    assert result["classes"] == list(datasets2d.CLASS_NAMES)

    # artifacts written in the capture3d-real-v1 shape
    mdir = out / "capture2d-hbd-test"
    assert (mdir / "metrics.json").exists()
    assert (mdir / "MODEL_CARD.md").exists()
    assert (mdir / "model.pt").exists()


def test_metrics_json_has_required_fields(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    cfg = dict(hbd_root=str(data_root), image_size=64, epochs=2, lr=1e-3, batch=2,
               backbone="fcn_resnet50", device="cpu", seed=0, pretrained=False,
               out_dir=str(out), name="capture2d-hbd-test")
    train2d.train(cfg)
    doc = json.loads((out / "capture2d-hbd-test" / "metrics.json").read_text())

    for key in ("mean_iou", "overall_accuracy", "per_class_f1", "per_class_iou",
                "classes", "config", "eval_protocol", "provenance"):
        assert key in doc, f"metrics.json missing {key}"
    # config mirrors capture3d-real-v1's recorded hyperparameters
    cfgd = doc["config"]
    for key in ("seed", "backbone", "dataset", "eval_split", "epochs", "lr", "batch",
                "image_size", "weights_file"):
        assert key in cfgd, f"config missing {key}"
    assert cfgd["dataset"] == "HBD"
    assert cfgd["eval_split"] == "test"
    assert cfgd["weights_file"] == "model.pt"
    assert doc["classes"] == list(datasets2d.CLASS_NAMES)
    # every per-class number is a valid fraction
    assert all(0.0 <= v <= 1.0 for v in doc["per_class_f1"])
    assert all(0.0 <= v <= 1.0 for v in doc["per_class_iou"])


def test_model_card_names_required_sections_and_priority_classes(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    cfg = dict(hbd_root=str(data_root), image_size=64, epochs=2, lr=1e-3, batch=2,
               backbone="fcn_resnet50", device="cpu", seed=0, pretrained=False,
               out_dir=str(out), name="capture2d-hbd-test")
    train2d.train(cfg)
    card = (out / "capture2d-hbd-test" / "MODEL_CARD.md").read_text()
    low = card.lower()
    # the 4 required sections
    assert "training data" in low
    assert "held-out metrics" in low
    assert ("intended use" in low) and ("limitation" in low)
    assert "license" in low
    # HBD + its license + the given split must be stated honestly
    assert "hbd" in low
    assert "research (hku)" in low or "hku" in low
    # Window & Door are called out explicitly (priority classes)
    assert "window" in low and "door" in low


def test_driver_build_config_maps_flags(tmp_path):
    # the CLI driver only assembles a config dict (seeded, reproducible from flags) — assert the mapping.
    args = train2d_hbd.main.__wrapped__ if hasattr(train2d_hbd.main, "__wrapped__") else None
    p = train2d_hbd.build_config(
        type("A", (), dict(hbd_root="/data/HBD", out_dir=str(tmp_path), name="capture2d-hbd-v1",
                           backbone="deeplabv3_resnet50", no_pretrained=False, epochs=30, batch=8,
                           image_size=512, lr=1e-4, weight_decay=1e-4, device="cuda", seed=0,
                           num_workers=6, eval_split="test"))())
    assert p["hbd_root"] == "/data/HBD" and p["backbone"] == "deeplabv3_resnet50"
    assert p["pretrained"] is True and p["epochs"] == 30 and p["batch"] == 8
    assert p["image_size"] == 512 and p["lr"] == 1e-4 and p["seed"] == 0
    assert p["eval_split"] == "test" and p["device"] == "cuda"
    # --no-pretrained inverts to pretrained=False
    p2 = train2d_hbd.build_config(
        type("A", (), dict(hbd_root="x", out_dir="o", name="n", backbone="fcn_resnet50",
                           no_pretrained=True, epochs=1, batch=1, image_size=32, lr=1e-3,
                           weight_decay=0.0, device="cpu", seed=1, num_workers=0, eval_split="val"))())
    assert p2["pretrained"] is False and p2["backbone"] == "fcn_resnet50"


def test_train_is_seeded_reproducible_initial_loss(tmp_path):
    """Same seed + config -> identical first-epoch loss (the loop is deterministic)."""
    data_root = _tiny_hbd(tmp_path / "hbd")

    def run(outname):
        cfg = dict(hbd_root=str(data_root), image_size=48, epochs=1, lr=1e-3, batch=2,
                   backbone="fcn_resnet50", device="cpu", seed=123, pretrained=False,
                   out_dir=str(tmp_path / outname), name="r")
        return train2d.train(cfg)["initial_loss"]

    assert run("a") == pytest.approx(run("b"), rel=1e-5, abs=1e-5)
