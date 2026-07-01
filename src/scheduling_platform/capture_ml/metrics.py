# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Segmentation metrics from a confusion matrix (rows = true, cols = pred). Pure numpy — no torch."""
from __future__ import annotations

import numpy as np


def segmentation_metrics(confusion) -> dict:
    cm = np.asarray(confusion, dtype=float)
    total = cm.sum()
    overall_accuracy = float(np.trace(cm) / total) if total > 0 else 0.0
    ious, f1s = [], []
    for k in range(cm.shape[0]):
        tp = cm[k, k]
        fp = cm[:, k].sum() - tp
        fn = cm[k, :].sum() - tp
        denom = tp + fp + fn
        if denom > 0:                                  # only classes present (in truth or pred) count to mIoU
            ious.append(tp / denom)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1s.append(float(2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0)
    return {
        "overall_accuracy": overall_accuracy,
        "mean_iou": float(np.mean(ious)) if ious else 0.0,
        "per_class_f1": f1s,
    }
