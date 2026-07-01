# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 segmentation losses: class-balanced / focal / dice losses that fix the Door under-segmentation
seen in capture2d-hbd-v1 (Door F1 0.20). Pure-torch, CPU-fast, deterministic. RED until
`capture_ml.seg_losses` exists.

These are reusable training primitives (the new behaviour the v2 trainer depends on), so per the TDD
workflow they get failing tests FIRST. The losses operate on logits `(B, C, H, W)` and integer targets
`(B, H, W)` in `[0, C)`, matching torchvision/transformers segmentation output conventions.
"""
from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch

from scheduling_platform.capture_ml import seg_losses


# --------------------------------------------------------------------------- class weights
def test_class_weights_from_counts_are_inverse_frequency_normalized():
    # a rare class must get a LARGER weight than a frequent one (the whole point of balancing Door).
    counts = torch.tensor([100.0, 100.0, 1.0])      # class 2 is rare
    w = seg_losses.class_weights_from_counts(counts)
    assert w.shape == (3,)
    assert torch.all(w > 0)
    assert w[2] > w[0] and w[2] > w[1]              # rare class up-weighted
    # normalized so the mean weight is ~1 (keeps the loss scale comparable to unweighted CE)
    assert float(w.mean()) == pytest.approx(1.0, abs=1e-5)


def test_class_weights_handle_zero_count_without_inf():
    # a class absent from the train split (count 0) must not produce inf/nan weights.
    counts = torch.tensor([10.0, 0.0, 5.0])
    w = seg_losses.class_weights_from_counts(counts)
    assert torch.isfinite(w).all()
    assert torch.all(w > 0)


def test_class_weights_capped_to_avoid_blowup():
    # an extremely rare class would otherwise get an enormous weight; a cap keeps training stable.
    counts = torch.tensor([1_000_000.0, 1.0])
    w = seg_losses.class_weights_from_counts(counts, max_weight=10.0)
    assert float(w.max()) <= 10.0 + 1e-6


def test_class_weights_power_softens_balancing():
    # `power < 1` (e.g. sqrt) must SOFTEN the up/down-weighting vs pure inverse-frequency: the dominant
    # class is less suppressed and the rare class less amplified. This keeps the majority classes
    # (background/Wall) from being abandoned while still lifting Door/Window.
    counts = torch.tensor([1000.0, 10.0])           # class 0 dominant, class 1 rare
    hard = seg_losses.class_weights_from_counts(counts, power=1.0, max_weight=1e9)
    soft = seg_losses.class_weights_from_counts(counts, power=0.5, max_weight=1e9)
    # the weight RATIO (rare/dominant) shrinks under sqrt power
    assert (soft[1] / soft[0]) < (hard[1] / hard[0])
    assert soft[0] > hard[0]                         # dominant class less suppressed


def test_class_weights_min_weight_floor():
    # a floor keeps a dominant class from collapsing to ~0 weight (so it is still learned).
    counts = torch.tensor([1_000_000.0, 1.0])
    w = seg_losses.class_weights_from_counts(counts, min_weight=0.3, max_weight=8.0)
    assert float(w.min()) >= 0.3 - 1e-6


# --------------------------------------------------------------------------- focal loss
def test_focal_loss_runs_and_is_finite():
    torch.manual_seed(0)
    logits = torch.randn(2, 4, 8, 8, requires_grad=True)
    target = torch.randint(0, 4, (2, 8, 8))
    loss = seg_losses.focal_loss(logits, target, gamma=2.0)
    assert loss.ndim == 0 and torch.isfinite(loss)
    loss.backward()
    assert logits.grad is not None and torch.isfinite(logits.grad).all()


def test_focal_loss_downweights_easy_examples():
    # for a confident-correct prediction, focal (gamma>0) loss must be strictly below plain CE.
    target = torch.zeros(1, 4, 4, dtype=torch.long)
    logits = torch.full((1, 3, 4, 4), -5.0)
    logits[:, 0] = 5.0                              # very confident & correct on class 0
    ce = seg_losses.focal_loss(logits, target, gamma=0.0)       # gamma 0 == cross-entropy
    fl = seg_losses.focal_loss(logits, target, gamma=2.0)
    assert float(fl) < float(ce)                    # easy example downweighted


def test_focal_loss_respects_class_weights():
    # up-weighting the (wrongly predicted) target class must increase the loss.
    target = torch.zeros(1, 4, 4, dtype=torch.long)
    logits = torch.zeros(1, 3, 4, 4)
    logits[:, 1] = 3.0                              # wrong (predicts class 1, truth is 0)
    base = seg_losses.focal_loss(logits, target, gamma=0.0)
    up = seg_losses.focal_loss(logits, target, gamma=0.0,
                               weight=torch.tensor([5.0, 1.0, 1.0]))
    assert float(up) > float(base)


# --------------------------------------------------------------------------- dice loss
def test_dice_loss_zero_for_perfect_prediction():
    target = torch.randint(0, 3, (2, 6, 6))
    onehot = torch.nn.functional.one_hot(target, 3).permute(0, 3, 1, 2).float()
    logits = (onehot - 0.5) * 50.0                  # near one-hot logits == perfect softmax
    loss = seg_losses.dice_loss(logits, target)
    assert float(loss) < 0.05                        # ~0 for a perfect prediction


def test_dice_loss_high_for_wrong_prediction():
    target = torch.zeros(1, 6, 6, dtype=torch.long)
    logits = torch.zeros(1, 3, 6, 6)
    logits[:, 2] = 50.0                              # predicts class 2 everywhere, truth all class 0
    loss = seg_losses.dice_loss(logits, target)
    assert float(loss) > 0.5                         # large dice loss for a fully-wrong prediction


# --------------------------------------------------------------------------- combined builder
def test_build_loss_combines_ce_and_dice_and_is_callable():
    torch.manual_seed(0)
    logits = torch.randn(2, 5, 8, 8, requires_grad=True)
    target = torch.randint(0, 5, (2, 8, 8))
    lossfn = seg_losses.build_loss("focal_dice", num_classes=5,
                                   class_weights=torch.ones(5), focal_gamma=2.0, dice_weight=1.0)
    loss = lossfn(logits, target)
    assert loss.ndim == 0 and torch.isfinite(loss)
    loss.backward()
    assert torch.isfinite(logits.grad).all()


def test_build_loss_plain_ce_matches_torch_cross_entropy():
    torch.manual_seed(1)
    logits = torch.randn(2, 4, 5, 5)
    target = torch.randint(0, 4, (2, 5, 5))
    lossfn = seg_losses.build_loss("ce", num_classes=4)
    expect = torch.nn.functional.cross_entropy(logits, target)
    assert float(lossfn(logits, target)) == pytest.approx(float(expect), abs=1e-5)


def test_build_loss_rejects_unknown_name():
    with pytest.raises(ValueError):
        seg_losses.build_loss("not_a_loss", num_classes=3)
