# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""G3-v2 segmentation backbones: foundation-model encoders (DINOv2 ViT) + transformer segmenters
(SegFormer) re-headed to the HBD vocabulary, behind ONE interface — `build_seg_model(arch, num_classes)`
returns an `nn.Module` whose `forward(x[B,3,H,W]) -> logits[B,num_classes,H,W]` at the INPUT resolution.
This is the #1 lever for the 2,353-image HBD set, so it gets failing tests first.

CPU-fast + offline: tests build the models with `pretrained=False` (random init, no HuggingFace download)
and tiny configs. The real GPU run loads the pretrained foundation weights. RED until
`capture_ml.backbones2d` exists.
"""
from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch

from scheduling_platform.capture_ml import backbones2d


def test_lists_expected_architectures():
    archs = set(backbones2d.available_architectures())
    # the v2 candidates: a DINOv2 ViT foundation backbone + a SegFormer transformer segmenter.
    assert "dinov2_vitl_linear" in archs
    assert "segformer_b0" in archs        # tiny variant used for the CPU smoke; b4/b5 for the real run
    # v2.1: a seg-PRETRAINED Mask2Former decoder (ADE20k's 150 classes already include
    # wall/window/door/ceiling/floor/column — exactly HBD's ontology, so the mask-classification
    # decoder transfers far better than a from-scratch head). `mask2former_small` is the tiny CPU
    # smoke variant; `mask2former_swin_large_ade` is the real run.
    assert "mask2former_swin_large_ade" in archs
    assert "mask2former_small" in archs


def test_build_dinov2_linear_forward_shape_cpu():
    # tiny offline build (random init, small img) — a 14-patch ViT needs a 14-divisible input.
    model = backbones2d.build_seg_model("dinov2_vitl_linear", num_classes=9,
                                        pretrained=False, image_size=70, tiny=True)
    x = torch.randn(2, 3, 70, 70)
    out = model(x)
    assert out.shape == (2, 9, 70, 70)            # logits upsampled to the input resolution
    assert torch.isfinite(out).all()


def test_lists_dinov2_giant_architecture():
    # v2.2 lever: a BIGGER DINOv2 foundation encoder (ViT-g/14, 1.1B params) under the same multi-scale
    # head — the proven ViT-L recipe scaled up. It (and the register-token variant) must be selectable.
    archs = set(backbones2d.available_architectures())
    assert "dinov2_vitg_linear" in archs
    assert "dinov2_vitg_reg_linear" in archs


def test_build_dinov2_giant_forward_shape_cpu():
    # the ViT-g wrapper shares the multi-scale-head contract: forward(x[B,3,H,W]) -> logits at input res.
    model = backbones2d.build_seg_model("dinov2_vitg_linear", num_classes=9,
                                        pretrained=False, image_size=70, tiny=True)
    x = torch.randn(2, 3, 70, 70)
    out = model(x)
    assert out.shape == (2, 9, 70, 70)
    assert torch.isfinite(out).all()


def test_dinov2_giant_param_groups_and_backward():
    # discriminative LRs + finite gradients must work for the ViT-g variant exactly as for ViT-L.
    model = backbones2d.build_seg_model("dinov2_vitg_linear", num_classes=5,
                                        pretrained=False, image_size=70, tiny=True)
    groups = backbones2d.param_groups(model, backbone_lr=2e-5, head_lr=2e-4)
    lrs = {g["lr"] for g in groups}
    assert 2e-5 in lrs and 2e-4 in lrs
    assert backbones2d.count_trainable(model, group="backbone") > 0
    assert backbones2d.count_trainable(model, group="head") > 0
    out = model(torch.randn(1, 3, 70, 70))
    out.float().pow(2).mean().backward()
    grads = [p.grad for p in model.parameters() if p.requires_grad]
    assert any(g is not None and torch.isfinite(g).all() and g.abs().sum() > 0 for g in grads)


def test_dinov2_grad_checkpointing_runs_and_matches_eval_output():
    # grad-checkpointing trades compute for memory so the 1.1B ViT-g fits 24GB; it must NOT change the
    # (eval-mode) forward output and must still backprop finite gradients in train mode.
    def build(gc):
        torch.manual_seed(3)
        return backbones2d.build_seg_model("dinov2_vitg_linear", num_classes=4, pretrained=False,
                                           image_size=70, tiny=True, grad_checkpointing=gc)
    x = torch.randn(1, 3, 70, 70)
    m_off, m_on = build(False), build(True)
    m_on.load_state_dict(m_off.state_dict())      # identical weights
    m_off.eval()
    m_on.eval()
    with torch.no_grad():
        assert torch.allclose(m_off(x), m_on(x), atol=1e-4)
    m_on.train()
    m_on(x).float().pow(2).mean().backward()
    grads = [p.grad for p in m_on.parameters() if p.requires_grad]
    assert any(g is not None and torch.isfinite(g).all() and g.abs().sum() > 0 for g in grads)


def test_build_segformer_forward_shape_cpu():
    model = backbones2d.build_seg_model("segformer_b0", num_classes=9, pretrained=False, image_size=64)
    x = torch.randn(2, 3, 64, 64)
    out = model(x)
    assert out.shape == (2, 9, 64, 64)
    assert torch.isfinite(out).all()


def test_forward_is_deterministic_with_fixed_seed():
    def build_and_run():
        torch.manual_seed(7)
        m = backbones2d.build_seg_model("segformer_b0", num_classes=5, pretrained=False, image_size=64)
        m.eval()
        torch.manual_seed(0)
        x = torch.randn(1, 3, 64, 64)
        with torch.no_grad():
            return m(x)
    assert torch.equal(build_and_run(), build_and_run())


def test_backward_produces_gradients():
    model = backbones2d.build_seg_model("segformer_b0", num_classes=4, pretrained=False, image_size=64)
    x = torch.randn(1, 3, 64, 64)
    out = model(x)
    loss = out.float().pow(2).mean()
    loss.backward()
    grads = [p.grad for p in model.parameters() if p.requires_grad]
    assert any(g is not None and torch.isfinite(g).all() and g.abs().sum() > 0 for g in grads)


def test_dinov2_freeze_backbone_leaves_head_trainable():
    # frozen-encoder mode: the ViT params are frozen but the seg head still trains (LoRA/linear-probe lever).
    model = backbones2d.build_seg_model("dinov2_vitl_linear", num_classes=9, pretrained=False,
                                        image_size=70, tiny=True, freeze_backbone=True)
    enc_trainable = backbones2d.count_trainable(model, group="backbone")
    head_trainable = backbones2d.count_trainable(model, group="head")
    assert enc_trainable == 0           # encoder frozen
    assert head_trainable > 0           # head still learns


def test_dinov2_accepts_input_size_different_from_build_size():
    # multi-scale TTA feeds scaled crops, so the ViT must accept a patch-divisible size != its build size
    # (dynamic positional-embedding interpolation). Build at 70, run at 98 — both 14-divisible.
    model = backbones2d.build_seg_model("dinov2_vitl_linear", num_classes=9, pretrained=False,
                                        image_size=70, tiny=True)
    model.eval()
    with torch.no_grad():
        out = model(torch.randn(1, 3, 98, 98))
    assert out.shape == (1, 9, 98, 98)        # logits returned at the (new) input resolution


def test_build_mask2former_forward_shape_cpu():
    # tiny offline build (random init): Mask2Former's mask-classification head is combined into
    # per-pixel semantic logits at the INPUT resolution, so the forward signature matches the others.
    model = backbones2d.build_seg_model("mask2former_small", num_classes=9, pretrained=False,
                                        image_size=64, tiny=True)
    x = torch.randn(2, 3, 64, 64)
    out = model(x)
    assert out.shape == (2, 9, 64, 64)            # per-pixel semantic logits at input resolution
    assert torch.isfinite(out).all()


def test_mask2former_backward_produces_gradients():
    model = backbones2d.build_seg_model("mask2former_small", num_classes=5, pretrained=False,
                                        image_size=64, tiny=True)
    x = torch.randn(1, 3, 64, 64)
    out = model(x)
    loss = out.float().pow(2).mean()
    loss.backward()
    grads = [p.grad for p in model.parameters() if p.requires_grad]
    assert any(g is not None and torch.isfinite(g).all() and g.abs().sum() > 0 for g in grads)


def test_mask2former_param_groups_split_backbone_from_head():
    # discriminative LRs: the Swin/pixel-decoder/transformer-decoder ENCODER stack (warm-started from
    # ADE20k) must form a separate, lower-LR group from the freshly re-initialized class head.
    model = backbones2d.build_seg_model("mask2former_small", num_classes=9, pretrained=False,
                                        image_size=64, tiny=True)
    groups = backbones2d.param_groups(model, backbone_lr=1e-5, head_lr=1e-3)
    lrs = {g["lr"] for g in groups}
    assert 1e-5 in lrs and 1e-3 in lrs            # both an encoder group and a head group exist
    assert backbones2d.count_trainable(model, group="backbone") > 0
    assert backbones2d.count_trainable(model, group="head") > 0


def test_mask2former_native_loss_trains_the_set_predictor():
    # Mask2Former's strength is its NATIVE Hungarian-matched mask+class set-prediction loss (the ADE20k
    # priors transfer through it, unlike a per-pixel CE proxy on the semantic-combined output). The wrapper
    # must expose `compute_native_loss(x, target_int_mask) -> scalar` that builds per-image (binary mask,
    # class) label sets from the integer target and returns the model's own loss; it must be finite and
    # backprop gradients into the (re-initialized) class predictor.
    model = backbones2d.build_seg_model("mask2former_small", num_classes=5, pretrained=False,
                                        image_size=64, tiny=True)
    model.train()
    x = torch.randn(2, 3, 64, 64)
    target = torch.randint(0, 5, (2, 64, 64))
    loss = model.compute_native_loss(x, target)
    assert loss.ndim == 0 and torch.isfinite(loss)
    loss.backward()
    g = model.model.class_predictor.weight.grad
    assert g is not None and torch.isfinite(g).all() and g.abs().sum() > 0


def test_mask2former_native_loss_handles_background_only_image():
    # an all-background target (a real HBD edge case: some crops contain no foreground element) must still
    # yield a finite loss (one class present) — no NaN/crash from an empty instance set.
    model = backbones2d.build_seg_model("mask2former_small", num_classes=5, pretrained=False,
                                        image_size=64, tiny=True)
    model.train()
    x = torch.randn(1, 3, 64, 64)
    target = torch.zeros(1, 64, 64, dtype=torch.long)        # all background (class 0)
    loss = model.compute_native_loss(x, target)
    assert loss.ndim == 0 and torch.isfinite(loss)


def test_mask2former_accepts_input_size_different_from_build_size():
    # multi-scale TTA feeds scaled crops, so the model must accept a size != its build size.
    model = backbones2d.build_seg_model("mask2former_small", num_classes=9, pretrained=False,
                                        image_size=64, tiny=True)
    model.eval()
    with torch.no_grad():
        out = model(torch.randn(1, 3, 96, 96))
    assert out.shape == (1, 9, 96, 96)


def test_rejects_unknown_arch():
    with pytest.raises(ValueError):
        backbones2d.build_seg_model("not_a_model", num_classes=9)
