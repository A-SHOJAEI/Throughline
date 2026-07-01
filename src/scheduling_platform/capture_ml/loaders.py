# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Real-dataset loaders for the Phase-G GPU lane (docs/specs/dataset-loaders.md).

Each loader maps a public dataset on disk (copied to the GPU box under H:\\datasets) into the schema the
training harness already consumes — 3D: `synthdata.LabeledCloud` (points / IFC-class strings / states /
element_ids) for `datasets.PointCloudDataset`; 2D: normalized region records for the G3 image trainer.
Class strings are mapped to `labels.CLASS_VOCAB`; splits are by area/file/folder (NEVER random per-point),
so there is no train/test leakage. Heavy parsing runs on the GPU box; here the loaders are contract-tested
against tiny fixtures.

Window/door/stair/roof now map to their own IFC classes (the Phase-1 extended `CLASS_VOCAB`): S3DIS,
HBD, SLABIM and Rohbau3D all label these, so the detect-bridge can confirm them against the BIM rather
than folding them into `other`. The original 9-class ids are preserved (extended classes were appended),
so the pinned synthetic/real models are unaffected.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np

from .. import synthdata

# ---- native class -> CLASS_VOCAB (labels.encode sends anything unmapped to `other`) -----------------
LABEL_MAPS = {
    "s3dis": {"wall": "IfcWall", "floor": "IfcSlab", "ceiling": "IfcSlab", "beam": "IfcBeam",
              "column": "IfcColumn", "window": "IfcWindow", "door": "IfcDoor", "stairs": "IfcStair",
              "table": "other", "chair": "other", "sofa": "other", "bookcase": "other",
              "board": "other", "clutter": "other"},
    "hbd": {"Wall": "IfcWall", "Floor": "IfcSlab", "Ceiling": "IfcSlab", "Roof": "IfcRoof",
            "Beam": "IfcBeam", "Column": "IfcColumn", "Window": "IfcWindow", "Door": "IfcDoor"},
    "slabim": {"walls": "IfcWall", "columns": "IfcColumn", "floors": "IfcSlab", "doors": "IfcDoor"},
    # Rohbau3D shell-construction 18-class taxonomy (capture3d-rohbau-v1) -> the extended IFC vocab.
    # Cutouts + rough openings are the void where an element will go -> IfcOpeningElement (tracked
    # distinctly from the installed Window/Door, which matters for install progress). Slanted ceiling
    # -> IfcRoof; drywall -> IfcCovering (board lining/partition); parapet -> IfcRailing; facade panel
    # -> IfcCurtainWall; TGA (building services) -> proxy; None -> other (background).
    "rohbau3d": {"None": "other", "Ceiling": "IfcSlab", "Slanted Ceiling": "IfcRoof",
                 "Ceiling Cutout": "IfcOpeningElement", "Floor": "IfcSlab", "Wall": "IfcWall",
                 "Drywall": "IfcCovering", "Wall Cutout": "IfcOpeningElement", "Parapet": "IfcRailing",
                 "Beam": "IfcBeam", "Column": "IfcColumn", "Staircase": "IfcStair",
                 "Window Cutout": "IfcOpeningElement", "Window": "IfcWindow",
                 "Door Rough Opening": "IfcOpeningElement", "Facade Element": "IfcCurtainWall",
                 "Elevator Doors": "IfcDoor", "TGA": "IfcBuildingElementProxy"},
    # Semantic3D is outdoor; only `buildings` maps to a construction element — pretraining backbone only.
    "semantic3d": {1: "other", 2: "other", 3: "other", 4: "other", 5: "IfcWall", 6: "other",
                   7: "other", 8: "other", 0: "other"},
}


def _labeled_cloud(points, classes, element_ids, meta) -> synthdata.LabeledCloud:
    n = len(points)
    states = np.array(["VERIFIED_ACCEPTABLE"] * n, dtype=object)   # seg sets have no construction state
    return synthdata.LabeledCloud(np.asarray(points, dtype=np.float64),
                                  np.asarray(classes, dtype=object),
                                  states, np.asarray(element_ids, dtype=object), meta)


