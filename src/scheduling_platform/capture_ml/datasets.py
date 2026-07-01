# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Dataset adapter: synthdata.LabeledCloud → torch tensors for per-point segmentation. Splits reuse
synthdata.split (by element id, no leakage). Element ids are file-prefixed so multiple IFCs don't collide."""
from __future__ import annotations

import numpy as np
import torch
from scipy.spatial import cKDTree
from torch.utils.data import Dataset

from .. import synthdata
from . import labels as _labels


def build_corpus(ifc_paths, *, points_per_element=512, noise_sigma=0.0, seed=0) -> synthdata.LabeledCloud:
    """Synthesize a labeled point cloud from several IFC files and concatenate into one corpus. Element ids
    are prefixed with the file index so the no-leakage split can't be defeated by cross-file id collisions."""
    clouds = [synthdata.synthesize(p, points_per_element=points_per_element, noise_sigma=noise_sigma,
                                   seed=seed + i) for i, p in enumerate(ifc_paths)]
    clouds = [c for c in clouds if len(c) > 0]
    if not clouds:
        empty = np.empty((0, 3))
        return synthdata.LabeledCloud(empty, np.array([], dtype=object), np.array([], dtype=object),
                                      np.array([], dtype=object), {"engine": "capture_ml.build_corpus"})
    pts = np.concatenate([c.points for c in clouds], axis=0)
    classes = np.concatenate([c.classes for c in clouds])
    states = np.concatenate([c.states for c in clouds])
    eids = np.concatenate([np.array([f"{i}:{e}" for e in c.element_ids], dtype=object)
                           for i, c in enumerate(clouds)])
    return synthdata.LabeledCloud(pts, classes, states, eids,
                                  {"engine": "capture_ml.build_corpus", "ifc_paths": list(ifc_paths),
                                   "points_per_element": points_per_element, "seed": seed})


class PointCloudDataset(Dataset):
    """Yields (points[n,3] float32, labels[n] long) as spatially-coherent **kNN blocks** (a random seed
    point + its N nearest neighbours), each normalized to the unit sphere **locally** — the standard
    block formulation for point-cloud segmentation (local geometry + a few adjacent classes per sample).
    Training draws random seeds; eval tiles strided seeds for broad coverage. Deterministic per (seed, idx)."""

    def __init__(self, cloud, n_points, *, train=True, seed=0, samples=None):
        self.n_points = int(n_points)
        self.train = train
        self.seed = int(seed)
        self.points = np.asarray(cloud.points, dtype=np.float32)
        self.labels = np.array([_labels.encode(c) for c in cloud.classes], dtype=np.int64)
        self.n = len(self.points)
        self._tree = cKDTree(self.points) if self.n else None
        if train:
            self._len = int(samples) if samples else max(1, self.n // self.n_points)
        else:                                                # strided seed points → broad eval coverage
            n_blocks = max(1, self.n // self.n_points + 1)
            step = max(1, self.n // n_blocks)
            self._seeds = list(range(0, self.n, step)) or [0]
            self._len = len(self._seeds)

    def __len__(self):
        return self._len

    def _block(self, seed_idx):
        assert self._tree is not None                        # only called when self.n > 0
        k = min(self.n_points, self.n)
        idx = np.atleast_1d(self._tree.query(self.points[seed_idx], k=k)[1])
        if len(idx) < self.n_points:                         # pad small clouds by repetition
            pad = np.random.default_rng(self.seed + seed_idx).choice(
                idx, size=self.n_points - len(idx), replace=True)
            idx = np.concatenate([idx, pad])
        return idx

    def __getitem__(self, idx):
        if self.n == 0:
            return torch.zeros(self.n_points, 3), torch.zeros(self.n_points, dtype=torch.long)
        rng = np.random.default_rng(self.seed + idx)
        seed_idx = int(rng.integers(self.n)) if self.train else self._seeds[idx]
        sel = self._block(seed_idx)
        block = self.points[sel]
        center = block.mean(axis=0)
        scale = float(np.abs(block - center).max()) or 1.0    # local unit-sphere normalization
        pts = ((block - center) / scale).astype(np.float32)
        return torch.from_numpy(pts), torch.from_numpy(self.labels[sel])
