# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 segmentation losses (docs/specs/capture-ml-harness.md, v2 enhancement).

The capture2d-hbd-v1 baseline used plain cross-entropy + a 0.4-weighted aux head and badly under-segmented
the rare/thin classes (Door F1 0.20, Beam 0.25). These losses are the fix:

- `class_weights_from_counts` — inverse-frequency class weights (mean-normalized to ~1, capped) so a rare
  class like Door is up-weighted instead of swamped by Wall/Window pixels.
- `focal_loss` — focuses the gradient on hard pixels (down-weights confident-correct background), with
  optional per-class weights; gamma=0 reduces to (optionally weighted) cross-entropy.
- `dice_loss` — a soft, region-overlap (F1-surrogate) loss that is robust to class imbalance for the
  thin foreground shapes (windows/doors/beams).
- `build_loss` — assembles the trainer's loss (`ce` | `focal` | `dice` | `focal_dice`) from a name.

All operate on logits `(B, C, H, W)` and integer targets `(B, H, W)` in `[0, C)`. Pure torch, CPU- and
CUDA-runnable, deterministic.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F


def class_weights_from_counts(counts, *, max_weight: float = 8.0, min_weight: float | None = None,
                              power: float = 1.0, smoothing: float = 1.0) -> torch.Tensor:
    """Inverse-frequency class weights from per-class pixel/region counts.

    weight_c ∝ (1 / (count_c + smoothing))**power; normalized so the mean weight is 1.0 (keeps the loss
    scale comparable to unweighted CE). `power < 1` (e.g. 0.5 = sqrt-inverse-frequency) SOFTENS the
    balancing so the dominant classes (background/Wall/Ceiling, which carry the bulk of HBD pixels) are
    not abandoned while the rare/thin classes (Door at ~0.01% of pixels, Window ~0.5%) are still lifted.
    `min_weight` floors the weights (keeps a dominant class from collapsing to ~0), `max_weight` caps
    them (keeps an extremely rare class from blowing up). A zero count yields a large-but-finite weight
    (no inf/nan)."""
    counts = torch.as_tensor(counts, dtype=torch.float32)
    inv = (1.0 / (counts + float(smoothing))) ** float(power)
    w = inv / inv.mean()                      # mean-normalize to ~1
    if min_weight is not None:
        w = torch.clamp(w, min=float(min_weight))
    if max_weight is not None:
        w = torch.clamp(w, max=float(max_weight))
    return w


def focal_loss(logits, target, *, gamma: float = 2.0, weight=None, ignore_index: int = -100,
               reduction: str = "mean") -> torch.Tensor:
    """Multi-class focal loss over `(B, C, H, W)` logits and `(B, H, W)` integer targets.

    FL = weight_c * (1 - p_t)^gamma * (-log p_t), with p_t the softmax prob of the true class. gamma=0
    reduces to (weighted) cross-entropy. `weight` is an optional `(C,)` per-class weight tensor."""
    if weight is not None:
        weight = torch.as_tensor(weight, dtype=logits.dtype, device=logits.device)
    # per-pixel CE (no reduction) already folds in the class weights; recover p_t via exp(-ce_unweighted).
    ce = F.cross_entropy(logits, target, weight=weight, ignore_index=ignore_index, reduction="none")
    logp = F.log_softmax(logits, dim=1)
    valid = target != ignore_index
    safe_target = torch.where(valid, target, torch.zeros_like(target))
    logp_t = logp.gather(1, safe_target.unsqueeze(1)).squeeze(1)     # (B,H,W) log p_t
    pt = logp_t.exp().clamp(min=1e-6, max=1.0)
    focal = (1.0 - pt).pow(gamma) * ce
    focal = torch.where(valid, focal, torch.zeros_like(focal))
    if reduction == "none":
        return focal
    denom = valid.sum().clamp(min=1)
    return focal.sum() / denom if reduction == "mean" else focal.sum()


def dice_loss(logits, target, *, ignore_index: int = -100, smooth: float = 1.0,
              include_background: bool = True) -> torch.Tensor:
    """Soft multi-class Dice loss (1 - mean per-class Dice over the softmax probabilities).

    Robust to the heavy fg/bg imbalance for thin elements. `include_background=False` drops class 0 from
    the mean (background is class 0 in the HBD vocab)."""
    num_classes = logits.shape[1]
    probs = F.softmax(logits, dim=1)
    valid = (target != ignore_index)
    safe_target = torch.where(valid, target, torch.zeros_like(target))
    onehot = F.one_hot(safe_target, num_classes).permute(0, 3, 1, 2).to(probs.dtype)
    onehot = onehot * valid.unsqueeze(1)                  # zero-out ignored pixels in the target
    probs = probs * valid.unsqueeze(1)
    dims = (0, 2, 3)
    inter = (probs * onehot).sum(dims)
    card = probs.sum(dims) + onehot.sum(dims)
    dice = (2.0 * inter + smooth) / (card + smooth)        # (C,)
    if not include_background and num_classes > 1:
        dice = dice[1:]
    return 1.0 - dice.mean()


def build_loss(name: str, *, num_classes: int, class_weights=None, focal_gamma: float = 2.0,
               dice_weight: float = 1.0, dice_include_background: bool = False,
               ignore_index: int = -100):
    """Return a callable `loss(logits, target) -> scalar` for one of: `ce`, `focal`, `dice`, `focal_dice`.

    `focal_dice` (the v2 default) sums focal CE + `dice_weight` * Dice — the combination that best lifts
    the thin/rare classes. `class_weights` is an optional `(C,)` tensor applied to the CE/focal term."""
    name = str(name).lower()
    if class_weights is not None:
        class_weights = torch.as_tensor(class_weights, dtype=torch.float32)

    if name == "ce":
        def _loss(logits, target):
            w = class_weights.to(logits.device) if class_weights is not None else None
            return F.cross_entropy(logits, target, weight=w, ignore_index=ignore_index)
        return _loss

    if name == "focal":
        def _loss(logits, target):
            w = class_weights.to(logits.device) if class_weights is not None else None
            return focal_loss(logits, target, gamma=focal_gamma, weight=w, ignore_index=ignore_index)
        return _loss

    if name == "dice":
        def _loss(logits, target):
            return dice_loss(logits, target, ignore_index=ignore_index,
                             include_background=dice_include_background)
        return _loss

    if name == "focal_dice":
        def _loss(logits, target):
            w = class_weights.to(logits.device) if class_weights is not None else None
            fl = focal_loss(logits, target, gamma=focal_gamma, weight=w, ignore_index=ignore_index)
            dl = dice_loss(logits, target, ignore_index=ignore_index,
                           include_background=dice_include_background)
            return fl + float(dice_weight) * dl
        return _loss

    raise ValueError(f"unknown loss {name!r}; choose from ce|focal|dice|focal_dice")
