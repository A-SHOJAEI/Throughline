# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Thin, seeded, config-driven driver for the full G3-v2 HBD run on the RTX 4090.

Usage (conda env capture-ml; PYTHONPATH=src):
    python -m scheduling_platform.capture_ml.train2d_v2_run \
        --hbd-root "/media/alireza/T7 Shield/datasets/HBD" \
        --out-dir  /home/alireza/m3_sota/runs/v2 --name capture2d-hbd-v2 \
        --arch dinov2_vitl_linear --epochs 60 --batch 4 --image-size 896 --lr 2e-4 \
        --loss focal_dice --ema --tta --tta-scales 0.75,1.0,1.25

It only assembles a config dict and calls `train2d_v2.train` (the seeded fine-tune, the held-out eval, and
the metrics.json + MODEL_CARD.md + model.pt + train.log writing). No training logic lives here.
"""
from __future__ import annotations

import argparse

from . import train2d_v2


def _parse_scales(s):
    if not s:
        return [0.75, 1.0, 1.25]
    return [float(x) for x in str(s).split(",") if x.strip()]


def build_config(args) -> dict:
    return dict(
        hbd_root=args.hbd_root,
        out_dir=args.out_dir,
        name=args.name,
        arch=args.arch,
        pretrained=not args.no_pretrained,
        epochs=args.epochs,
        batch=args.batch,
        grad_accum=getattr(args, "grad_accum", 1),
        image_size=args.image_size,
        lr=args.lr,
        backbone_lr_mult=getattr(args, "backbone_lr_mult", 0.1),
        weight_decay=args.weight_decay,
        device=args.device,
        seed=args.seed,
        num_workers=args.num_workers,
        eval_split=args.eval_split,
        loss=args.loss,
        focal_gamma=args.focal_gamma,
        dice_weight=args.dice_weight,
        ema=args.ema,
        tta=args.tta,
        tta_scales=_parse_scales(args.tta_scales),
        freeze_backbone=args.freeze_backbone,
        pretrain_ckpt=args.pretrain_ckpt,
        warmup_frac=args.warmup_frac,
        max_class_weight=args.max_class_weight,
        cache_dir=getattr(args, "cache_dir", None),
        cotrain_external=getattr(args, "external_root", None) or getattr(args, "cotrain_external", None),
    )


def main(argv=None):
    p = argparse.ArgumentParser(description="Train the G3-v2 2D HBD building-element segmenter.")
    p.add_argument("--hbd-root", required=True)
    p.add_argument("--out-dir", default="docs/models/capture2d-hbd-v2")
    p.add_argument("--name", default="capture2d-hbd-v2")
    p.add_argument("--arch", default="dinov2_vitl_linear")
    p.add_argument("--no-pretrained", action="store_true")
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--grad-accum", type=int, default=1)
    p.add_argument("--image-size", type=int, default=896)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--backbone-lr-mult", type=float, default=0.1)
    p.add_argument("--weight-decay", type=float, default=1e-4)
    p.add_argument("--device", default="cuda")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--num-workers", type=int, default=8)
    p.add_argument("--eval-split", default="test")
    p.add_argument("--loss", default="focal_dice")
    p.add_argument("--focal-gamma", type=float, default=2.0)
    p.add_argument("--dice-weight", type=float, default=1.0)
    p.add_argument("--ema", action="store_true")
    p.add_argument("--tta", action="store_true")
    p.add_argument("--tta-scales", default="0.75,1.0,1.25")
    p.add_argument("--freeze-backbone", action="store_true")
    p.add_argument("--pretrain-ckpt", default=None)
    p.add_argument("--warmup-frac", type=float, default=0.05)
    p.add_argument("--max-class-weight", type=float, default=8.0)
    p.add_argument("--cache-dir", default=None,
                   help="dir with index.json mapping image path -> pre-resized cached file (exfat speedup)")
    p.add_argument("--cotrain-external", default=None,
                   help="CMP-facade root to co-train on (pretrain/co-train ONLY; HBD test stays clean)")
    args = p.parse_args(argv)

    cfg = build_config(args)
    result = train2d_v2.train(cfg)
    print(f"DONE mIoU={result['mean_iou']:.4f} acc={result['overall_accuracy']:.4f} "
          f"macro_f1={result['macro_f1']:.4f}")
    return result


if __name__ == "__main__":
    main()
