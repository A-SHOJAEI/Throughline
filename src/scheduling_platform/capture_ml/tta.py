# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 test-time augmentation (docs/specs/capture-ml-harness.md, v2 enhancement).

Multi-scale + horizontal-flip TTA for the HBD segmenter's eval. For each scale the input is bilinearly
resized, run through the model, softmax-ed, and resampled back to the input HxW; the (optionally also
flipped) probability maps are AVERAGED, and the log of the average is returned as logits so the caller can
keep argmax-ing as usual. Averaging probabilities (not logits) is the standard, calibration-correct TTA.

Pure torch, deterministic, CPU- and CUDA-runnable.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F


@torch.no_grad()
def tta_logits(model, x, *, scales=(0.75, 1.0, 1.25), flip: bool = True) -> torch.Tensor:
    """Average softmax probabilities over `scales` (× optional hflip) and return log-probs at the input
    resolution as `(B, C, H, W)` logits.

    `model(x)` must return `(B, C, h, w)` logits. `x` is `(B, 3, H, W)` ImageNet-normalized."""
    b, _, h, w = x.shape
    accum = None
    n = 0
    views = [(False,)]
    if flip:
        views = [(False,), (True,)]

    for s in scales:
        nh = max(1, int(round(h * s)))
        nw = max(1, int(round(w * s)))
        if (nh, nw) != (h, w):
            xs = F.interpolate(x, size=(nh, nw), mode="bilinear", align_corners=False)
        else:
            xs = x
        for (do_flip,) in views:
            xi = torch.flip(xs, dims=[3]) if do_flip else xs
            logits = model(xi)
            if logits.shape[-2:] != (nh, nw):
                logits = F.interpolate(logits, size=(nh, nw), mode="bilinear", align_corners=False)
            probs = logits.softmax(dim=1)
            if do_flip:
                probs = torch.flip(probs, dims=[3])
            if (nh, nw) != (h, w):
                probs = F.interpolate(probs, size=(h, w), mode="bilinear", align_corners=False)
            accum = probs if accum is None else accum + probs
            n += 1

    mean_probs = (accum / float(n)).clamp(min=1e-8)
    return mean_probs.log()
