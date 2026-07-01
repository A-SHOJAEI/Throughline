# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 trainer (docs/specs/capture-ml-harness.md, v2 enhancement) — the best-in-class HBD building-element
segmenter that beats capture2d-hbd-v1 (test mIoU 0.4291; Window F1 0.52, Door F1 0.20).

Levers wired here (each config-toggled so the ablation table can attribute the gain):
- **Foundation backbone** (`backbones2d`): DINOv2 ViT-L/14 + multi-scale head, or SegFormer MiT-B4/B5.
- **Class-balanced focal + dice loss** (`seg_losses`): fixes the rare/thin classes (Door/Beam/Roof).
- **Strong augmentation** (`augment2d`): random scale+crop, flip, photometric jitter.
- **Higher resolution** (windows/doors are thin), **EMA** of weights, **cosine LR with warmup** and
  discriminative encoder/head LRs.
- **Multi-scale + flip TTA** (`tta`) at eval.
- **Optional external co-train/pretrain** (CMP Facade / eTRIMS) via a pre-trained checkpoint warm-start
  (`pretrain_ckpt`) — external data is pretrain/co-train ONLY; the HBD `test` split stays clean.

HONESTY: the written metrics are exactly what THIS run achieved on the held-out HBD `test` split. No
leakage: train/val/test come from HBD's own split folders (`datasets2d.load_hbd_split`). Artifacts mirror
v1's shape (metrics.json + MODEL_CARD.md + model.pt + train.log).
"""
from __future__ import annotations

import copy
import json
import math
import pathlib
import time

import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from . import augment2d as _aug
from . import backbones2d as _bb
from . import datasets2d as _ds2d
from . import metrics as _metrics
from . import seg_losses as _losses
from . import tta as _tta

_MEAN = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
_STD = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)


# --------------------------------------------------------------------------- dataset (aug-aware)
class _HBDDatasetV2(Dataset):
    """Records -> `(image[3,H,W] float32, mask[H,W] long)`, applying a `SegAugment` (train) or a plain
    resize (eval). Handles BOTH record kinds in the same native-HBD label space:
    - HBD polygon records → mask via the contract-tested `loaders.rasterize`;
    - CMP external-facade records (`dataset == "cmp_facade"`) → mask via `external_facade.cmp_native_mask`.
    `cache_index` (optional) maps an original image path → a pre-resized cached file on fast local storage
    (the exfat-I/O speedup); the mask is always derived at the ORIGINAL resolution so labels stay exact."""

    def __init__(self, records, *, image_size, augment: _aug.SegAugment, cache_index=None,
                 mask_raster_cap=None):
        self.records = list(records)
        self.image_size = int(image_size)
        self.augment = augment
        self.cache_index = cache_index or {}
        self.mask_raster_cap = int(mask_raster_cap) if mask_raster_cap else None

    def __len__(self):
        return len(self.records)

    def _read_image(self, record):
        src = record["image"]
        cached = self.cache_index.get(src, {}).get("cached")
        path = cached if cached else src
        with Image.open(path) as im:
            img = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0     # HWC [0,1]
        return img

    def _mask(self, record):
        if record.get("dataset") == "cmp_facade":
            from . import external_facade as _ext
            return _ext.cmp_native_mask(record)                               # (h,w) native HBD ids
        # original (W,H): prefer the cache sidecar (no exfat open); else read the image header.
        meta = self.cache_index.get(record["image"], {})
        if "orig_w" in meta and "orig_h" in meta:
            w, h = int(meta["orig_w"]), int(meta["orig_h"])
        else:
            with Image.open(record["image"]) as im:
                w, h = im.size                                                # original res for polygons
        # rasterize at a CAPPED resolution (the downstream augment resizes to image_size anyway) — the
        # full-res polygon fill is the data-pipeline bottleneck on 4032px HBD images.
        return _ds2d.rasterize_native_capped(record, (h, w), cap=self.mask_raster_cap)

    def __getitem__(self, idx):
        record = self.records[idx]
        img = self._read_image(record)
        mask = self._mask(record)
        img, mask = self.augment(img, mask, idx)                              # -> (S,S,3),(S,S)
        img = (img - _MEAN) / _STD
        img_t = torch.from_numpy(np.ascontiguousarray(img.transpose(2, 0, 1)))
        mask_t = torch.from_numpy(np.ascontiguousarray(mask)).long()
        return img_t, mask_t


# --------------------------------------------------------------------------- EMA
class _EMA:
    """Exponential moving average of model params (eval uses the smoothed weights)."""

    def __init__(self, model, decay=0.999):
        self.decay = float(decay)
        self.shadow = copy.deepcopy(model).eval()
        for p in self.shadow.parameters():
            p.requires_grad_(False)

    @torch.no_grad()
    def update(self, model):
        d = self.decay
        for s, m in zip(self.shadow.parameters(), model.parameters()):
            s.mul_(d).add_(m.detach(), alpha=1 - d)
        for s, m in zip(self.shadow.buffers(), model.buffers()):
            s.copy_(m)


# --------------------------------------------------------------------------- eval
def _confusion(model, loader, device, num_classes, *, use_tta=False, tta_scales=(0.75, 1.0, 1.25)):
    model.eval()
    cm = np.zeros((num_classes, num_classes), dtype=np.float64)
    with torch.no_grad():
        for img, mask in loader:
            img = img.to(device)
            if use_tta:
                logits = _tta.tta_logits(model, img, scales=tuple(tta_scales), flip=True)
            else:
                logits = model(img)
            pred = logits.argmax(1).cpu().numpy().ravel()
            true = mask.numpy().ravel()
            np.add.at(cm, (true, pred), 1)
    return cm


def _per_class_iou(cm):
    ious = []
    for k in range(cm.shape[0]):
        tp = cm[k, k]
        denom = cm[k, :].sum() + cm[:, k].sum() - tp
        ious.append(float(tp / denom) if denom > 0 else 0.0)
    return ious


def _train_class_counts(records, num_classes, *, sample=300, raster_size=384, seed=0):
    """True per-class PIXEL counts from a random sample of the train masks, rasterized at a small size
    (label fractions are scale-invariant enough). This faithfully captures the heavy fg/bg imbalance —
    Door is ~0.01% of HBD pixels, Window ~0.5% — so the inverse-frequency weights are computed against
    the real pixel budget rather than a region-count proxy (which badly mis-estimates background)."""
    from . import loaders as _loaders
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(records))[:min(sample, len(records))]
    counts = np.zeros(num_classes, dtype=np.float64)
    for i in idx:
        r = records[int(i)]
        with Image.open(r["image"]) as im:
            w, h = im.size
        sc = float(raster_size) / max(w, h)
        m = _loaders.rasterize({"regions": _ds2d._native_id_regions(r)},
                               (max(1, int(h * sc)), max(1, int(w * sc))))
        u, c = np.unique(m, return_counts=True)
        for uu, cc in zip(u, c):
            if 0 <= int(uu) < num_classes:
                counts[int(uu)] += cc
    counts = np.maximum(counts, 1.0)              # avoid zero counts for any class
    return counts


# --------------------------------------------------------------------------- loaders
def _load_cache_index(cfg):
    cache_dir = cfg.get("cache_dir")
    if not cache_dir:
        return {}
    idx_path = pathlib.Path(cache_dir) / "index.json"
    if not idx_path.exists():
        return {}
    return json.loads(idx_path.read_text())


def _build_loaders(cfg, seed):
    train_recs = _ds2d.load_hbd_split(cfg["hbd_root"], split="train")
    eval_recs = _ds2d.load_hbd_split(cfg["hbd_root"], split=cfg.get("eval_split", "test"))
    if cfg.get("limit_train"):
        train_recs = train_recs[: int(cfg["limit_train"])]
    if cfg.get("limit_eval"):
        eval_recs = eval_recs[: int(cfg["limit_eval"])]
    hbd_train_n = len(train_recs)

    # CO-TRAIN: append external facade (CMP) records to the TRAIN set only (eval = HBD held-out, clean).
    if cfg.get("cotrain_external"):
        from . import external_facade as _ext
        ext = _ext.load_cmp_facade(cfg["cotrain_external"])
        train_recs = train_recs + ext

    img_size = int(cfg.get("image_size", 512))
    batch = int(cfg.get("batch", 4))
    workers = int(cfg.get("num_workers", 0))
    cache_index = _load_cache_index(cfg)

    train_aug = _aug.SegAugment(image_size=img_size, num_classes=_ds2d.NUM_CLASSES, seed=seed, train=True,
                                scale_range=tuple(cfg.get("scale_range", (0.7, 1.4))),
                                color_jitter=float(cfg.get("color_jitter", 0.3)))
    eval_aug = _aug.SegAugment(image_size=img_size, num_classes=_ds2d.NUM_CLASSES, seed=seed, train=False)
    mask_cap = cfg.get("mask_raster_cap")
    train_ds = _HBDDatasetV2(train_recs, image_size=img_size, augment=train_aug, cache_index=cache_index,
                             mask_raster_cap=mask_cap)
    eval_ds = _HBDDatasetV2(eval_recs, image_size=img_size, augment=eval_aug, cache_index=cache_index,
                            mask_raster_cap=mask_cap)

    g = torch.Generator().manual_seed(seed)
    drop_last = len(train_ds) > batch
    tl = DataLoader(train_ds, batch_size=batch, shuffle=True, num_workers=workers, generator=g,
                    drop_last=drop_last, pin_memory=workers > 0,
                    persistent_workers=workers > 0)
    eval_batch = int(cfg.get("eval_batch", max(1, batch)))
    el = DataLoader(eval_ds, batch_size=eval_batch, num_workers=workers, pin_memory=workers > 0,
                    persistent_workers=workers > 0)
    return tl, el, len(train_recs), len(eval_recs), train_recs, hbd_train_n


def _cosine_warmup(step, total, warmup):
    if warmup > 0 and step < warmup:
        return (step + 1) / max(1, warmup)
    if total <= warmup:
        return 1.0
    progress = (step - warmup) / max(1, total - warmup)
    return 0.5 * (1.0 + math.cos(math.pi * min(1.0, progress)))


# --------------------------------------------------------------------------- train
def train(config: dict) -> dict:
    seed = int(config.get("seed", 0))
    torch.manual_seed(seed)
    np.random.seed(seed)
    try:
        torch.use_deterministic_algorithms(False)
    except Exception:
        pass
    device = config.get("device", "cpu")
    num_classes = _ds2d.NUM_CLASSES

    out = pathlib.Path(config.get("out_dir", "docs/models")) / config.get("name", "capture2d-hbd-v2")
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "train.log"
    log_lines: list[str] = []

    def log(msg: str):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        log_lines.append(line)
        log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        print(line, flush=True)

    arch = config.get("arch", "dinov2_vitl_linear")
    pretrained = bool(config.get("pretrained", True))
    epochs = int(config.get("epochs", 60))
    image_size = int(config.get("image_size", 768))
    batch = int(config.get("batch", 4))
    head_lr = float(config.get("lr", 2e-4))
    backbone_lr = float(config.get("backbone_lr", head_lr * float(config.get("backbone_lr_mult", 0.1))))
    weight_decay = float(config.get("weight_decay", 1e-4))
    loss_name = config.get("loss", "focal_dice")
    use_ema = bool(config.get("ema", True))
    use_tta = bool(config.get("tta", True))
    tta_scales = config.get("tta_scales", [0.75, 1.0, 1.25])
    freeze_backbone = bool(config.get("freeze_backbone", False))
    grad_accum = int(config.get("grad_accum", 1))
    amp = bool(config.get("amp", isinstance(device, str) and device.startswith("cuda")))

    tl, el, n_train, n_eval, train_recs, hbd_train_n = _build_loaders(config, seed)
    cotrain_n = n_train - hbd_train_n
    log(f"config: arch={arch} pretrained={pretrained} epochs={epochs} image_size={image_size} "
        f"batch={batch} head_lr={head_lr} backbone_lr={backbone_lr} loss={loss_name} ema={use_ema} "
        f"tta={use_tta} freeze_backbone={freeze_backbone} grad_accum={grad_accum} amp={amp} "
        f"device={device} seed={seed}")
    log(f"data: {n_train} train images ({hbd_train_n} HBD + {cotrain_n} external co-train), "
        f"{n_eval} eval images, {num_classes} classes ({', '.join(_ds2d.CLASS_NAMES)})")

    # class-balanced weights from the TRUE train pixel histogram (gentle sqrt-inverse-frequency with a
    # floor so the dominant classes are not abandoned while Door/Window/Beam/Roof are lifted). Computed on
    # the HBD records only (the eval target distribution; external co-train data must not skew the weights).
    cw_power = float(config.get("class_weight_power", 0.5))
    cw_min = float(config.get("min_class_weight", 0.5))
    hbd_train_recs = [r for r in train_recs if r.get("dataset") != "cmp_facade"]
    counts = _train_class_counts(hbd_train_recs, num_classes,
                                 sample=int(config.get("class_count_sample", 300)), seed=seed)
    class_weights = _losses.class_weights_from_counts(
        torch.from_numpy(counts), power=cw_power, min_weight=cw_min,
        max_weight=float(config.get("max_class_weight", 8.0)))
    log("pixel fractions: " + ", ".join(f"{n}={f*100:.2f}%" for n, f in
                                        zip(_ds2d.CLASS_NAMES, (counts / counts.sum()).tolist())))
    log("class weights: " + ", ".join(f"{n}={w:.2f}" for n, w in
                                      zip(_ds2d.CLASS_NAMES, class_weights.tolist())))

    model = _bb.build_seg_model(arch, num_classes, pretrained=pretrained, image_size=image_size,
                                freeze_backbone=freeze_backbone,
                                drop_path=float(config.get("drop_path", 0.0)),
                                grad_checkpointing=bool(config.get("grad_checkpointing", False))).to(device)

    # optional warm-start from an external-pretrained checkpoint (CMP Facade / eTRIMS) — co-train/pretrain.
    if config.get("pretrain_ckpt"):
        sd = torch.load(config["pretrain_ckpt"], map_location=device)
        sd = sd.get("model", sd)
        missing, unexpected = model.load_state_dict(sd, strict=False)
        log(f"warm-started from {config['pretrain_ckpt']} (missing={len(missing)} unexpected={len(unexpected)})")

    # `mask2former` is NOT a per-pixel loss: the model computes its own Hungarian-matched set-prediction
    # loss (backbones2d._Mask2FormerSeg.compute_native_loss). All other losses are per-pixel (logits,target).
    native_loss = loss_name == "mask2former"
    lossfn = None if native_loss else _losses.build_loss(
        loss_name, num_classes=num_classes, class_weights=class_weights,
        focal_gamma=float(config.get("focal_gamma", 2.0)),
        dice_weight=float(config.get("dice_weight", 1.0)), dice_include_background=False)

    groups = _bb.param_groups(model, backbone_lr=backbone_lr, head_lr=head_lr)
    opt = torch.optim.AdamW(groups if groups else model.parameters(), lr=head_lr,
                            weight_decay=weight_decay)
    steps_per_epoch = max(1, len(tl))
    total_steps = epochs * steps_per_epoch
    warmup = int(float(config.get("warmup_frac", 0.05)) * total_steps)
    base_lrs = [g["lr"] for g in opt.param_groups]
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    ema = _EMA(model, decay=float(config.get("ema_decay", 0.999))) if use_ema else None

    t0 = time.time()
    losses: list[float] = []
    step = 0
    for ep in range(epochs):
        model.train()
        ep_losses = []
        opt.zero_grad(set_to_none=True)
        for i, (img, mask) in enumerate(tl):
            img, mask = img.to(device, non_blocking=True), mask.to(device, non_blocking=True)
            with torch.amp.autocast("cuda", enabled=amp):
                if native_loss:
                    loss = model.compute_native_loss(img, mask) / grad_accum
                else:
                    logits = model(img)
                    loss = lossfn(logits, mask) / grad_accum
            scaler.scale(loss).backward()
            if (i + 1) % grad_accum == 0:
                lr_scale = _cosine_warmup(step, total_steps, warmup)
                for g, b in zip(opt.param_groups, base_lrs):
                    g["lr"] = b * lr_scale
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
                if ema is not None:
                    ema.update(model)
                step += 1
            ep_losses.append(float(loss.item()) * grad_accum)
        mean_loss = float(np.mean(ep_losses)) if ep_losses else 0.0
        losses.append(mean_loss)
        cur_lr = opt.param_groups[0]["lr"]
        log(f"epoch {ep + 1}/{epochs}  train_loss={mean_loss:.4f}  lr={cur_lr:.2e}")

    wall = time.time() - t0
    gpu_mem_mb = None
    if isinstance(device, str) and device.startswith("cuda") and torch.cuda.is_available():
        gpu_mem_mb = round(torch.cuda.max_memory_allocated() / (1024 ** 2), 1)
    log(f"training done in {wall / 60:.2f} min; peak GPU mem (MB)={gpu_mem_mb}")

    eval_model = ema.shadow if ema is not None else model
    cm = _confusion(eval_model, el, device, num_classes, use_tta=use_tta, tta_scales=tta_scales)
    base = _metrics.segmentation_metrics(cm)
    per_class_iou = _per_class_iou(cm)
    mean_acc = float(np.mean([cm[k, k] / cm[k, :].sum() if cm[k, :].sum() > 0 else 0.0
                              for k in range(num_classes)]))
    macro_f1 = float(np.mean(base["per_class_f1"])) if base["per_class_f1"] else 0.0
    log(f"held-out {config.get('eval_split', 'test')}: mIoU={base['mean_iou']:.4f} "
        f"acc={base['overall_accuracy']:.4f} macro_f1={macro_f1:.4f} (tta={use_tta})")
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
        "initial_loss": losses[0] if losses else 0.0,
        "final_loss": losses[-1] if losses else 0.0,
        "losses": losses,
    }

    cfg_block = {
        "seed": seed, "arch": arch, "framework": "timm+transformers",
        "pretrained": pretrained, "dataset": "HBD",
        "train_split": "train", "eval_split": config.get("eval_split", "test"),
        "epochs": epochs, "lr": head_lr, "backbone_lr": backbone_lr, "batch": batch,
        "grad_accum": grad_accum, "image_size": image_size,
        "optimizer": "AdamW", "weight_decay": weight_decay, "scheduler": "cosine+warmup",
        "warmup_frac": float(config.get("warmup_frac", 0.05)),
        "loss": loss_name, "focal_gamma": float(config.get("focal_gamma", 2.0)),
        "dice_weight": float(config.get("dice_weight", 1.0)),
        "class_balanced": True, "max_class_weight": float(config.get("max_class_weight", 8.0)),
        "class_weight_power": cw_power, "min_class_weight": cw_min,
        "ema": use_ema, "ema_decay": float(config.get("ema_decay", 0.999)),
        "tta": use_tta, "tta_scales": list(tta_scales) if use_tta else None,
        "augmentation": "scale+crop+flip+photometric",
        "freeze_backbone": freeze_backbone, "amp": amp,
        "pretrain_ckpt": config.get("pretrain_ckpt"),
        "cotrain_external": config.get("cotrain_external"),
        "n_external_cotrain_images": cotrain_n,
        "cache_dir": config.get("cache_dir"),
        "device": device, "n_train_images": n_train, "n_eval_images": n_eval,
        "wall_clock_minutes": round(wall / 60, 2), "gpu_max_mem_mb": gpu_mem_mb,
        "weights_file": "model.pt", "name": config.get("name", "capture2d-hbd-v2"),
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
            f"HBD held-out `{config.get('eval_split', 'test')}` split (the dataset's own folders, no "
            f"leakage), {num_classes}-class semantic segmentation (background + 8 native building "
            f"elements) @ {image_size}px"
            + (f", multi-scale+flip TTA (scales {list(tta_scales)})." if use_tta else ", single-crop, no TTA.")
            + " Per-pixel confusion over all eval images; mIoU averages classes present in truth or "
            "prediction (metrics.segmentation_metrics). Window & Door are the priority element classes."),
        "provenance": {
            "source": f"foundation-backbone segmentation fine-tune ({arch}), GPU lane (RTX 4090)",
            "dataset_root": str(config.get("hbd_root")),
            "external_pretrain": config.get("pretrain_ckpt"),
            "weights_note": "model.pt git-ignored (docs/models/**/*.pt); kept on the GPU box for the SHA pin",
        },
    }
    (out / "metrics.json").write_text(json.dumps(metrics_doc, indent=2, default=str), encoding="utf-8")
    torch.save(eval_model.state_dict(), out / "model.pt")
    (out / "MODEL_CARD.md").write_text(_model_card(metrics_doc, cfg_block), encoding="utf-8")
    log(f"wrote {out / 'metrics.json'}, {out / 'MODEL_CARD.md'}, {out / 'model.pt'}")
    return result


def _model_card(doc: dict, cfg: dict) -> str:
    classes = doc["classes"]
    f1 = dict(zip(classes, doc["per_class_f1"]))
    iou = dict(zip(classes, doc["per_class_iou"]))
    fg = [(c, f1[c], iou[c]) for c in classes if c != "background"]
    fg_sorted = sorted(fg, key=lambda t: t[1], reverse=True)
    per_elem = ", ".join(f"{c} {v:.2f}" for c, v, _ in fg_sorted)
    name = cfg["name"]
    tta_note = (f"multi-scale+flip TTA (scales {cfg['tta_scales']})" if cfg["tta"] else "single-crop, no TTA")
    ext = cfg.get("pretrain_ckpt")
    ext_line = (f" Warm-started from an external facade-pretrained checkpoint "
                f"(`{ext}`) — external data is pretrain/co-train ONLY; the HBD `test` split stays clean."
                if ext else "")
    return (
        f"# Model Card — {name} (2D HBD building-element semantic segmentation)\n\n"
        f"A **{cfg['arch']}** foundation-backbone semantic segmenter "
        f"({'pretrained encoder, ' if cfg['pretrained'] else 'randomly-initialized, '}"
        "re-headed to the HBD element vocabulary and fine-tuned) — the Phase-G **G3** 2D model for "
        "facade/interior building-element segmentation from photographs. It supersedes capture2d-hbd-v1 "
        "(torchvision DeepLabV3-ResNet50, test mIoU 0.4291).\n\n"
        "## Training data\n"
        "**HBD** (HKU Building Dataset) — VIA-polygon annotations over facade (Exterior) and interior "
        "(Interior) photographs of university buildings. Trained on the dataset's own **train** split, "
        f"evaluated on the held-out **{cfg['eval_split']}** split (the dataset's given train/val/test "
        "folders define the split — no leakage). Target vocabulary: background + the eight native HBD "
        f"elements ({', '.join(c for c in classes if c != 'background')}); the non-target native classes "
        "(Opening, CurtainWall, Lift) fold into background. "
        f"Inputs: RGB resized to {cfg['image_size']}px, ImageNet-normalized, with scale+crop+flip+"
        "photometric augmentation; class-balanced focal+dice loss up-weights the rare/thin classes. "
        f"({cfg['n_train_images']} train / {cfg['n_eval_images']} eval images.)" + ext_line +
        " **License: HBD is research-use (HKU)** — see `docs/datasets/SOURCES.md`.\n\n"
        f"## Held-out metrics (achieved, seed {cfg['seed']})\n"
        f"Evaluated on the HBD **{cfg['eval_split']}** split ({tta_note}):\n\n"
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
        "(beams, columns, distant windows) remain the hardest and carry the lowest IoU; the model segments "
        "the eight native HBD element types only (Opening/CurtainWall/Lift are background here). The "
        "achieved numbers above are this run's held-out result.\n\n"
        "## License\n"
        "Model card + code: **Apache-2.0**. **Weights are NOT a redistributable default** — they are "
        "derived from HBD (academic / research-use, HKU), so the repo's redistributable default remains "
        "the synthetic-trained baselines. This model's `model.pt` is git-ignored "
        "(`docs/models/**/*.pt`) and stays on the GPU box / a license-gated release attachment.\n"
    )