# --------------------------------------------------------------------------- S3DIS (3D)
def load_s3dis(root, *, areas) -> synthdata.LabeledCloud:
    """Parse S3DIS `Area_N/<room>/Annotations/<class>_<inst>.txt` (Nx6 XYZRGB) for the given areas.
    Per-point class comes from the annotation filename; element_ids are `<area>/<room>/<class>_<inst>` so a
    split by area (e.g. test on Area_5) leaks nothing."""
    root = pathlib.Path(root)
    pts, cls, eids = [], [], []
    m = LABEL_MAPS["s3dis"]
    for area in areas:
        adir = root / f"Area_{area}"
        for room in sorted(p for p in adir.glob("*") if p.is_dir()):
            for ann in sorted((room / "Annotations").glob("*.txt")):
                native = ann.stem.rsplit("_", 1)[0]            # "chair_1" -> "chair"
                arr = np.loadtxt(ann, usecols=(0, 1, 2))
                if arr.size == 0:
                    continue
                arr = np.atleast_2d(arr)
                pts.append(arr)
                cls.extend([m.get(native, "other")] * len(arr))
                eids.extend([f"{area}/{room.name}/{ann.stem}"] * len(arr))
    points = np.concatenate(pts, axis=0) if pts else np.empty((0, 3))
    return _labeled_cloud(points, cls, eids,
                          {"dataset": "s3dis", "areas": list(areas), "root": str(root)})


# --------------------------------------------------------------------------- Semantic3D (3D, pretrain)
def load_semantic3d(root, *, files) -> synthdata.LabeledCloud:
    """Parse Semantic3D `<name>.txt` (x y z intensity r g b) + `<name>.labels` (one class id per line).
    Coarse-mapped — pretraining backbone only (outdoor classes don't fit the construction vocab)."""
    root = pathlib.Path(root)
    pts, cls, eids = [], [], []
    m = LABEL_MAPS["semantic3d"]
    for name in files:
        xyz = np.loadtxt(root / f"{name}.txt", usecols=(0, 1, 2))
        lab = np.loadtxt(root / f"{name}.labels", dtype=int)
        xyz, lab = np.atleast_2d(xyz), np.atleast_1d(lab)
        keep = lab != 0                                        # 0 = unlabeled in Semantic3D
        pts.append(xyz[keep])
        cls.extend(m.get(int(v), "other") for v in lab[keep])
        eids.extend([name] * int(keep.sum()))
    points = np.concatenate(pts, axis=0) if pts else np.empty((0, 3))
    return _labeled_cloud(points, cls, eids, {"dataset": "semantic3d", "files": list(files)})


# --------------------------------------------------------------------------- SLABIM (BIM meshes, 3D)
def load_slabim_bim(root, *, storeys, density=2000) -> synthdata.LabeledCloud:
    """Sample SLABIM per-tag BIM meshes `<storey>/mesh/{walls,columns,floors,doors}.ply` into a labeled
    cloud (`density` points per mesh). Uses open3d when available; else falls back to the mesh vertices."""
    root = pathlib.Path(root)
    m = LABEL_MAPS["slabim"]
    pts, cls, eids = [], [], []
    for storey in storeys:
        mdir = root / storey / "mesh"
        for ply in sorted(mdir.glob("*.ply")):
            tag = ply.stem
            sampled = _sample_ply(ply, density)
            if len(sampled) == 0:
                continue
            pts.append(sampled)
            cls.extend([m.get(tag, "other")] * len(sampled))
            eids.extend([f"{storey}/{tag}"] * len(sampled))
    points = np.concatenate(pts, axis=0) if pts else np.empty((0, 3))
    return _labeled_cloud(points, cls, eids, {"dataset": "slabim", "storeys": list(storeys)})


def _sample_ply(path, density):
    try:
        import open3d as o3d
        mesh = o3d.io.read_triangle_mesh(str(path))
        if len(mesh.triangles) > 0:
            return np.asarray(mesh.sample_points_uniformly(int(density)).points)
        return np.asarray(mesh.vertices)
    except Exception:
        return _ply_vertices(path)                            # dependency-light fallback (vertices only)


def _ply_vertices(path):
    """Minimal ASCII-PLY vertex reader (fallback when open3d is absent)."""
    lines = pathlib.Path(path).read_text(errors="replace").splitlines()
    if not lines or not lines[0].lower().startswith("ply"):
        return np.empty((0, 3))
    n, start = 0, 0
    for i, ln in enumerate(lines):
        if ln.lower().startswith("format binary"):
            return np.empty((0, 3))                           # binary PLY → needs open3d; degrade, don't crash
        if ln.startswith("element vertex"):
            n = int(ln.split()[-1])
        if ln.strip() == "end_header":
            start = i + 1
            break
    rows = [list(map(float, ln.split()[:3])) for ln in lines[start:start + n] if ln.strip()]
    return np.array(rows, dtype=np.float64) if rows else np.empty((0, 3))


