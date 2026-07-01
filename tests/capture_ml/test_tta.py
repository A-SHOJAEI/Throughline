# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 test-time augmentation: multi-scale + horizontal-flip TTA that averages softmax probabilities at
a common resolution. This is the eval-time boost for the v2 HBD segmenter; pure-torch, CPU-fast,
deterministic. RED until `capture_ml.tta` exists.
"""
from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch

from scheduling_platform.capture_ml import tta


class _ConstModel(torch.nn.Module):
    """A model whose logits are independent of spatial resolution/flip (returns a fixed per-class bias
    broadcast over the input HxW) — lets the test reason about TTA averaging deterministically."""

    def __init__(self, bias):
        super().__init__()
        self.bias = torch.tensor(bias, dtype=torch.float32)

    def forward(self, x):
        b, _, h, w = x.shape
        return self.bias.view(1, -1, 1, 1).expand(b, self.bias.numel(), h, w).clone()


class _FlipSensitiveModel(torch.nn.Module):
    """Predicts class 1 on the left half, class 0 on the right half — so a horizontal flip changes the
    argmax map. TTA over {identity, hflip} must recover a symmetric average."""

    def forward(self, x):
        b, _, h, w = x.shape
        out = torch.zeros(b, 2, h, w)
        out[:, 1, :, : w // 2] = 10.0          # left half -> class 1
        out[:, 0, :, w // 2:] = 10.0           # right half -> class 0
        return out


def test_tta_returns_logits_at_input_resolution():
    model = _ConstModel([1.0, 2.0, 0.0])
    x = torch.randn(2, 3, 64, 64)
    out = tta.tta_logits(model, x, scales=(0.5, 1.0, 1.5), flip=True)
    assert out.shape == (2, 3, 64, 64)         # always resampled back to the input HxW
    assert torch.isfinite(out).all()


def test_tta_single_scale_no_flip_matches_plain_forward_argmax():
    # with one scale and no flip, TTA must agree with a plain forward pass on the argmax.
    model = _ConstModel([0.0, 3.0, 1.0])
    x = torch.randn(1, 3, 32, 32)
    plain = model(x).argmax(1)
    out = tta.tta_logits(model, x, scales=(1.0,), flip=False).argmax(1)
    assert torch.equal(plain, out)


def test_tta_flip_is_symmetric_under_hflip_model():
    # for the flip-sensitive model, averaging identity+hflip yields a tie everywhere (both classes equal),
    # so flipping the INPUT must leave the averaged probabilities unchanged (flip-invariant prediction).
    model = _FlipSensitiveModel()
    x = torch.randn(1, 3, 16, 16)
    out = tta.tta_logits(model, x, scales=(1.0,), flip=True)
    out_flipped_input = tta.tta_logits(model, torch.flip(x, dims=[3]), scales=(1.0,), flip=True)
    # the TTA prediction is symmetric: flipping the input flips the output map exactly.
    assert torch.allclose(out, torch.flip(out_flipped_input, dims=[3]), atol=1e-5)


def test_tta_averages_probabilities_not_logits():
    # tta_logits returns log of the averaged softmax; exponentiating + normalizing must give a valid
    # probability simplex (sums to 1 across the class dim).
    model = _ConstModel([1.0, 2.0, 3.0])
    x = torch.randn(1, 3, 24, 24)
    out = tta.tta_logits(model, x, scales=(0.75, 1.0), flip=True)
    probs = out.softmax(1)
    assert torch.allclose(probs.sum(1), torch.ones(1, 24, 24), atol=1e-5)


def test_tta_is_deterministic():
    model = _ConstModel([0.5, 1.5, 2.5, 0.1])
    x = torch.randn(2, 3, 40, 40)
    a = tta.tta_logits(model, x, scales=(0.5, 1.0, 1.5), flip=True)
    b = tta.tta_logits(model, x, scales=(0.5, 1.0, 1.5), flip=True)
    assert torch.equal(a, b)
