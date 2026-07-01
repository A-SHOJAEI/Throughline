# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3 (2D) trainer for the HBD building-element segmenter.

A seeded, config-driven loop that fine-tunes a torchvision segmentation backbone
(`fcn_resnet50` / `deeplabv3_resnet50`, ImageNet/COCO-pretrained then re-headed to the 9 HBD classes) on the
HBD `train` split, evaluates on the held-out HBD `test` split via `metrics.segmentation_metrics` over a
confusion matrix, and writes the artifact set mirroring `docs/models/capture3d-real-v1/`:
`metrics.json` (achieved held-out numbers + full config), `MODEL_CARD.md` (4 required sections, Window/Door
called out), `model.pt` (git-ignored weights) and `train.log` (loss curve + wall-clock + GPU).

HONESTY: the metrics written are exactly what THIS run achieved on the held-out `test` split — never
rounded up, never aspirational. No leakage: train/val/test come from HBD's own split folders
(`datasets2d.load_hbd_split`), assembled by separate calls over disjoint folders.
"""
from __future__ import annotations

import json
import pathlib
import time

import numpy as np
import torch
from torch.utils.data import DataLoader

from . import datasets2d as _ds2d
from . import metrics as _metrics

_BACKBONES = {
    "fcn_resnet50": ("fcn_resnet50", "FCN_ResNet50_Weights"),
    "deeplabv3_resnet50": ("deeplabv3_resnet50", "DeepLabV3_ResNet50_Weights"),
}


def build_model(backbone: str, num_classes: int, *, pretrained: bool = True):
    """A torchvision segmentation model re-headed to `num_classes`. `pretrained` loads the COCO/VOC
    seg weights (and ImageNet backbone) for fine-tuning; False = random init (used by the CPU smoke)."""
    import torchvision.models.segmentation as S

    if backbone not in _BACKBONES:
        raise ValueError(f"unknown backbone {backbone!r}; choose from {sorted(_BACKBONES)}")
    fn_name, weights_name = _BACKBONES[backbone]
    fn = getattr(S, fn_name)
    if pretrained:
        weights = getattr(S, weights_name).DEFAULT
        model = fn(weights=weights, aux_loss=True)              # pretrained head; re-head below
        _rehead(model, backbone, num_classes)
    else:
        model = fn(weights=None, weights_backbone=None, num_classes=num_classes, aux_loss=True)
    return model


def _rehead(model, backbone: str, num_classes: int):
    """Swap the classifier (and aux) head of a pretrained model for a fresh `num_classes` head."""
    from torchvision.models.segmentation.deeplabv3 import DeepLabHead
    from torchvision.models.segmentation.fcn import FCNHead

    if backbone == "deeplabv3_resnet50":
        model.classifier = DeepLabHead(2048, num_classes)
    else:
        model.classifier = FCNHead(2048, num_classes)
    if getattr(model, "aux_classifier", None) is not None:
        model.aux_classifier = FCNHead(1024, num_classes)


def _confusion(model, loader, device, num_classes) -> np.ndarray:
    """Accumulate a (true, pred) confusion matrix over a loader (rows = true, cols = pred)."""
    model.eval()
    cm = np.zeros((num_classes, num_classes), dtype=np.float64)
    with torch.no_grad():
        for img, mask in loader:
            pred = model(img.to(device))["out"].argmax(1).cpu().numpy().ravel()
            true = mask.numpy().ravel()
            np.add.at(cm, (true, pred), 1)
    return cm


def _per_class_iou(cm: np.ndarray) -> list[float]:
    """Per-class IoU = TP / (TP + FP + FN); 0.0 for a class absent from both truth and pred (its row+col
    are empty), matching how `segmentation_metrics` omits absent classes from the mIoU *mean*."""
    ious = []
    for k in range(cm.shape[0]):
        tp = cm[k, k]
        denom = cm[k, :].sum() + cm[:, k].sum() - tp
        ious.append(float(tp / denom) if denom > 0 else 0.0)
    return ious


def _build_loaders(cfg, seed):
    train_recs = _ds2d.load_hbd_split(cfg["hbd_root"], split="train")
    test_recs = _ds2d.load_hbd_split(cfg["hbd_root"], split=cfg.get("eval_split", "test"))
    if cfg.get("limit_train"):
        train_recs = train_recs[: int(cfg["limit_train"])]
    if cfg.get("limit_eval"):
        test_recs = test_recs[: int(cfg["limit_eval"])]
    img_size = int(cfg.get("image_size", 512))
    batch = int(cfg.get("batch", 8))
    workers = int(cfg.get("num_workers", 0))
    train_ds = _ds2d.HBDSegDataset(train_recs, image_size=img_size, train=True, seed=seed)
    test_ds = _ds2d.HBDSegDataset(test_recs, image_size=img_size, train=False, seed=seed)
    g = torch.Generator().manual_seed(seed)                    # seeded shuffle order (reproducible)
    # drop the ragged final batch in TRAINING: a size-1 batch makes DeepLab's ASPP image-pooling BatchNorm
    # ("more than 1 value per channel" error) blow up. Guarded so a tiny dataset still yields >=1 batch.
    drop_last = len(train_ds) > batch
    tl = DataLoader(train_ds, batch_size=batch, shuffle=True, num_workers=workers, generator=g,
                    drop_last=drop_last)
    el = DataLoader(test_ds, batch_size=batch, num_workers=workers)   # eval is no-grad: any batch size ok
    return tl, el, len(train_recs), len(test_recs)


def train(config: dict) -> dict:
    """Fine-tune per `config`, eval on the held-out HBD test split, write the artifact set, return metrics."""
    seed = int(config.get("seed", 0))
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = config.get("device", "cpu")
    num_classes = _ds2d.NUM_CLASSES

    out = pathlib.Path(config.get("out_dir", "docs/models")) / config.get("name", "capture2d-hbd-v1")
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "train.log"
    log_lines: list[str] = []

    def log(msg: str):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        log_lines.append(line)
        log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        print(line, flush=True)

    backbone = config.get("backbone", "deeplabv3_resnet50")
    pretrained = bool(config.get("pretrained", True))
    epochs = int(config.get("epochs", 10))
    lr = float(config.get("lr", 1e-3))
    batch = int(config.get("batch", 8))
    image_size = int(config.get("image_size", 512))

    tl, el, n_train, n_eval = _build_loaders(config, seed)
    log(f"config: backbone={backbone} pretrained={pretrained} epochs={epochs} lr={lr} batch={batch} "
        f"image_size={image_size} device={device} seed={seed}")
    log(f"data: {n_train} train images, {n_eval} eval images, {num_classes} classes "
        f"({', '.join(_ds2d.CLASS_NAMES)})")

    model = build_model(backbone, num_classes, pretrained=pretrained).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=config.get("weight_decay", 1e-4))
    lossfn = torch.nn.CrossEntropyLoss()

    t0 = time.time()
    losses: list[float] = []
    for ep in range(epochs):
        model.train()
        ep_losses = []
        for img, mask in tl:
            img, mask = img.to(device), mask.to(device)
            opt.zero_grad()
            out_dict = model(img)
            loss = lossfn(out_dict["out"], mask)
            if "aux" in out_dict:                              # auxiliary FCN head (standard 0.4 weight)
                loss = loss + 0.4 * lossfn(out_dict["aux"], mask)
            loss.backward()
            opt.step()
            ep_losses.append(float(loss.item()))
        mean_loss = float(np.mean(ep_losses)) if ep_losses else 0.0
        losses.append(mean_loss)
        log(f"epoch {ep + 1}/{epochs}  train_loss={mean_loss:.4f}")

    wall = time.time() - t0
    gpu_mem_mb = None
    if isinstance(device, str) and device.startswith("cuda") and torch.cuda.is_available():
        gpu_mem_mb = round(torch.cuda.max_memory_allocated() / (1024 ** 2), 1)
    log(f"training done in {wall / 60:.2f} min; peak GPU mem (MB)={gpu_mem_mb}")

    cm = _confusion(model, el, device, num_classes)
    base = _metrics.segmentation_metrics(cm)
    per_class_iou = _per_class_iou(cm)
    mean_acc = float(np.mean([cm[k, k] / cm[k, :].sum() if cm[k, :].sum() > 0 else 0.0
                              for k in range(num_classes)]))
    macro_f1 = float(np.mean(base["per_class_f1"])) if base["per_class_f1"] else 0.0
    log(f"held-out test: mIoU={base['mean_iou']:.4f} acc={base['overall_accuracy']:.4f} "
        f"macro_f1={macro_f1:.4f}")
    classes = list(_ds2d.CLASS_NAMES)
    for name, f1, iou in zip(classes, base["per_class_f1"], per_class_iou):
        log(f"  {name:12s} F1={f1:.4f}  IoU={iou:.4f}")

    result = {
        "mean_iou": round(base["mean_iou"], 4),
        "overall_accuracy": round(base["overall_accuracy"], 4),
        "mean_accuracy": round(mean_acc, 4),
        "macro_f1": round(macro_f1, 4),
        "classes": classes,
        "num_classes": num_classes,
        "per_class_iou": [round(v, 4) for v in per_class_iou],
        "per_class_f1": [round(v, 4) for v in base["per_class_f1"]],
        # extra fields used by the smoke test (loss curve) — stripped from metrics.json below
        "initial_loss": losses[0] if losses else 0.0,
        "final_loss": losses[-1] if losses else 0.0,
        "losses": losses,
    }

    cfg_block = {
        "seed": seed, "backbone": backbone, "framework": "torchvision",
        "pretrained": pretrained, "dataset": "HBD",
        "train_split": "train", "eval_split": config.get("eval_split", "test"),
        "epochs": epochs, "lr": lr, "batch": batch, "image_size": image_size,
        "optimizer": "AdamW", "weight_decay": config.get("weight_decay", 1e-4),
        "loss": "cross_entropy + 0.4*aux", "device": device,
        "n_train_images": n_train, "n_eval_images": n_eval,
        "wall_clock_minutes": round(wall / 60, 2), "gpu_max_mem_mb": gpu_mem_mb,
        "weights_file": "model.pt", "name": config.get("name", "capture2d-hbd-v1"),
    }
    if isinstance(device, str) and device.startswith("cuda") and torch.cuda.is_available():
        cfg_block["gpu"] = torch.cuda.get_device_name(0)

    metrics_doc = {
        "mean_iou": result["mean_iou"], "overall_accuracy": result["overall_accuracy"],
        "mean_accuracy": result["mean_accuracy"], "macro_f1": result["macro_f1"],
        "classes": classes, "num_classes": num_classes,
        "per_class_iou": result["per_class_iou"], "per_class_f1": result["per_class_f1"],
        "config": cfg_block,
        "eval_protocol": (
            f"HBD held-out `test` split (the dataset's own folders, no leakage), {num_classes}-class "
            "semantic segmentation (background + 8 native building elements), single-crop @ "
            f"{image_size}px, no TTA. Per-pixel confusion over all test images; mIoU averages classes "
            "present in truth or prediction (metrics.segmentation_metrics). Window & Door are the "
            "priority element classes."),
        "provenance": {
            "source": "torchvision segmentation fine-tune, GPU lane (RTX 4090)",
            "dataset_root": str(config.get("hbd_root")),
            "weights_note": "model.pt git-ignored (docs/models/**/*.pt); kept on the GPU box for the SHA pin",
        },
    }
    (out / "metrics.json").write_text(json.dumps(metrics_doc, indent=2, default=str), encoding="utf-8")
    torch.save(model.state_dict(), out / "model.pt")
    (out / "MODEL_CARD.md").write_text(_model_card(metrics_doc, cfg_block), encoding="utf-8")
    log(f"wrote {out / 'metrics.json'}, {out / 'MODEL_CARD.md'}, {out / 'model.pt'}")
    return result


def _model_card(doc: dict, cfg: dict) -> str:
    classes = doc["classes"]
    f1 = dict(zip(classes, doc["per_class_f1"]))
    iou = dict(zip(classes, doc["per_class_iou"]))
    # per-element F1 line, sorted high→low (excluding background) for a readable card.
    fg = [(c, f1[c], iou[c]) for c in classes if c != "background"]
    fg_sorted = sorted(fg, key=lambda t: t[1], reverse=True)
    per_elem = ", ".join(f"{c} {v:.2f}" for c, v, _ in fg_sorted)
    name = cfg["name"]
    return (
        f"# Model Card — {name} (2D HBD building-element semantic segmentation)\n\n"
        f"A torchvision **{cfg['backbone']}** semantic segmenter "
        f"({'ImageNet/COCO-pretrained, ' if cfg['pretrained'] else 'randomly-initialized, '}"
        "re-headed to the HBD element vocabulary and fine-tuned) — the Phase-G **G3** 2D model for "
        "facade/interior building-element segmentation from photographs.\n\n"
        "## Training data\n"
        "**HBD** (HKU Building Dataset) — VIA-polygon annotations over facade (Exterior) and interior "
        "(Interior) photographs of university buildings. Trained on the dataset's own **train** split, "
        f"evaluated on the held-out **{cfg['eval_split']}** split (the dataset's given train/val/test "
        "folders define the split — no leakage). Target vocabulary: background + the eight native HBD "
        f"elements ({', '.join(c for c in classes if c != 'background')}); the non-target native classes "
        "(Opening, CurtainWall, Lift) fold into background. "
        f"Inputs: RGB resized to {cfg['image_size']}px, ImageNet-normalized. "
        f"({cfg['n_train_images']} train / {cfg['n_eval_images']} eval images.) "
        "**License: HBD is research-use (HKU)** — see `docs/datasets/SOURCES.md`.\n\n"
        f"## Held-out metrics (achieved, seed {cfg['seed']})\n"
        f"Evaluated on the HBD **{cfg['eval_split']}** split (single-crop, no TTA):\n\n"
        f"- **mean IoU {doc['mean_iou']:.4f}** · overall (pixel) accuracy {doc['overall_accuracy']:.4f} "
        f"· mean class accuracy {doc['mean_accuracy']:.4f} · macro-F1 {doc['macro_f1']:.4f}\n"
        f"- Per-element F1: {per_elem}.\n"
        f"- **Priority classes — Window: F1 {f1.get('Window', 0.0):.4f} / IoU "
        f"{iou.get('Window', 0.0):.4f}; Door: F1 {f1.get('Door', 0.0):.4f} / IoU "
        f"{iou.get('Door', 0.0):.4f}.** These are the classes the G3 element detector most depends on; "
        "their achieved numbers are reported here exactly as measured (no rounding-up).\n"
        f"- Background F1 {f1.get('background', 0.0):.4f} / IoU {iou.get('background', 0.0):.4f}.\n\n"
        "## Intended use & limitations\n"
        "Decision-support **detection** — 2D facade/interior building-element segmentation feeding the "
        "geometric-coverage + human-reviewed progress loop (ADR 0004/0005). It proposes element regions "
        "for a human reviewer; it is **never an autonomous progress credit**. "
        "**Limitations:** single dataset (HBD university buildings, Hong Kong) — real-site / other-region "
        "field generalization is a post-launch activity; thin or heavily-occluded elements "
        "(beams, columns, distant windows) are the hardest and carry the lowest IoU; the model segments "
        "the eight native HBD element types only (Opening/CurtainWall/Lift are background here). The "
        "achieved numbers above are this run's held-out result, not a SOTA claim.\n\n"
        "## License\n"
        "Model card + code: **Apache-2.0**. **Weights are NOT a redistributable default** — they are "
        "derived from HBD (academic / research-use, HKU), so the repo's redistributable default remains "
        "the synthetic-trained baselines. This model's `model.pt` is git-ignored "
        "(`docs/models/**/*.pt`) and stays on the GPU box / a license-gated release attachment.\n"
    )
