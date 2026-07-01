# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 segmentation backbones (docs/specs/capture-ml-harness.md, v2 enhancement).

The #1 lever for the 2,353-image HBD set is a strong *foundation* backbone. This module exposes, behind ONE
interface (`build_seg_model(arch, num_classes) -> nn.Module` with `forward(x[B,3,H,W]) -> logits[B,C,H,W]`
upsampled to the INPUT resolution), the v2 candidates:

- **`dinov2_vitl_linear`** — DINOv2 ViT-L/14 (self-supervised on 142M images, `timm`
  `vit_large_patch14_dinov2.lvd142m`) as a frozen-or-light-tuned encoder, with a multi-scale fusion head
  that concatenates 4 intermediate transformer feature maps, fuses them with 1×1 + 3×3 convs, and bilinearly
  upsamples to the input resolution. `freeze_backbone=True` is the linear-probe / light-tune lever (only the
  head trains); the foundation features transfer the window/door/element priors a 2k-image set can't learn.
- **`segformer_b{0..5}`** — HuggingFace `transformers` SegFormer (MiT encoder + all-MLP decoder). `b4`/`b5`
  for the real run; `b0` is the tiny CPU-smoke variant. Built from a pretrained checkpoint when
  `pretrained=True`, else from a config (offline, random init).
- **`mask2former_swin_large_ade`** — HuggingFace `transformers` Mask2Former (Swin-L backbone + masked-
  attention transformer decoder), **seg-pretrained on ADE20k-semantic** whose 150 classes already include
  wall/window/door/ceiling/floor/column — *exactly* HBD's ontology. We keep the whole pretrained stack
  (Swin + pixel decoder + transformer decoder) and replace ONLY the class predictor to the HBD vocabulary;
  the mask-classification outputs are combined into per-pixel semantic logits at the input resolution
  (the standard `softmax(class)[:-1] · sigmoid(mask)` semantic inference), so the trainer's per-pixel
  focal+dice loss, EMA, TTA, and metrics all work unchanged. This is the #1 lever for the 2,353-image HBD
  set — a seg-pretrained decoder transfers the element priors a from-scratch head cannot learn.
  `mask2former_small` is the tiny CPU-smoke variant (random-init Swin-tiny micro-config).

