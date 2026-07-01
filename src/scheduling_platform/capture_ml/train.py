# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Seeded, config-driven training + evaluation for the 3D segmenter. Writes a checkpoint, a committed
metrics JSON (achieved held-out numbers), and a model card. Pretrain-on-synthetic now; the same loop
fine-tunes on real datasets (S3DIS/ScanNet/SLABIM) when their loaders land — must beat this baseline."""
from __future__ import annotations

import json
import pathlib

import numpy as np
import torch
from torch.utils.data import DataLoader

from .. import synthdata
from . import datasets as _ds
from . import labels as _labels
from . import metrics as _metrics
from . import models as _models


def _evaluate(model, loader, device, num_classes) -> dict:
    model.eval()
    cm = np.zeros((num_classes, num_classes), dtype=float)
    with torch.no_grad():
        for pts, lab in loader:
            pred = model(pts.to(device)).argmax(-1).cpu().numpy().ravel()
            true = lab.numpy().ravel()
            np.add.at(cm, (true, pred), 1)
    return _metrics.segmentation_metrics(cm)


def _model_card(result: dict, config: dict) -> str:
    return (
        f"# Model Card — {config.get('name', 'capture3d')} (3D point-cloud segmentation)\n\n"
        "## Overview\nPointNet-style per-point semantic segmenter over construction point clouds, the "
        "baseline backbone of the Throughline reality-capture pipeline (Phase G2).\n\n"
        "## Training data\nSynthetic-from-BIM (`scheduling_platform.synthdata`) — labeled point clouds "
        "sampled from public buildingSMART IFC models (CC BY 4.0). **Synthetic-only**: real-site "
        "generalization improves with fine-tuning on S3DIS/ScanNet/SLABIM (post-agreement) and real field "
        "data post-launch.\n\n"
        f"## Held-out metrics (achieved, this run)\n- mean IoU: **{result['mean_iou']:.4f}**\n"
        f"- overall accuracy: **{result['overall_accuracy']:.4f}**\n"
        f"- classes: {', '.join(_labels.CLASS_VOCAB)}\n"
        f"- IFC files: {result.get('ifc_count')}, seed {config.get('seed', 0)}\n\n"
        "## Intended use & limitations\nDecision-support detection feeding the geometric coverage + the "
        "human-reviewed progress loop (ADR 0004/0005) — never an autonomous credit. Trained on synthetic "
        "geometry; construction-state labels are synthetic. Not a SOTA-CV claim; a reproducible, "
        "honestly-scoped baseline that real-data fine-tuning must beat (non-regression gate).\n"
        "## License\nApache-2.0 (weights derived from synthetic + CC BY 4.0 IFC — redistributable).\n"
    )


def train(config: dict) -> dict:
    """Train the segmenter per `config` and return the held-out metrics dict (also written to disk)."""
    seed = int(config.get("seed", 0))
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = config.get("device", "cpu")
    num_classes = len(_labels.CLASS_VOCAB)

    cloud = _ds.build_corpus(config["ifc_paths"], points_per_element=config.get("points_per_element", 512),
                             noise_sigma=config.get("noise_sigma", 0.0), seed=seed)
    parts = synthdata.split(cloud, ratios=config.get("ratios", (0.7, 0.15, 0.15)), seed=seed)
    n_points = config.get("n_points", 1024)
    batch = config.get("batch", 8)
    spe = config.get("steps_per_epoch")
    train_ds = _ds.PointCloudDataset(parts["train"], n_points, train=True, seed=seed,
                                     samples=(spe * batch) if spe else None)
    test_ds = _ds.PointCloudDataset(parts["test"], n_points, train=False, seed=seed)
    tl = DataLoader(train_ds, batch_size=batch, shuffle=True)
    el = DataLoader(test_ds, batch_size=batch)

    model = _models.PointNetSeg(num_classes).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=config.get("lr", 1e-3))
    # inverse-frequency class weights — the synthetic corpus is class-imbalanced (proxy/pipe/other
    # dominate); without this the minority structural classes (wall/beam/column/footing) collapse to F1=0.
    counts = np.bincount(train_ds.labels, minlength=num_classes).astype(float)
    weights = np.where(counts > 0, counts.sum() / (num_classes * np.maximum(counts, 1)), 0.0)
    lossfn = torch.nn.CrossEntropyLoss(
        weight=torch.tensor(weights, dtype=torch.float32, device=device))

    losses = []
    for _ in range(config.get("epochs", 10)):
        model.train()
        ep = []
        for pts, lab in tl:
            pts, lab = pts.to(device), lab.to(device)
            opt.zero_grad()
            logits = model(pts)
            loss = lossfn(logits.reshape(-1, num_classes), lab.reshape(-1))
            loss.backward()
            opt.step()
            ep.append(float(loss.item()))
        losses.append(float(np.mean(ep)) if ep else 0.0)

    result = {**_evaluate(model, el, device, num_classes),
              "losses": losses, "initial_loss": losses[0] if losses else 0.0,
              "final_loss": losses[-1] if losses else 0.0,
              "classes": list(_labels.CLASS_VOCAB), "ifc_count": len(config["ifc_paths"]),
              "config": {k: v for k, v in config.items() if k != "ifc_paths"}}

    out = pathlib.Path(config.get("out_dir", "docs/models")) / config.get("name", "capture3d")
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(
        json.dumps({k: v for k, v in result.items() if k != "losses"}, indent=2, default=str),
        encoding="utf-8")
    torch.save(model.state_dict(), out / "model.pt")
    (out / "MODEL_CARD.md").write_text(_model_card(result, config), encoding="utf-8")
    return result
