# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G1 synthetic-from-BIM data factory — render LABELED point clouds from public IFC models (ADR 0004).

Each IFC product's tessellated mesh is sampled into points tagged with its semantic class
(IfcWall/Slab/Column/Beam/Footing/Pipe/Duct…) and a construction-state label
(formwork→rebar→concrete→framing→MEP-rough→drywall→finish). Sensor noise, occlusion, and partial coverage
are injected so the corpus resembles real capture. Unlimited + label-perfect + tied to the same ontology
as the `element_activity_map`, this is the redistributable backbone the Phase G CV models pretrain on
before fine-tuning on real scans (S3DIS/ScanNet/SLABIM — opt-in, blocker-logged). No torch; deterministic.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

# The construction-state progression (ordinal-ordered) — the state label axis for the detector.
CONSTRUCTION_STATES = ("formwork", "rebar", "concrete", "framing", "mep_rough", "drywall", "finish")
STATE_INDEX = {s: i for i, s in enumerate(CONSTRUCTION_STATES)}


@dataclass
class LabeledCloud:
    points: np.ndarray            # (N,3) float
    classes: np.ndarray           # (N,) str — the source IFC class per point
    states: np.ndarray            # (N,) str — the construction-state label per point
    element_ids: np.ndarray       # (N,) str — the source IFC GUID per point
    provenance: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.points)


def sample_surface(verts: np.ndarray, faces: np.ndarray, n: int, *, seed: int = 0) -> np.ndarray:
    """Area-weighted uniform sampling of `n` points on a triangle mesh surface (each point lies on a
    face). Deterministic for a given seed."""
    verts = np.asarray(verts, dtype=float)
    faces = np.asarray(faces, dtype=int)
    if n <= 0 or len(faces) == 0:
        return np.empty((0, 3), dtype=float)
    rng = np.random.default_rng(seed)
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)
    total = areas.sum()
    if total <= 0:                                            # degenerate (zero-area) mesh: collapse to a
        return np.repeat(v0[:1], n, axis=0) if len(v0) else np.empty((0, 3), dtype=float)  # single point
    tri = rng.choice(len(faces), size=n, p=areas / total)
    # uniform barycentric coordinates (reflect to stay inside the triangle)
    u = rng.random(n)
    w = rng.random(n)
    over = u + w > 1.0
    u[over], w[over] = 1.0 - u[over], 1.0 - w[over]
    a = v0[tri]
    return a + u[:, None] * (v1[tri] - a) + w[:, None] * (v2[tri] - a)


def _tessellate(ifc_path: str):
    """Yield (guid, ifc_class, verts, faces) for every IFC product with renderable geometry."""
    import ifcopenshell
    import ifcopenshell.geom

    f = ifcopenshell.open(ifc_path)
    settings = ifcopenshell.geom.settings()
    try:
        settings.set("use-world-coords", True)
    except Exception:                                         # older/newer flag name — world coords default
        pass
    for product in f.by_type("IfcProduct"):
        if getattr(product, "Representation", None) is None:
            continue
        try:
            shape = ifcopenshell.geom.create_shape(settings, product)
        except Exception:
            continue                                          # non-tessellatable product — skip
        verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
        faces = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
        if len(verts) == 0 or len(faces) == 0:
            continue
        yield (product.GlobalId, product.is_a(), verts, faces)


def synthesize(ifc_path: str, *, points_per_element: int = 512, state="concrete", noise_sigma: float = 0.0,
               occlusion: float = 0.0, coverage: float = 1.0, seed: int = 0) -> LabeledCloud:
    """Render a labeled point cloud from an IFC model. `state` is a constant label or a
    `callable(ifc_class)->state`. `noise_sigma` adds Gaussian sensor noise; `occlusion` drops a fraction of
    points; `coverage` keeps a fraction of the elements. Deterministic per seed."""
    rng = np.random.default_rng(seed)
    elements = list(_tessellate(ifc_path))

    if coverage < 1.0 and elements:                           # partial coverage — keep a subset of elements
        keep_n = max(1, int(round(len(elements) * coverage)))
        idx = np.sort(rng.choice(len(elements), size=keep_n, replace=False))
        elements = [elements[i] for i in idx]

    pts_list, cls_list, st_list, eid_list = [], [], [], []
    for i, (guid, ifc_class, verts, faces) in enumerate(elements):
        p = sample_surface(verts, faces, points_per_element, seed=seed + i + 1)
        if len(p) == 0:
            continue
        st = state(ifc_class) if callable(state) else state
        pts_list.append(p)
        cls_list.append(np.full(len(p), ifc_class, dtype=object))
        st_list.append(np.full(len(p), st, dtype=object))
        eid_list.append(np.full(len(p), guid, dtype=object))

    if not pts_list:
        empty = np.empty((0, 3))
        return LabeledCloud(empty, np.array([], dtype=object), np.array([], dtype=object),
                            np.array([], dtype=object), _prov(ifc_path, points_per_element, noise_sigma,
                                                              occlusion, coverage, seed))
    points = np.concatenate(pts_list, axis=0)
    classes = np.concatenate(cls_list)
    states = np.concatenate(st_list)
    element_ids = np.concatenate(eid_list)

    if noise_sigma > 0:
        points = points + rng.normal(0.0, noise_sigma, size=points.shape)

    if occlusion > 0 and len(points):                         # drop a fraction of points (never invent)
        keep_mask = rng.random(len(points)) >= occlusion
        if not keep_mask.any():                               # guarantee a non-empty cloud
            keep_mask[rng.integers(len(points))] = True
        points, classes, states, element_ids = (
            points[keep_mask], classes[keep_mask], states[keep_mask], element_ids[keep_mask])

    return LabeledCloud(points, classes, states, element_ids,
                        _prov(ifc_path, points_per_element, noise_sigma, occlusion, coverage, seed))


def _prov(ifc_path, ppe, noise, occ, cov, seed) -> dict:
    return {"engine": "scheduling_platform.synthdata", "ifc": str(ifc_path), "points_per_element": ppe,
            "noise_sigma": noise, "occlusion": occ, "coverage": cov, "seed": seed,
            "states": list(CONSTRUCTION_STATES)}


def split(cloud: LabeledCloud, *, ratios=(0.7, 0.15, 0.15), seed: int = 0) -> dict:
    """Partition a cloud into train/val/test BY ELEMENT ID (no element leaks across splits)."""
    rng = np.random.default_rng(seed)
    ids = list(dict.fromkeys(cloud.element_ids.tolist()))     # unique, order-preserving
    rng.shuffle(ids)
    n = len(ids)
    n_train = int(round(n * ratios[0]))
    n_val = int(round(n * ratios[1]))
    # assign the remainder to test so the three sets always cover every element
    assign = {"train": set(ids[:n_train]), "val": set(ids[n_train:n_train + n_val]),
              "test": set(ids[n_train + n_val:])}
    out = {}
    for name, idset in assign.items():
        mask = np.array([eid in idset for eid in cloud.element_ids], dtype=bool)
        out[name] = LabeledCloud(cloud.points[mask], cloud.classes[mask], cloud.states[mask],
                                 cloud.element_ids[mask], {**cloud.provenance, "split": name})
    return out
