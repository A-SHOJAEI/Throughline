"""G-data: real-dataset loaders parse each on-disk format into the harness schema with correct vocab
mapping + no-leakage splits. Tiny fixtures built per-format (the GPU box validates against the full data)."""
from __future__ import annotations

import json
import pathlib

import pytest

from scheduling_platform.capture_ml import loaders
from scheduling_platform.capture_ml.labels import CLASS_VOCAB

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _write(path: pathlib.Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- S3DIS
def _s3dis_room(root, area, room, anns):
    for cls, rows in anns.items():
        _write(root / f"Area_{area}" / room / "Annotations" / f"{cls}.txt",
                "\n".join(f"{x} {y} {z} 10 20 30" for x, y, z in rows))


def test_s3dis_parses_and_maps_classes(tmp_path):
    _s3dis_room(tmp_path, 1, "office_1",
                {"wall_1": [(0, 0, 0), (1, 0, 0)], "chair_1": [(2, 2, 2)]})
    cloud = loaders.load_s3dis(tmp_path, areas=[1])
    assert len(cloud.points) == 3
    cset = set(cloud.classes)
    assert "IfcWall" in cset and "other" in cset            # wall->IfcWall, chair->other
    assert all(e.startswith("1/office_1/") for e in cloud.element_ids)


def test_s3dis_split_has_no_area_leakage(tmp_path):
    _s3dis_room(tmp_path, 1, "r1", {"wall_1": [(0, 0, 0)]})
    _s3dis_room(tmp_path, 5, "r2", {"floor_1": [(1, 1, 1)]})
    train = loaders.load_s3dis(tmp_path, areas=[1, 2, 3, 4, 6])
    test = loaders.load_s3dis(tmp_path, areas=[5])
    train_areas = {e.split("/")[0] for e in train.element_ids}
    test_areas = {e.split("/")[0] for e in test.element_ids}
    assert not (train_areas & test_areas)                   # disjoint areas → no leakage


# --------------------------------------------------------------------------- Semantic3D
def test_semantic3d_parses_and_drops_unlabeled(tmp_path):
    _write(tmp_path / "scene.txt", "0 0 0 100 1 2 3\n1 1 1 100 1 2 3\n2 2 2 100 1 2 3")
    _write(tmp_path / "scene.labels", "5\n0\n6")             # buildings, unlabeled(drop), hardscape
    cloud = loaders.load_semantic3d(tmp_path, files=["scene"])
    assert len(cloud.points) == 2                            # the unlabeled point is dropped
    assert "IfcWall" in set(cloud.classes)                  # buildings -> IfcWall


# --------------------------------------------------------------------------- SLABIM
def _ply(path, verts):
    body = "\n".join(f"{x} {y} {z}" for x, y, z in verts)
    _write(path, f"ply\nformat ascii 1.0\nelement vertex {len(verts)}\n"
                 f"property float x\nproperty float y\nproperty float z\nend_header\n{body}\n")


def test_slabim_samples_meshes_and_tags(tmp_path):
    _ply(tmp_path / "1F" / "mesh" / "walls.ply", [(0, 0, 0), (1, 0, 0), (1, 1, 0)])
    _ply(tmp_path / "1F" / "mesh" / "columns.ply", [(5, 5, 0), (5, 5, 3)])
    cloud = loaders.load_slabim_bim(tmp_path, storeys=["1F"])
    cset = set(cloud.classes)
    assert "IfcWall" in cset and "IfcColumn" in cset
    assert any(e == "1F/walls" for e in cloud.element_ids)


def test_slabim_registration_pairs_finds_nested_poses(tmp_path):
    # real layout: GT poses are nested under <session>/submap|map|points, not the session dir directly
    s = "3F_Region1"
    _write(tmp_path / "sensor_data" / s / "submap" / "pose_submap_to_bim.txt", "1 0 0 0\n")
    pairs = loaders.slabim_registration_pairs(tmp_path, sessions=[s])
    assert pairs[0]["session"] == s
    assert pairs[0]["pose_to_bim"] is not None and "pose_submap_to_bim.txt" in pairs[0]["pose_to_bim"]
    # a session with no pose dir resolves to None (not a crash)
    assert loaders.slabim_registration_pairs(tmp_path, sessions=["absent"])[0]["pose_to_bim"] is None


# --------------------------------------------------------------------------- HBD
def test_hbd_parses_via_polygons(tmp_path):
    via = {"img1.JPG123": {"filename": "img1.JPG", "size": 123, "regions": [
        {"shape_attributes": {"name": "polygon", "all_points_x": [0, 5, 5], "all_points_y": [0, 0, 5]},
         "region_attributes": {"ClassName": "Wall"}},
        {"shape_attributes": {"name": "polygon", "all_points_x": [6, 9, 9], "all_points_y": [6, 6, 9]},
         "region_attributes": {"ClassName": "Window"}}]}}
    _write(tmp_path / "Exterior" / "train" / "ann.json", json.dumps(via))
    recs = loaders.load_hbd(tmp_path, split="train")
    assert len(recs) == 1
    classes = {r["class"] for r in recs[0]["regions"]}
    assert classes == {"IfcWall", "IfcWindow"}              # Wall->IfcWall, Window->IfcWindow (extended vocab)
    assert all(0 <= r["class_id"] < len(CLASS_VOCAB) for r in recs[0]["regions"])


def test_hbd_rasterize():
    pytest.importorskip("PIL")
    rec = {"regions": [{"class_id": 0, "polygon": [(0, 0), (4, 0), (4, 4), (0, 4)]}]}
    mask = loaders.rasterize(rec, (8, 8))
    assert mask.shape == (8, 8) and int(mask.max()) == 1    # class_id 0 -> fill 1 (bg 0)


# --------------------------------------------------------------------------- label maps + registry
def test_label_maps_target_valid_vocab():
    for ds, m in loaders.LABEL_MAPS.items():
        for native, vocab in m.items():
            assert vocab in CLASS_VOCAB, f"{ds}:{native} -> {vocab} not in CLASS_VOCAB"


def test_rohbau3d_label_map_covers_construction_vocab():
    # capture3d-rohbau-v1's 18-class taxonomy -> the extended IFC vocab (Phase-2). test_label_maps_target
    # _valid_vocab already enforces every target is in CLASS_VOCAB; this pins the construction-specific ones.
    m = loaders.LABEL_MAPS["rohbau3d"]
    assert m["Wall"] == "IfcWall" and m["Floor"] == "IfcSlab" and m["Beam"] == "IfcBeam"
    assert m["Column"] == "IfcColumn" and m["Staircase"] == "IfcStair" and m["Window"] == "IfcWindow"
    assert m["Door Rough Opening"] == "IfcOpeningElement" and m["Window Cutout"] == "IfcOpeningElement"
    assert m["Facade Element"] == "IfcCurtainWall" and m["Elevator Doors"] == "IfcDoor"
    assert m["None"] == "other"


def test_registry_lists_all_datasets():
    for name in ("s3dis", "semantic3d", "slabim", "hbd"):
        entry = loaders.DATASETS[name]
        assert callable(entry["loader"]) and entry["modality"] and entry["license"]


# --------------------------------------------------------------------------- hand-off runbook
def test_gpu_runbook_exists_and_names_datasets_and_contract():
    rb = ROOT / "GPU_TRAINING.md"
    assert rb.exists(), "GPU_TRAINING.md (the hand-off brief) must exist"
    text = rb.read_text(encoding="utf-8").lower()
    for ds in ("s3dis", "slabim", "hbd", "semantic3d"):
        assert ds in text, f"runbook must reference {ds}"
    assert "metrics.json" in text and "model_card" in text  # the artifact contract
    assert "0.2459" in text or "0.246" in text              # the baseline to beat
