# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A compact PointNet-style point-cloud segmenter (pure torch). Shared per-point MLP → global max-pool →
per-point concat → segmentation head. Small, seeded, CPU- and CUDA-runnable. The baseline backbone;
stronger backbones (Point Transformer V3 / sparse-conv) fold in behind the `capture-ml` extra later."""
from __future__ import annotations

import torch
import torch.nn as nn


class PointNetSeg(nn.Module):
    def __init__(self, num_classes: int, dim: int = 3, feat: int = 128):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(dim, 64), nn.ReLU(),
            nn.Linear(64, 128), nn.ReLU(),
            nn.Linear(128, feat), nn.ReLU(),
        )
        self.head = nn.Sequential(
            nn.Linear(feat * 2, 128), nn.ReLU(),
            nn.Linear(128, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: (B, N, dim) → per-point logits (B, N, num_classes)."""
        f = self.encoder(x)                                  # (B, N, feat)
        g = f.max(dim=1, keepdim=True).values                # (B, 1, feat) — permutation-invariant global
        h = torch.cat([f, g.expand(-1, f.shape[1], -1)], dim=-1)
        return self.head(h)
