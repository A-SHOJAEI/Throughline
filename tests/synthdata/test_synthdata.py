"""G1 synthetic-from-BIM data factory — render LABELED point clouds from public IFC models: each point
carries its element's IFC class + a construction-state label, with controllable sensor noise / occlusion /
partial coverage, and leakage-free train/val/test splits. The redistributable backbone for the Phase G CV
models (ADR 0004). Offline + deterministic; no torch, no signed data.

RED until scheduling_platform.synthdata exists.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pytest

from scheduling_platform import synthdata

# The factory tessellates IFC via ifcopenshell (the import/capture extra) — skip cleanly on a lean lane,
# matching the codebase convention (tests/capture importorskip("open3d")).
pytest.importorskip("ifcopenshell")

pytestmark = pytest.mark.contract

IFC = (pathlib.Path(__file__).resolve().parents[1]
       / "fixtures/ifc/IFC 4.0.2.1 (IFC 4)/PCERT-Sample-Scene/Building-Structural.ifc")

# A unit square in the z=0 plane (two triangles) for exact surface-adherence checks.
SQUARE_V = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
SQUARE_F = np.array([[0, 1, 2], [0, 2, 3]], dtype=int)


# --------------------------------------------------------------------------- surface sampling
def test_sampled_points_lie_on_the_mesh_surface():
    pts = synthdata.sample_surface(SQUARE_V, SQUARE_F, 600, seed=0)
    assert pts.shape == (600, 3)
    assert np.isfinite(pts).all()
    assert np.allclose(pts[:, 2], 0.0, atol=1e-9)                      # on the z=0 plane
    assert (pts[:, 0] >= -1e-9).all() and (pts[:, 0] <= 1 + 1e-9).all()
    assert (pts[:, 1] >= -1e-9).all() and (pts[:, 1] <= 1 + 1e-9).all()


def test_sample_surface_is_deterministic():
    a = synthdata.sample_surface(SQUARE_V, SQUARE_F, 200, seed=7)
    b = synthdata.sample_surface(SQUARE_V, SQUARE_F, 200, seed=7)
    assert np.array_equal(a, b)


def test_sample_surface_empty_for_nonpositive_or_faceless():
    assert synthdata.sample_surface(SQUARE_V, SQUARE_F, 0, seed=0).shape == (0, 3)
    assert synthdata.sample_surface(SQUARE_V, np.empty((0, 3), dtype=int), 10, seed=0).shape == (0, 3)


def test_sample_surface_handles_a_degenerate_zero_area_mesh():
    # three collinear points → zero area; must not divide-by-zero, returns finite points
    degen_v = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], dtype=float)
    degen_f = np.array([[0, 1, 2]], dtype=int)
    pts = synthdata.sample_surface(degen_v, degen_f, 5, seed=0)
    assert len(pts) == 5 and np.isfinite(pts).all()


# --------------------------------------------------------------------------- synthesize from real IFC
def test_synthesize_produces_a_multiclass_labeled_cloud():
    cloud = synthdata.synthesize(str(IFC), points_per_element=128, state="concrete", seed=0)
    assert len(cloud.points) > 0 and cloud.points.shape[1] == 3
    assert len(cloud.classes) == len(cloud.points) == len(cloud.states) == len(cloud.element_ids)
    classes = set(cloud.classes)
    assert {"IfcBeam", "IfcWall"} <= classes                          # the structural model has these
    assert set(cloud.states) == {"concrete"}                          # constant state labels every point


def test_labels_round_trip_per_element():
    cloud = synthdata.synthesize(str(IFC), points_per_element=64, state="rebar", seed=1)
    # each element id maps to exactly one (class, state)
    by_el: dict = {}
    for eid, cls, st in zip(cloud.element_ids, cloud.classes, cloud.states):
        by_el.setdefault(eid, set()).add((cls, st))
    assert all(len(v) == 1 for v in by_el.values()), "an element's points must share one class+state"
    assert len(by_el) >= 3                                            # several distinct elements


def test_state_callable_controls_the_distribution():
    def state_of(ifc_class: str) -> str:
        return "framing" if ifc_class == "IfcBeam" else "drywall"
    cloud = synthdata.synthesize(str(IFC), points_per_element=64, state=state_of, seed=0)
    for cls, st in zip(cloud.classes, cloud.states):
        assert st == ("framing" if cls == "IfcBeam" else "drywall")


def test_noise_occlusion_and_coverage_are_controllable():
    clean = synthdata.synthesize(str(IFC), points_per_element=128, noise_sigma=0.0, seed=0)
    noisy = synthdata.synthesize(str(IFC), points_per_element=128, noise_sigma=0.05, seed=0)
    # noise perturbs the points (same seed/sampling → comparable count) without changing labels
    assert len(noisy.points) == len(clean.points)
    assert not np.allclose(noisy.points, clean.points)

    occluded = synthdata.synthesize(str(IFC), points_per_element=128, occlusion=0.5, seed=0)
    assert 0 < len(occluded.points) < len(clean.points)              # ~half dropped, never invented

    covered = synthdata.synthesize(str(IFC), points_per_element=128, coverage=0.5, seed=0)
    assert len(set(covered.element_ids)) < len(set(clean.element_ids))


def test_synthesize_is_deterministic():
    a = synthdata.synthesize(str(IFC), points_per_element=64, noise_sigma=0.02, seed=3)
    b = synthdata.synthesize(str(IFC), points_per_element=64, noise_sigma=0.02, seed=3)
    assert np.array_equal(a.points, b.points)
    assert list(a.classes) == list(b.classes) and list(a.states) == list(b.states)


# --------------------------------------------------------------------------- splits (no leakage)
def test_full_occlusion_keeps_at_least_one_point():
    cloud = synthdata.synthesize(str(IFC), points_per_element=64, occlusion=1.0, seed=0)
    assert len(cloud.points) >= 1                                     # never returns an empty cloud

def test_empty_cloud_when_no_points_requested():
    cloud = synthdata.synthesize(str(IFC), points_per_element=0, seed=0)
    assert len(cloud) == 0 and cloud.provenance["points_per_element"] == 0


def test_split_has_no_element_leakage():
    cloud = synthdata.synthesize(str(IFC), points_per_element=64, seed=0)
    parts = synthdata.split(cloud, ratios=(0.7, 0.15, 0.15), seed=0)
    sets = {k: set(v.element_ids) for k, v in parts.items()}
    assert set(parts) == {"train", "val", "test"}
    # pairwise disjoint by element id, and together they cover every element
    assert sets["train"] & sets["val"] == set()
    assert sets["train"] & sets["test"] == set()
    assert sets["val"] & sets["test"] == set()
    assert sets["train"] | sets["val"] | sets["test"] == set(cloud.element_ids)
