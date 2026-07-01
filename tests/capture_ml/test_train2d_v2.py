# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 trainer: a seeded, config-driven loop that fine-tunes a FOUNDATION-backbone segmenter
(DINOv2 / SegFormer via `backbones2d`) on the HBD `train` split with class-balanced/focal+dice loss
(`seg_losses`), optional EMA, a cosine schedule, strong augmentation (`augment2d`), and multi-scale+flip
TTA (`tta`) at eval — then writes the capture2d-hbd-**v2** artifact set (metrics.json + MODEL_CARD.md +
model.pt + train.log) mirroring v1's shape. Held-out `test` numbers only; no leakage.

The smoke test is CPU-only on a tiny VIA fixture (seconds, no GPU, no HF download): a few steps with the
tiny SegFormer-b0 (random init), loss must DECREASE, returned mIoU/accuracy in [0,1], artifacts written
in the v1 shape. RED until `capture_ml.train2d_v2` exists.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("PIL")

from PIL import Image

from scheduling_platform.capture_ml import datasets2d, train2d_v2


def _write(path: pathlib.Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _img(path: pathlib.Path, w, h, seed):
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    Image.fromarray(rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)).save(path)


def _via_building(root, *, facade, split, filename, regions, w=64, h=64, seed=0):
    key = f"{filename}{w * h}"
    via = {key: {"filename": filename, "size": w * h, "regions": regions}}
    _write(root / facade / split / "ann.json", json.dumps(via))
    _img(root / facade / split / filename, w, h, seed)


def _poly(cls, xs, ys):
    return {"shape_attributes": {"name": "polygon", "all_points_x": xs, "all_points_y": ys},
            "region_attributes": {"ClassName": cls}}


def _tiny_hbd(tmp_path):
    for i, b in enumerate(("01_A", "02_B", "03_C")):
        for split in ("train", "test"):
            _via_building(tmp_path / b, facade="Exterior", split=split, filename=f"{split}.JPG",
                          regions=[_poly("Wall", [0, 60, 60, 0], [0, 0, 50, 50]),
                                   _poly("Window", [8, 24, 24, 8], [6, 6, 20, 20]),
                                   _poly("Door", [40, 58, 58, 40], [6, 6, 40, 40])],
                          seed=i * 10 + (0 if split == "train" else 5))
    return tmp_path


def _smoke_cfg(data_root, out, name="capture2d-hbd-v2-test"):
    return dict(hbd_root=str(data_root), image_size=64, epochs=3, lr=1e-3, batch=2,
                arch="segformer_b0", device="cpu", seed=0, pretrained=False,
                loss="focal_dice", ema=False, tta=False, num_workers=0,
                out_dir=str(out), name=name)


