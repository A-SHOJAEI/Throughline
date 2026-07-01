# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Thin, seeded, config-driven driver for the full G3 HBD run on the RTX 4090.

Usage (env CAPTURE_ML on the GPU box):
    python -m scheduling_platform.capture_ml.train2d_hbd \
        --hbd-root "/media/alireza/T7 Shield/datasets/HBD" \
        --out-dir  /media/alireza/D/phaseG/m3_hbd/run \
        --epochs 30 --batch 8 --image-size 512 --lr 1e-4 --backbone deeplabv3_resnet50

It only assembles a config dict and calls `train2d.train` (which does the seeded fine-tune, the held-out
`test` evaluation, and writes metrics.json + MODEL_CARD.md + model.pt + train.log). No new training logic
lives here — the driver keeps the run reproducible from CLI flags.
"""
from __future__ import annotations

import argparse

from . import train2d


def build_config(args) -> dict:
    return dict(
        hbd_root=args.hbd_root,
        out_dir=args.out_dir,
        name=args.name,
        backbone=args.backbone,
        pretrained=not args.no_pretrained,
        epochs=args.epochs,
        batch=args.batch,
        image_size=args.image_size,
        lr=args.lr,
        weight_decay=args.weight_decay,
        device=args.device,
        seed=args.seed,
        num_workers=args.num_workers,
        eval_split=args.eval_split,
    )


def main(argv=None):
    p = argparse.ArgumentParser(description="Train the G3 2D HBD building-element segmenter.")
    p.add_argument("--hbd-root", required=True)
    p.add_argument("--out-dir", default="docs/models/capture2d-hbd-v1")
    p.add_argument("--name", default="capture2d-hbd-v1")
    p.add_argument("--backbone", default="deeplabv3_resnet50",
                   choices=["deeplabv3_resnet50", "fcn_resnet50"])
    p.add_argument("--no-pretrained", action="store_true")
    p.add_argument("--epochs", type=int, default=30)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--image-size", type=int, default=512)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--weight-decay", type=float, default=1e-4)
    p.add_argument("--device", default="cuda")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--num-workers", type=int, default=6)
    p.add_argument("--eval-split", default="test")
    args = p.parse_args(argv)

    cfg = build_config(args)
    result = train2d.train(cfg)
    print(f"DONE mIoU={result['mean_iou']:.4f} acc={result['overall_accuracy']:.4f} "
          f"macro_f1={result['macro_f1']:.4f}")
    return result


if __name__ == "__main__":
    main()