CPU-/offline-friendly: `pretrained=False` builds random-init models for the fast tests; `tiny=True` shrinks
the DINOv2 head / Mask2Former so the smoke test stays in seconds.
"""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F

# arch -> (kind, spec). DINOv2 specs name the timm model; segformer specs name the HF size.
_DINOV2_TIMM = "vit_large_patch14_dinov2.lvd142m"
# the family of DINOv2 ViT encoders behind the multi-scale head. ViT-L is the proven default; ViT-g/14
# (1.1B params) is the v2.2 scale-up lever (needs grad-checkpointing + a small batch to fit 24GB); the
# `reg` variants add 4 register tokens (DINOv2-with-registers), which often clean up dense-feature artefacts.
_DINOV2_VARIANTS = {
    "dinov2_vitl_linear": "vit_large_patch14_dinov2.lvd142m",
    "dinov2_vitg_linear": "vit_giant_patch14_dinov2.lvd142m",
    "dinov2_vitg_reg_linear": "vit_giant_patch14_reg4_dinov2.lvd142m",
}
_SEGFORMER_HF = {
    "segformer_b0": "nvidia/mit-b0",
    "segformer_b2": "nvidia/mit-b2",
    "segformer_b4": "nvidia/mit-b4",
    "segformer_b5": "nvidia/mit-b5",
}
# the MiT encoder configs (used to build a random-init SegFormer offline for tests).
_MIT_CFG = {
    "segformer_b0": dict(depths=[2, 2, 2, 2], hidden_sizes=[32, 64, 160, 256], decoder_hidden_size=256),
    "segformer_b2": dict(depths=[3, 4, 6, 3], hidden_sizes=[64, 128, 320, 512], decoder_hidden_size=768),
    "segformer_b4": dict(depths=[3, 8, 27, 3], hidden_sizes=[64, 128, 320, 512], decoder_hidden_size=768),
    "segformer_b5": dict(depths=[3, 6, 40, 3], hidden_sizes=[64, 128, 320, 512], decoder_hidden_size=768),
}
# Mask2Former HF checkpoints (ADE20k-semantic pretrained — the 150-class ontology covers HBD's elements).
_MASK2FORMER_HF = {
    "mask2former_swin_large_ade": "facebook/mask2former-swin-large-ade-semantic",
    "mask2former_swin_base_ade": "facebook/mask2former-swin-base-ade-semantic",
    "mask2former_swin_small_ade": "facebook/mask2former-swin-small-ade-semantic",
}


def available_architectures():
    return [*sorted(_DINOV2_VARIANTS), "mask2former_small", *sorted(_MASK2FORMER_HF),
            *sorted(_SEGFORMER_HF)]


# --------------------------------------------------------------------------- DINOv2 + multiscale head
class _DINOv2MultiScaleSeg(nn.Module):
    """A DINOv2 ViT encoder (ViT-L/14 or ViT-g/14) + a multi-scale fusion segmentation head.

    `grad_checkpointing` activates timm's per-block activation checkpointing on the encoder — it trades
    extra compute for a large activation-memory saving, which is what lets the 1.1B-param ViT-g fit a 24GB
    GPU at 768px. Checkpointing is a no-op in eval/no_grad, so it does not change the forward output."""

    def __init__(self, num_classes: int, *, pretrained: bool, image_size: int, tiny: bool = False,
                 n_layers: int = 4, freeze_backbone: bool = False, drop_path: float = 0.0,
                 timm_name: str = _DINOV2_TIMM, grad_checkpointing: bool = False):
        super().__init__()
        import timm

        # dynamic_img_size lets the ViT accept ANY patch-divisible input (it interpolates the positional
        # embedding) — required for multi-scale TTA, which feeds scaled crops at eval. img_size pins the
        # default build size.
        self.patch = 14
        self.backbone = timm.create_model(
            timm_name, pretrained=pretrained, num_classes=0,
            img_size=image_size, dynamic_img_size=True, drop_path_rate=drop_path)
        if grad_checkpointing and hasattr(self.backbone, "set_grad_checkpointing"):
            self.backbone.set_grad_checkpointing(True)
        self.embed_dim = self.backbone.embed_dim                 # 1024 for ViT-L, 1536 for ViT-g
        depth = len(self.backbone.blocks)
        # take n evenly-spaced intermediate layers (incl. the last) for multi-scale context.
        self.take = sorted({int(round(i)) for i in
                            torch.linspace(depth // 2, depth - 1, n_layers).tolist()})
        self.n_layers = len(self.take)
        self.freeze_backbone = bool(freeze_backbone)
        if self.freeze_backbone:
            for p in self.backbone.parameters():
                p.requires_grad_(False)

        hid = 128 if tiny else 512
        in_ch = self.embed_dim * self.n_layers
        # fuse the concatenated multi-scale tokens, then a small conv decoder + classifier.
        self.head = nn.Sequential(
            nn.Conv2d(in_ch, hid, kernel_size=1, bias=False),
            nn.BatchNorm2d(hid), nn.GELU(),
            nn.Conv2d(hid, hid, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(hid), nn.GELU(),
            nn.Dropout2d(0.1),
            nn.Conv2d(hid, num_classes, kernel_size=1),
        )

    def _encode(self, x):
        feats = self.backbone.get_intermediate_layers(
            x, n=self.take, reshape=True, norm=True)              # list of (B, C, gh, gw)
        return torch.cat(feats, dim=1)                           # (B, C*n, gh, gw)

    def forward(self, x):
        h, w = x.shape[-2:]
        # pad to a multiple of the patch size so the ViT tokenizes cleanly at arbitrary input sizes.
        ph = (self.patch - h % self.patch) % self.patch
        pw = (self.patch - w % self.patch) % self.patch
        if ph or pw:
            x = F.pad(x, (0, pw, 0, ph), mode="reflect")
        if self.freeze_backbone:
            with torch.no_grad():
                feat = self._encode(x)
        else:
            feat = self._encode(x)
        logits = self.head(feat)
        logits = F.interpolate(logits, size=x.shape[-2:], mode="bilinear", align_corners=False)
        if ph or pw:
            logits = logits[..., :h, :w]
        return logits


# --------------------------------------------------------------------------- SegFormer wrapper
class _SegFormerSeg(nn.Module):
    """HuggingFace SegFormer with logits upsampled to the input resolution + a unified forward signature."""

    def __init__(self, num_classes: int, *, arch: str, pretrained: bool):
        super().__init__()
        from transformers import SegformerConfig, SegformerForSemanticSegmentation

        if pretrained:
            self.model = SegformerForSemanticSegmentation.from_pretrained(
                _SEGFORMER_HF[arch], num_labels=num_classes, ignore_mismatched_sizes=True)
        else:
            cfg = SegformerConfig(num_labels=num_classes, **_MIT_CFG[arch])
            self.model = SegformerForSemanticSegmentation(cfg)

    def forward(self, x):
        logits = self.model(pixel_values=x).logits                # (B, C, H/4, W/4)
        return F.interpolate(logits, size=x.shape[-2:], mode="bilinear", align_corners=False)


# --------------------------------------------------------------------------- Mask2Former wrapper
class _Mask2FormerSeg(nn.Module):
    """HuggingFace Mask2Former (Swin backbone + masked-attention transformer decoder) wrapped to emit
    PER-PIXEL semantic logits at the input resolution.

    Mask2Former predicts a set of (class, mask) queries: `class_queries_logits` `(B, Q, C+1)` (the extra
    slot is the "no-object" class) and `masks_queries_logits` `(B, Q, h, w)`. The standard semantic
    inference combines them as `sem[b,c] = Σ_q softmax_class(b,q)[c] · sigmoid(mask)(b,q)` over the real
    (non-no-object) classes — this is exactly MaskFormer/Mask2Former's `post_process_semantic_segmentation`
    math, kept differentiable here so the trainer's per-pixel focal+dice loss + EMA + TTA work unchanged.

    Pretrained on ADE20k-semantic: the whole Swin + pixel-decoder + transformer-decoder stack is warm-
    started; only the class predictor (`class_predictor`, a Linear -> num_labels+1) is re-initialized to
    the HBD vocabulary. `tiny=True` builds a random-init Swin-tiny micro-config for the CPU smoke test."""

    def __init__(self, num_classes: int, *, hf_id: str | None, pretrained: bool, tiny: bool = False):
        super().__init__()
        from transformers import Mask2FormerConfig, Mask2FormerForUniversalSegmentation

        if pretrained and hf_id:
            # load the FULL ADE-pretrained model (150 labels) then re-head the class predictor to HBD.
            self.model = Mask2FormerForUniversalSegmentation.from_pretrained(hf_id)
            self._reset_class_predictor(num_classes)
        elif tiny:
            from transformers import SwinConfig

            bb = SwinConfig(embed_dim=24, depths=[1, 1, 1, 1], num_heads=[1, 1, 1, 1], window_size=4,
                            out_features=["stage1", "stage2", "stage3", "stage4"])
            cfg = Mask2FormerConfig(backbone_config=bb, num_labels=num_classes, num_queries=10,
                                    feature_size=32, mask_feature_size=32, hidden_dim=32,
                                    encoder_layers=1, decoder_layers=1, dim_feedforward=64)
            self.model = Mask2FormerForUniversalSegmentation(cfg)
        else:
            # non-tiny, non-pretrained: a config-shaped (random-init) model at the checkpoint's capacity.
            cfg = Mask2FormerConfig.from_pretrained(hf_id) if hf_id else Mask2FormerConfig()
            cfg.num_labels = num_classes
            self.model = Mask2FormerForUniversalSegmentation(cfg)

    def _reset_class_predictor(self, num_classes: int):
        """Replace the ADE (150+1)-way class predictor with a fresh (num_classes+1)-way Linear so the model
        outputs the HBD vocabulary; everything else (backbone, pixel decoder, transformer decoder) stays
        warm-started from ADE20k."""
        old = self.model.class_predictor
        new = nn.Linear(old.in_features, num_classes + 1)
        self.model.class_predictor = new
        self.model.config.num_labels = num_classes

    def forward(self, x):
        out = self.model(pixel_values=x)
        class_logits = out.class_queries_logits                   # (B, Q, C+1)
        mask_logits = out.masks_queries_logits                    # (B, Q, h, w)
        # softmax over classes, DROP the no-object slot; sigmoid the masks; combine per the semantic rule.
        class_prob = class_logits.softmax(dim=-1)[..., :-1]       # (B, Q, C)
        mask_prob = mask_logits.sigmoid()                         # (B, Q, h, w)
        semantic = torch.einsum("bqc,bqhw->bchw", class_prob, mask_prob)   # (B, C, h, w)
        return F.interpolate(semantic, size=x.shape[-2:], mode="bilinear", align_corners=False)

    def compute_native_loss(self, x, target):
        """Mask2Former's NATIVE Hungarian-matched mask+class set-prediction loss (`transformers` computes it
        internally given per-image `mask_labels`/`class_labels`). This is how the ADE20k decoder priors
        actually transfer — far stronger than a per-pixel CE proxy on the semantic-combined output, which
        is bounded and saturates focal loss. `target` is an `(B,H,W)` integer label map; we turn each
        present class in an image into one binary-mask instance with that class id (the standard semantic→
        set-prediction conversion). Returns the model's scalar loss (differentiable)."""
        b = target.shape[0]
        mask_labels, class_labels = [], []
        for i in range(b):
            classes = torch.unique(target[i])
            masks = torch.stack([(target[i] == c).to(x.dtype) for c in classes])   # (n,H,W)
            mask_labels.append(masks)
            class_labels.append(classes.long())
        out = self.model(pixel_values=x, mask_labels=mask_labels, class_labels=class_labels)
        return out.loss


