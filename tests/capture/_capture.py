"""Helpers for the reality-capture mapping tests.

SYNTHETIC, deterministic point clouds (known ground-truth transform + element surface sampling) so the
pipeline-logic tests are fast/offline/CI-gating. Mirrors the canonical ModelElement/LocationZone/
ElementActivityMap/ProgressObservation entities without touching the DB. The public-data accuracy run
lives in the opt-in `slow` test and reads real fixtures from tests/fixtures/scan/ (see its SOURCES.md).
"""
from __future__ import annotations

import datetime as dt

import numpy as np

EPOCH_TS = dt.datetime(2026, 6, 15, 9, 0)


def corner_cloud(n: int = 2000, seed: int = 0) -> np.ndarray:
    """A floor+wall 'corner' so registration is well-constrained in all three axes (like the probe)."""
    rng = np.random.default_rng(seed)
    u, v = rng.uniform(0, 1, n), rng.uniform(0, 1, n)
    floor = np.column_stack([u, v, np.zeros(n)])
    wall = np.column_stack([u, np.zeros(n), v])
    return np.vstack([floor, wall])


def rotation_xyz(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, cy, cz = np.cos([rx, ry, rz])
    sx, sy, sz = np.sin([rx, ry, rz])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def apply_transform(pts: np.ndarray, R: np.ndarray, t: np.ndarray, noise: float = 0.0,
                    seed: int = 1) -> np.ndarray:
    out = pts @ R.T + t
    if noise:
        out = out + np.random.default_rng(seed).normal(0, noise, pts.shape)
    return out


def plane_grid(nx: int = 20, ny: int = 20, size: float = 1.0, z: float = 0.0) -> np.ndarray:
    """A regularly sampled planar element surface (the 'expected sampled surface' for coverage)."""
    xs = np.linspace(0, size, nx)
    ys = np.linspace(0, size, ny)
    gx, gy = np.meshgrid(xs, ys)
    return np.column_stack([gx.ravel(), gy.ravel(), np.full(gx.size, z)])


def covered_scene(element_pts: np.ndarray, fraction: float = 1.0, noise: float = 0.001,
                  seed: int = 2) -> np.ndarray:
    """A captured scene that observes `fraction` of an element's surface (grid spacing > tau, so the
    coverage equals the observed fraction deterministically)."""
    rng = np.random.default_rng(seed)
    k = max(1, int(round(len(element_pts) * fraction)))
    take = element_pts[:k]
    return take + rng.normal(0, noise, take.shape)