def test_train_v2_smoke_decreases_loss_and_writes_artifacts(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    result = train2d_v2.train(_smoke_cfg(data_root, out))

    assert 0.0 <= result["mean_iou"] <= 1.0
    assert 0.0 <= result["overall_accuracy"] <= 1.0
    assert result["final_loss"] < result["initial_loss"]          # learned something
    assert len(result["per_class_f1"]) == datasets2d.NUM_CLASSES
    assert len(result["per_class_iou"]) == datasets2d.NUM_CLASSES
    assert result["classes"] == list(datasets2d.CLASS_NAMES)

    mdir = out / "capture2d-hbd-v2-test"
    assert (mdir / "metrics.json").exists()
    assert (mdir / "MODEL_CARD.md").exists()
    assert (mdir / "model.pt").exists()


def test_train_v2_metrics_json_mirrors_v1_shape(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    train2d_v2.train(_smoke_cfg(data_root, out))
    doc = json.loads((out / "capture2d-hbd-v2-test" / "metrics.json").read_text())

    for key in ("mean_iou", "overall_accuracy", "mean_accuracy", "macro_f1",
                "per_class_f1", "per_class_iou", "classes", "num_classes",
                "config", "eval_protocol", "provenance"):
        assert key in doc, f"metrics.json missing {key}"
    cfgd = doc["config"]
    # v2 records its architecture + loss + the v2-specific levers, plus the v1 shared fields.
    for key in ("seed", "arch", "dataset", "eval_split", "epochs", "lr", "batch",
                "image_size", "loss", "ema", "tta", "weights_file"):
        assert key in cfgd, f"config missing {key}"
    assert cfgd["dataset"] == "HBD"
    assert cfgd["eval_split"] == "test"
    assert cfgd["weights_file"] == "model.pt"
    assert doc["classes"] == list(datasets2d.CLASS_NAMES)
    assert doc["num_classes"] == datasets2d.NUM_CLASSES
    assert all(0.0 <= v <= 1.0 for v in doc["per_class_f1"])
    assert all(0.0 <= v <= 1.0 for v in doc["per_class_iou"])


def test_train_v2_model_card_sections_and_priority_classes(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    train2d_v2.train(_smoke_cfg(data_root, out))
    card = (out / "capture2d-hbd-v2-test" / "MODEL_CARD.md").read_text().lower()
    assert "training data" in card
    assert "held-out metrics" in card
    assert ("intended use" in card) and ("limitation" in card)
    assert "license" in card
    assert "hbd" in card and ("hku" in card)
    assert "window" in card and "door" in card        # priority classes called out


def test_train_v2_tta_eval_runs_and_keeps_metrics_valid(tmp_path):
    # turning TTA on must still produce valid held-out metrics (the eval path with multi-scale+flip).
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    cfg = _smoke_cfg(data_root, out, name="capture2d-hbd-v2-tta")
    cfg["tta"] = True
    cfg["tta_scales"] = [1.0, 1.25]
    result = train2d_v2.train(cfg)
    assert 0.0 <= result["mean_iou"] <= 1.0
    doc = json.loads((out / "capture2d-hbd-v2-tta" / "metrics.json").read_text())
    assert doc["config"]["tta"] is True


def test_train_v2_mask2former_native_loss_path_trains_and_writes_artifacts(tmp_path):
    # the v2.1 Mask2Former path: arch=mask2former_small + loss="mask2former" makes the trainer use the
    # model's NATIVE set-prediction loss (model.compute_native_loss) instead of the per-pixel focal/dice
    # proxy, while eval still argmaxes the semantic-combined forward. Loss must decrease; artifacts written.
    data_root = _tiny_hbd(tmp_path / "hbd")
    out = tmp_path / "out"
    cfg = _smoke_cfg(data_root, out, name="capture2d-hbd-v2-m2f")
    cfg["arch"] = "mask2former_small"
    cfg["loss"] = "mask2former"
    cfg["epochs"] = 4
    result = train2d_v2.train(cfg)
    assert 0.0 <= result["mean_iou"] <= 1.0
    assert result["final_loss"] < result["initial_loss"]          # the native loss decreased
    assert len(result["per_class_f1"]) == datasets2d.NUM_CLASSES
    mdir = out / "capture2d-hbd-v2-m2f"
    assert (mdir / "metrics.json").exists() and (mdir / "model.pt").exists()
    doc = json.loads((mdir / "metrics.json").read_text())
    assert doc["config"]["loss"] == "mask2former"


def test_train_v2_is_seeded_reproducible_initial_loss(tmp_path):
    data_root = _tiny_hbd(tmp_path / "hbd")

    def run(outname):
        cfg = _smoke_cfg(data_root, tmp_path / outname, name="r")
        cfg["seed"] = 123
        cfg["epochs"] = 1
        return train2d_v2.train(cfg)["initial_loss"]

    assert run("a") == pytest.approx(run("b"), rel=1e-4, abs=1e-4)


def test_driver_build_config_maps_flags(tmp_path):
    from scheduling_platform.capture_ml import train2d_v2_run
    args = type("A", (), dict(
        hbd_root="/data/HBD", out_dir=str(tmp_path), name="capture2d-hbd-v2",
        arch="dinov2_vitl_linear", no_pretrained=False, epochs=60, batch=4, image_size=896,
        lr=2e-4, weight_decay=1e-4, device="cuda", seed=0, num_workers=8, eval_split="test",
        loss="focal_dice", focal_gamma=2.0, dice_weight=1.0, ema=True, tta=True,
        tta_scales="0.75,1.0,1.25", freeze_backbone=False, pretrain_ckpt=None,
        external_root=None, warmup_frac=0.1, max_class_weight=8.0))()
    cfg = train2d_v2_run.build_config(args)
    assert cfg["hbd_root"] == "/data/HBD" and cfg["arch"] == "dinov2_vitl_linear"
    assert cfg["pretrained"] is True and cfg["epochs"] == 60 and cfg["image_size"] == 896
    assert cfg["loss"] == "focal_dice" and cfg["ema"] is True and cfg["tta"] is True
    assert cfg["tta_scales"] == [0.75, 1.0, 1.25]
    assert cfg["eval_split"] == "test"