# --------------------------------------------------------------------------- factory + introspection
def build_seg_model(arch: str, num_classes: int, *, pretrained: bool = True, image_size: int = 518,
                    tiny: bool = False, freeze_backbone: bool = False, drop_path: float = 0.0,
                    grad_checkpointing: bool = False):
    """Build a segmentation model for `arch`, re-headed to `num_classes`; `forward(x)->logits[B,C,H,W]`."""
    if arch in _DINOV2_VARIANTS:
        return _DINOv2MultiScaleSeg(num_classes, pretrained=pretrained, image_size=image_size,
                                    tiny=tiny, freeze_backbone=freeze_backbone, drop_path=drop_path,
                                    timm_name=_DINOV2_VARIANTS[arch], grad_checkpointing=grad_checkpointing)
    if arch in _SEGFORMER_HF:
        return _SegFormerSeg(num_classes, arch=arch, pretrained=pretrained)
    if arch == "mask2former_small":
        return _Mask2FormerSeg(num_classes, hf_id=None, pretrained=False, tiny=True)
    if arch in _MASK2FORMER_HF:
        return _Mask2FormerSeg(num_classes, hf_id=_MASK2FORMER_HF[arch], pretrained=pretrained, tiny=tiny)
    raise ValueError(f"unknown arch {arch!r}; choose from {available_architectures()}")