def slabim_registration_pairs(root, *, sessions):
    """(session, ground-truth pose-to-BIM path) pairs for the G4 / capture.register real-data eval.
    The session archives (`sensor_data/<session>.zip`) must be extracted first; inside, the GT poses are
    nested under per-map subdirs: `<session>/submap/pose_submap_to_bim.txt`, `<session>/map/
    pose_map_to_bim.txt`, `<session>/points/pose_frame_to_bim.txt` (submap is the one used for LiDAR→BIM
    registration). Prefers the submap pose."""
    root = pathlib.Path(root)
    out = []
    for s in sessions:
        sd = root / "sensor_data" / s
        cands = [sd / "submap" / "pose_submap_to_bim.txt", sd / "map" / "pose_map_to_bim.txt",
                 sd / "points" / "pose_frame_to_bim.txt"]
        pose = next((p for p in cands if p.exists()), None)
        out.append({"session": s, "dir": str(sd), "pose_to_bim": str(pose) if pose else None})
    return out


# --------------------------------------------------------------------------- HBD (2D, VIA polygons)
def load_hbd(root, *, split) -> list[dict]:
    """VIA-format json (keyed by `<filename><size>`) → normalized 2D records:
    `{image, regions:[{class, class_id, polygon:[(x,y),...]}]}`. `root` is a building dir like
    `HBD/27_Main Building`; `split` is one of train/val/test; both Exterior + Interior are merged."""
    from . import labels as _labels
    root = pathlib.Path(root)
    m = LABEL_MAPS["hbd"]
    records = []
    for facade in ("Exterior", "Interior"):
        sdir = root / facade / split
        if not sdir.exists():
            continue
        for jf in sdir.glob("*.json"):
            via = json.loads(jf.read_text(encoding="utf-8"))
            for entry in via.values():
                if "filename" not in entry:                   # malformed VIA entry → skip, don't crash
                    continue
                regions = []
                for rg in entry.get("regions", []):
                    sa, ra = rg.get("shape_attributes", {}), rg.get("region_attributes", {})
                    native = ra.get("ClassName")
                    if sa.get("name") != "polygon" or native is None:
                        continue
                    vocab = m.get(native, "other")
                    regions.append({"class": vocab, "class_id": _labels.encode(vocab),
                                    "native": native,      # raw HBD ClassName (the 2D G3 trainer keys on this)
                                    "polygon": list(zip(sa.get("all_points_x", []),
                                                        sa.get("all_points_y", [])))})
                records.append({"image": str(sdir / entry["filename"]), "facade": facade,
                                "split": split, "regions": regions})
    return records


def rasterize(record, shape) -> np.ndarray:
    """Rasterize a HBD record's polygons into an (H,W) class-id mask (background = labels.OTHER+1 → 0)."""
    from PIL import Image, ImageDraw
    img = Image.new("I", (shape[1], shape[0]), 0)
    draw = ImageDraw.Draw(img)
    for rg in record["regions"]:
        if len(rg["polygon"]) >= 3:
            draw.polygon([(int(x), int(y)) for x, y in rg["polygon"]], fill=int(rg["class_id"]) + 1)
    return np.array(img, dtype=np.int64)


# --------------------------------------------------------------------------- registry
DATASETS = {
    "s3dis": {"loader": load_s3dis, "modality": "3d", "default_root": r"H:\datasets\Stanford3dDataset_v1.2_Aligned_Version",
              "split": "by Area (test = Area_5)", "license": "academic, non-commercial (Stanford)",
              "citation": "Armeni et al. 2016 (S3DIS)", "use": "G2 3D semantic-seg (beat 0.2459 baseline)"},
    "semantic3d": {"loader": load_semantic3d, "modality": "3d", "default_root": r"H:\datasets\other",
                   "split": "by file/station", "license": "academic (CC BY-NC)",
                   "citation": "Hackel et al. 2017 (Semantic3D)", "use": "3D backbone pretraining only"},
    "slabim": {"loader": load_slabim_bim, "modality": "3d-bim", "default_root": r"H:\datasets\SLABIM\BIM",
               "split": "by storey", "license": "research (HKUST, ICRA 2025; arXiv 2502.16856)",
               "citation": "Huang et al. 2025 (SLABIM)", "use": "G4 scan-vs-BIM + capture.register real eval"},
    "hbd": {"loader": load_hbd, "modality": "2d", "default_root": r"H:\datasets\HBD",
            "split": "given train/val/test folders", "license": "research (HKU)",
            "citation": "HKU Building Dataset", "use": "G3 2D element segmentation"},
}