def _is_backbone_param(name: str) -> bool:
    # Mask2Former (`_Mask2FormerSeg.model` is a `Mask2FormerForUniversalSegmentation`, whose inner
    # `Mask2FormerModel` is itself named `model` -> params live under `model.model.*`): the entire warm-
    # started stack (Swin backbone + pixel decoder + transformer decoder) is the "backbone" group; the
    # re-initialized class predictor (`model.class_predictor`) is the fresh "head" and gets the high LR.
    if name.startswith("model.class_predictor"):
        return False
    return (name.startswith("backbone.") or name.startswith("model.segformer.")
            or name.startswith("model.model."))


def count_trainable(model, *, group: str = "all") -> int:
    """Count trainable parameters in a group: `all`, `backbone` (the foundation encoder), or `head`."""
    total = 0
    for name, p in model.named_parameters():
        if not p.requires_grad:
            continue
        is_bb = _is_backbone_param(name)
        if group == "all" or (group == "backbone" and is_bb) or (group == "head" and not is_bb):
            total += p.numel()
    return total


def param_groups(model, *, backbone_lr: float, head_lr: float):
    """Two LR groups (encoder vs head) for discriminative fine-tuning — the foundation encoder wants a
    much smaller LR than the freshly-initialized head."""
    bb, head = [], []
    for name, p in model.named_parameters():
        if not p.requires_grad:
            continue
        (bb if _is_backbone_param(name) else head).append(p)
    groups = []
    if bb:
        groups.append({"params": bb, "lr": backbone_lr})
    if head:
        groups.append({"params": head, "lr": head_lr})
    return groups
