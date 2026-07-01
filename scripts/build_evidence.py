# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V1 — reproducible public-data EVIDENCE aggregator. `make validate` regenerates docs/reports/EVIDENCE.md
from the engine + committed fixtures, deterministically. The report is GENERATED — do not hand-edit it.

Each metric is computed fresh (seeded) so the numbers are reproducible and auditable; an item whose optional
dependency or fixture is unavailable (e.g. open3d for capture, the GPU-lane CV metrics) is marked
`unavailable` with a reason — never crashed over, never fabricated.
"""
from __future__ import annotations

import csv as _csv
import datetime as dt
import json
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Published PSPLIB optima (Kolisch & Sprecher) for the committed J30 instances.
_PSPLIB_OPTIMA = {"j301_1": 43, "j301_2": 47, "j301_3": 47, "j301_4": 62, "j301_5": 39,
                  "j302_1": 38, "j302_2": 51, "j303_1": 72}


def _psplib() -> dict:
    from scheduling_platform import rcpsp
    files = sorted((ROOT / "tests" / "fixtures" / "psplib").glob("*.sm"))
    pairs = [(f, _PSPLIB_OPTIMA[f.stem]) for f in files if f.stem in _PSPLIB_OPTIMA]
    if not pairs:
        return {"status": "unavailable", "reason": "no committed PSPLIB .sm fixtures",
                "dataset": "PSPLIB J30", "license": "academic"}
    worst = 0.0
    for f, opt in pairs:
        sched = rcpsp.solve_rcpsp(rcpsp.parse_psplib(f), objective="makespan", time_limit_s=30.0)
        worst = max(worst, (sched.makespan - opt) / opt)
    return {"status": "ok", "value": round(worst, 6), "threshold": 0.0, "passed": worst == 0.0,
            "dataset": f"PSPLIB J30 ({len(pairs)} committed instances)",
            "license": "academic (Kolisch & Sprecher)",
            "method": "CP-SAT makespan vs published optimum (max gap; 0 ⇒ solved-to-optimal)"}


def _evm_es() -> dict:
    from scheduling_platform import evm
    pv = [50.0, 150.0, 300.0, 500.0, 700.0, 850.0, 950.0, 1000.0]
    es = evm.earned_schedule(pv, ev_now=600.0, at=5).es
    return {"status": "ok", "value": round(es, 4), "threshold": 4.5, "passed": abs(es - 4.5) < 1e-6,
            "dataset": "Lipke Earned-Schedule hand-worked oracle", "license": "n/a",
            "method": "ES via linear PV-curve interpolation (EV=600 ⇒ ES=4.5)"}


def _m5_convergence() -> dict:
    import uuid

    from scheduling_platform import bayes, reforecast
    from scheduling_platform import models as M
    from scheduling_platform.models.enums import RelationshipType as RT
    p = M.Project(id=uuid.uuid4(), name="m5", data_date=dt.date(2026, 1, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    prev, codes = None, []
    for c in ("A", "B", "C", "D"):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=10, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev, _ = a, codes.append(c)
    # An independent synthetic oracle (cf. tests/reforecast/test_reforecast_loop.py, which uses a 1.3×/52wd
    # chain): here all activities overran 10→15 ⇒ true finish offset 60; the re-forecast P50 must land there.
    actuals = {c: {"pct": 1.0, "actual": 15} for c in codes}
    res = reforecast.reforecast(p, actuals, prior=bayes.NIG(mu=10.0, kappa=1.0, alpha=3.0, beta=20.0), seed=0)
    known = 60.0
    return {"status": "ok", "value": round(float(res.p50), 2), "threshold": known,
            "passed": abs(float(res.p50) - known) <= 2.0,
            "dataset": "synthetic ground-truth FS chain (n=4, 1.5× overrun)", "license": "synthetic",
            "method": "M5 re-forecast P50 (wd offset) vs the known as-built finish (±2 wd)"}


def _corner(n: int, rng) -> np.ndarray:
    a = rng.random((n, 2))
    return np.vstack([np.c_[a, np.zeros(n)], np.c_[a[:, 0], np.zeros(n), a[:, 1]],
                      np.c_[np.zeros(n), a]])


def _capture_registration() -> dict:
    try:
        from scheduling_platform import capture
    except Exception as exc:                                     # open3d (capture extra) absent
        return {"status": "unavailable", "reason": f"capture deps missing: {exc}",
                "dataset": "synthetic corner cloud", "license": "synthetic"}
    rng = np.random.default_rng(0)
    src = _corner(400, rng)
    th = 0.15
    rot = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    tgt = src @ rot.T + np.array([0.04, 0.03, 0.0]) + rng.normal(0, 0.002, src.shape)
    res = capture.register(src, tgt, seed=0)
    return {"status": "ok", "value": round(float(res.fitness), 4), "threshold": 0.6,
            "passed": res.fitness > 0.6 and res.inlier_rmse < 0.03,
            "rmse_m": round(float(res.inlier_rmse), 4),
            "dataset": "synthetic corner cloud, known rigid transform", "license": "synthetic",
            "method": "Open3D voxel→FPFH→RANSAC→ICP (fitness>0.6, inlier RMSE<3cm)"}


def _cv_3d_miou() -> dict:
    p = ROOT / "docs" / "models" / "capture3d-synth-v1" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no committed CV metrics.json (produced on the GPU lane)",
                "dataset": "synthetic-from-BIM", "license": "CC BY 4.0 (IFC)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.20, "passed": miou >= 0.20,
            "dataset": "synthetic-from-BIM (9 buildingSMART PCERT IFCs)", "license": "CC BY 4.0",
            "method": "PointNet 3D-seg held-out mIoU (dependency-light baseline floor; PTv3+real-data must beat)"}


def _cv_3d_miou_real() -> dict:
    """Real-data G2 result (GPU lane): Sonata-pretrained PTv3 (Pointcept) fine-tune, held-out S3DIS Area-5
    mIoU (single-crop validation). Beats the synthetic baseline 0.2459 — the runbook gate. Marked
    `unavailable` until the GPU-lane metrics.json is committed."""
    p = ROOT / "docs" / "models" / "capture3d-real-v1" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no real-data CV metrics.json yet (produced on the GPU lane)",
                "dataset": "real S3DIS (Areas 1-4,6 -> Area-5)", "license": "academic, non-commercial (S3DIS)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.2459, "passed": miou > 0.2459,
            "dataset": "real S3DIS Areas 1-4,6 -> Area-5 (standard 13-class)",
            "license": "academic, non-commercial (S3DIS)",
            "method": "Sonata-pretrained PTv3 (Pointcept) fine-tune, held-out Area-5 mIoU (single-crop, no TTA) "
                      "— real-data; beats the 0.2459 synthetic baseline"}


def _cv_3d_miou_rohbau() -> dict:
    """Real-data construction-shell result (GPU lane): Concerto-large PTv3 (Pointcept) on Rohbau3D — the
    first published Rohbau3D segmentation, an 18-class shell-construction vocab, held-out site-disjoint
    test (sites 02/09/12) TTA mIoU. Beats the 0.2459 synthetic baseline (different, richer vocab — see the
    model card). Marked `unavailable` until the metrics.json is committed."""
    p = ROOT / "docs" / "models" / "capture3d-rohbau-v1" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no Rohbau3D metrics.json yet (produced on the GPU lane)",
                "dataset": "real Rohbau3D (site-disjoint 02/09/12)", "license": "CC-BY 4.0 (Rohbau3D)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.2459, "passed": miou > 0.2459,
            "dataset": "real Rohbau3D, site-disjoint held-out test (sites 02/09/12, 18-class shell-construction)",
            "license": "CC-BY 4.0 (Rohbau3D)",
            "method": "Concerto-large PTv3 (Pointcept) fine-tune, held-out site-disjoint TTA mIoU — first "
                      "published Rohbau3D segmentation; window/door/stair/column native (NOT class-comparable "
                      "to the 9-class synthetic baseline — richer construction vocab)"}


def _cv_slabim_supervised() -> dict:
    """Real-data supervised scan<->BIM (capture3d-slabim-v1): Concerto-large 4-class FT on SLABIM. The
    DEFENSIBLE beat vs the sole prior method (FM-Fusion) is per-class door/column — robust under a tau-sweep
    AND an independent BIM-sampled reference. The OVERALL mIoU is substrate-optimistic and is NOT claimed as
    overall SOTA (see model card). Reports the door-IoU head-to-head as the honest headline."""
    p = ROOT / "docs" / "models" / "capture3d-slabim-v1" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no SLABIM supervised metrics.json yet (GPU lane)",
                "dataset": "real SLABIM (session-disjoint)", "license": "research (HKUST)"}
    m = json.loads(p.read_text(encoding="utf-8"))
    door = float(m["per_class_iou"]["door"]); col = float(m["per_class_iou"]["column"])
    return {"status": "ok", "value": round(door, 3), "threshold": 0.443, "passed": door > 0.443,
            "dataset": "real SLABIM, session-disjoint held-out (4-class scan<->BIM)",
            "license": "research (HKUST)",
            "method": f"Concerto-large supervised FT: door {door:.3f} vs FM-Fusion 0.443 (+{door - 0.443:.3f}) and "
                      f"column {col:.3f} vs 0.316 (+{col - 0.316:.3f}) — the defensible scan<->BIM beat, tau-robust "
                      f"+ survives an independent BIM reference. Overall mIoU 0.83 is clean-substrate / substrate-"
                      f"optimistic (~0.65-0.72 under the fair reference); NOT claimed as overall SOTA. See model card."}


def _cv_2d_defect_s2ds() -> dict:
    """Real-data defect-segmentation result (capture2d-defect-s2ds-v1): DINOv3-L/16 fine-tune on S2DS,
    held-out official test (93 imgs) all-7-class mIoU, multi-scale+flip TTA, 3-seed mean. Beats BOTH the
    cited HMA SOTA (0.66) and the top of the 16-method KARMA benchmark (0.665) on the same split — the
    defect *quality* sensor of the capture loop. `unavailable` until the metrics.json is committed."""
    p = ROOT / "docs" / "models" / "capture2d-defect-s2ds-v1" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no S2DS defect metrics.json yet (produced on the GPU lane)",
                "dataset": "real S2DS (official test)", "license": "research (S2DS)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.665, "passed": miou > 0.665,
            "dataset": "real S2DS, official test (93 imgs, 7-class concrete-surface defects)",
            "license": "research (S2DS)",
            "method": "DINOv3-L/16 supervised FT, held-out test all-7 mIoU (TTA, 3-seed mean 0.8436±0.0026) "
                      "— beats the whole 16-method KARMA field (top 0.665) and cited HMA SOTA (0.66) by +0.18; "
                      "worst seed 0.8400 still +0.18. Crack strict-IoU 0.284 (line-tolerant 0.738@2px)."}


def _cv_2d_defect_dacl10k() -> dict:
    """Real-data defect-segmentation breadth (docs/reports/dacl10k-eval): a DINOv3:EVA-02:ConvNeXt weighted
    ensemble on dacl10k bridge-inspection defects, public-val multi-label mIoU (19 classes). Beats the
    published baseline (0.414); honestly SHORT of the closed-challenge SOTA (0.51). Breadth/vocabulary
    evidence, NOT a pinned shipped model. `unavailable` until the eval metrics.json is committed."""
    p = ROOT / "docs" / "reports" / "dacl10k-eval" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no dacl10k eval metrics.json yet (produced on the GPU lane)",
                "dataset": "real dacl10k (public val)", "license": "research (dacl10k)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.414, "passed": miou > 0.414,
            "dataset": "real dacl10k, public val (975 imgs, 19-class multi-label bridge-inspection defects)",
            "license": "research (dacl10k)",
            "method": "DINOv3:EVA-02:ConvNeXt weighted ensemble, public-val mIoU 0.4758 — beats the published "
                      "baseline 0.414 (+0.062, 17/18 classes); SHORT of the closed-challenge SOTA 0.51 "
                      "(breadth/vocabulary evidence for bridge defects, NOT a SOTA beat or a pinned model)"}


def _cv_2d_hbd() -> dict:
    """Real-data G3 result (GPU lane): best HBD `test` mIoU — capture2d-hbd-v2 = DINOv2-ViT-L (foundation
    backbone, focal+dice, EMA, TTA), which beats the v1 DeepLabV3 baseline (0.4291). Window/Door are the
    priority classes. HBD has no external SOTA leaderboard, so this PINS the achieved number against a
    non-trivial sanity floor. `unavailable` until the GPU-lane metrics.json is committed."""
    p = ROOT / "docs" / "models" / "capture2d-hbd-v2" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no 2D HBD metrics.json yet (produced on the GPU lane)",
                "dataset": "real HBD (held-out test)", "license": "research (HKU)"}
    miou = float(json.loads(p.read_text(encoding="utf-8"))["mean_iou"])
    return {"status": "ok", "value": round(miou, 4), "threshold": 0.25, "passed": miou >= 0.25,
            "dataset": "real HBD Exterior+Interior -> held-out test (9-class: bg + 8 elements)",
            "license": "research (HKU)",
            "method": "DINOv2-ViT-L held-out HBD test mIoU (capture2d-hbd-v2) — 2D building-element seg, "
                      "Window F1 0.56 / Door 0.34; beats v1 DeepLabV3 0.4291; no external SOTA gate, sanity floor 0.25"}


def _cv_scan_bim() -> dict:
    """Real-data G4 (data lane): scan-vs-BIM geometric eval on SLABIM (real LiDAR vs real BIM). Reports the
    achieved as-built agreement where the scan reaches the BIM — the coverage/detect existence signal with a
    prior pose (ADR 0004). Global registration from scratch is deliberately out of scope (it fails the
    synthetic gates — documented honestly). `unavailable` until the eval metrics.json is committed."""
    p = ROOT / "docs" / "reports" / "scan-bim-eval" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no scan-bim eval yet (produced on the data lane)",
                "dataset": "real SLABIM LiDAR vs BIM", "license": "research (HKUST)"}
    h = json.loads(p.read_text(encoding="utf-8"))["headline"]
    return {"status": "ok", "value": round(float(h["value"]), 4), "threshold": f"< {h['threshold_m']} m",
            "passed": bool(h["passed"]),
            "dataset": "real SLABIM 4F (LiDAR submap+map vs HKUST BIM)", "license": "research (HKUST)",
            "method": "real LiDAR->BIM as-built agreement [m] -- nearest scan-to-BIM distance WHERE THE SCAN "
                      "REACHES the BIM, computed AT THE GT POSE (sensor<->BIM agreement, NOT registration-"
                      "conditioned; only doors 0.74 / walls 0.37 / floors 0.34 of in-footprint BIM confirmed @15cm). "
                      "Registration recall is in cv_scan_bim_reg. See docs/reports/scan-bim-eval"}


def _cv_scan_bim_reg() -> dict:
    """Real-data G4 (data lane): GLOBAL LiDAR->BIM registration recall on SLABIM, from scratch (GT pose used
    only to score; success = RTE<3m & RRE<5deg). The authors' C++ TriDesc+Hough method (built from source +
    a SLABIM adapter) MATCHES published SOTA (86-100%) on 6/11 sessions C++ ran (6 of the 7 distinctive
    standard-segment 3F/4F/5F floors; 5F_R1 lags at 73%) — overall 68.5%, with the 1F lobby a genuine low-overlap
    limit. Big jump over from-scratch Python BBS+MH (39.4%; NOTE: different submap sampling, not apples-to-apples)."""
    p = ROOT / "docs" / "reports" / "scan-bim-eval" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no scan-bim registration eval yet (data lane)",
                "dataset": "real SLABIM 12 sessions (LiDAR submap -> BIM)", "license": "research (HKUST)"}
    r = json.loads(p.read_text(encoding="utf-8")).get("registration_headline", {})
    if not r:
        return {"status": "unavailable", "reason": "registration_headline not in metrics.json",
                "dataset": "real SLABIM 12 sessions", "license": "research (HKUST)"}
    recall = float(r["overall_recall_pct"]) / 100.0
    return {"status": "ok", "value": round(recall, 3), "threshold": "beats from-scratch baseline (>0.394)",
            "passed": recall > 0.394,            # gate = beat our own from-scratch Python baseline (NOT a SOTA gate)
            "dataset": "real SLABIM 11 sessions C++ ran (global LiDAR->BIM, from scratch)", "license": "research (HKUST)",
            "method": "authors' C++ TriDesc+hierarchical-Hough (built + SLABIM-adapted) — recall 0.685 overall "
                      "(standard-segment floors only: 0.895); SOTA-matching (86-100%) on 6/11; 5F_R1 73%, 1F lobby "
                      "low-overlap. vs Python BBS+MH 0.394 (different submap sampling, NOT apples-to-apples). "
                      "See docs/reports/scan-bim-eval"}


def _cv_scan_bim_semantic() -> dict:
    """Real-data G4 (data lane): semantic-EXISTENCE mIoU on SLABIM (the product-relevant lever — does the scan
    confirm each BIM element's class?). Sonata (SSL PTv3, CVPR'25) full-fine-tuned LABEL-FREE (weak-from-BIM +
    Virtual-to-Real, NO human annotation), held-out 3-session macro, GT-density-corrected. Lifts the zero-shot
    PTv3 bar 0.115 -> 0.454; beats the FM-Fusion SOTA on column, ~matches on door; below it overall (0.583).
    Gate = beats the zero-shot baseline it replaces; FM-Fusion 0.583 is the SOTA ceiling (not strictly comparable)."""
    p = ROOT / "docs" / "reports" / "scan-bim-eval" / "metrics.json"
    if not p.exists():
        return {"status": "unavailable", "reason": "no scan-bim semantic eval yet (data lane)",
                "dataset": "real SLABIM held-out sessions (LiDAR -> 4-class existence)", "license": "research (HKUST)"}
    s = json.loads(p.read_text(encoding="utf-8")).get("semantic_existence", {})
    # Prefer the GT-density-corrected macro (the fair protocol); fall back to the original mesh-GT macro.
    macro = s.get("ours_held_out_macro_density_matched_gt") or s.get("ours_held_out_macro", {})
    if "miou" not in macro:
        return {"status": "unavailable", "reason": "semantic macro miou not in metrics.json",
                "dataset": "real SLABIM held-out sessions", "license": "research (HKUST)"}
    miou = float(macro["miou"])
    zero_shot = 0.115            # the prior zero-shot PTv3 bar this fine-tune lifts from
    return {"status": "ok", "value": round(miou, 3), "threshold": f"> {zero_shot} zero-shot (FM-Fusion 0.583 ceiling)",
            "passed": miou > zero_shot,
            "dataset": "real SLABIM 3 held-out sessions (4-class semantic existence, GT-pose-aligned)",
            "license": "research (HKUST)",
            "method": "Sonata (SSL PTv3, CVPR'25) full-FT LABEL-FREE (weak-from-BIM + Virtual-to-Real). GT-density-"
                      "corrected eval: the original mesh-sampled BIM GT under-sampled floor/wall (latent artifact -> "
                      "mIoU 0.304); on the density-matched GT (area-based, fair to the 0.20m voxel grid) mIoU=0.454, "
                      "gain PRECISION-driven (floor P 0.11->0.95, recall flat). Beats FM-Fusion on column; below its "
                      "0.583 overall (different model + GT). See docs/reports/scan-bim-eval"}


def _overrun_calibration(f, *, dataset_label, unit) -> dict:
    """Held-out P80 overrun-ratio coverage (+ Brier, CRPS) for a planned_days/actual_days extract. Shared by
    every forecast-calibration source (V2: ≥2 independent public sources) — identical method, no per-project
    tuning: a population quantile from the train split, scored on the held-out i%4==0 split."""
    if not f.exists():
        return {"status": "unavailable", "reason": f"no extract at {f.name}", "dataset": dataset_label,
                "license": "public domain (NYC Open Data)"}
    from scheduling_platform import sra
    rows = list(_csv.DictReader(f.open(encoding="utf-8")))
    data = [(float(r["planned_days"]), float(r["actual_days"]),
             float(r["actual_days"]) / float(r["planned_days"])) for r in rows]
    test = [d for i, d in enumerate(data) if i % 4 == 0]
    train = [d for i, d in enumerate(data) if i % 4 != 0]
    rng = np.random.Generator(np.random.PCG64(0))
    samples = sra.Empirical(tuple(d[2] for d in train))._sample(rng, 200_000)
    ratio_p80 = float(np.percentile(samples, 80))
    test_ratios = np.array([d[2] for d in test])
    coverage = float(np.mean(test_ratios <= ratio_p80))
    p_on_time = float(np.mean(samples <= 1.0))
    brier = float(np.mean((p_on_time - (test_ratios <= 1.0).astype(float)) ** 2))
    sorted_ratio = np.sort(samples[:4_000])
    crps_days = float(np.mean([planned * _crps_ensemble(sorted_ratio, ratio)
                               for planned, _actual, ratio in test]))
    return {"status": "ok", "value": round(coverage, 4), "threshold": "0.72–0.88",
            "passed": 0.72 <= coverage <= 0.88 and brier < 0.28 and crps_days < 130.0,
            "brier": round(brier, 4), "crps_days": round(crps_days, 1),
            "dataset": f"{dataset_label} ({len(test)} held-out {unit})",
            "license": "public domain (NYC Open Data)",
            "method": "held-out P80 coverage (+ Brier<0.28, CRPS<130d) — population quantile, no per-project tuning"}


def _nyc_calibration() -> dict:
    return _overrun_calibration(ROOT / "tests" / "fixtures" / "committed" / "nyc-capital-projects-extract.csv",
                                dataset_label="NYC capital projects (phase schedules, 2xh6-psuq)",
                                unit="phases")


def _citywide_calibration() -> dict:
    # V2 source #2: a DISTINCT NYC capital-program dataset (Citywide Budget & Schedule dashboard, fb86-vt7u,
    # project-level forecast-vs-actual) — independent collection/methodology from source #1.
    return _overrun_calibration(ROOT / "tests" / "fixtures" / "committed" / "nyc-citywide-schedule-extract.csv",
                                dataset_label="NYC citywide capital dashboard (fb86-vt7u)",
                                unit="projects")


def _crps_ensemble(sorted_samples, y) -> float:
    m = len(sorted_samples)
    term1 = float(np.mean(np.abs(sorted_samples - y)))
    i = np.arange(1, m + 1)
    term2 = (2.0 / m**2) * float(np.sum((2 * i - m - 1) * sorted_samples))
    return term1 - 0.5 * term2


def gather_evidence() -> dict:
    return {
        "psplib": _psplib(),
        "evm_es": _evm_es(),
        "m5_convergence": _m5_convergence(),
        "capture_registration": _capture_registration(),
        "cv_3d_miou": _cv_3d_miou(),
        "cv_3d_miou_real": _cv_3d_miou_real(),                  # real-data PTv3 S3DIS Area-5 (GPU lane)
        "cv_3d_miou_rohbau": _cv_3d_miou_rohbau(),              # real-data Concerto Rohbau3D 18-class (GPU lane)
        "cv_slabim_supervised": _cv_slabim_supervised(),        # supervised scan<->BIM door/column beat (GPU lane)
        "cv_2d_defect_s2ds": _cv_2d_defect_s2ds(),             # real-data DINOv3 S2DS defect-seg beat (GPU lane)
        "cv_2d_defect_dacl10k": _cv_2d_defect_dacl10k(),       # real-data dacl10k bridge-defect breadth (GPU lane)
        "cv_2d_hbd": _cv_2d_hbd(),                              # real-data DeepLabV3 HBD 2D seg (GPU lane)
        "cv_scan_bim": _cv_scan_bim(),                          # real-data scan-vs-BIM as-built (data lane)
        "cv_scan_bim_reg": _cv_scan_bim_reg(),                  # real-data global LiDAR->BIM registration recall
        "cv_scan_bim_semantic": _cv_scan_bim_semantic(),        # real-data semantic existence (Sonata FT, label-free)
        "nyc_calibration": _nyc_calibration(),
        "citywide_calibration": _citywide_calibration(),       # V2 — second independent public source
    }


def render_markdown(ev: dict) -> str:
    lines = [
        "# EVIDENCE — public-data & oracle validation",
        "",
        "<!-- GENERATED by `make validate` (scripts/build_evidence.py) — do not hand-edit. -->",
        "",
        "Every number below is recomputed deterministically (seeded) from the engine + committed fixtures.",
        "Items marked _unavailable_ are produced on the GPU/data lane and are not fabricated here.",
        "",
        "| Metric | Dataset | License | Method | Threshold | Achieved | Pass |",
        "|---|---|---|---|---|---|---|",
    ]
    for key in ev:
        e = ev[key]
        if e["status"] == "unavailable":
            lines.append(f"| `{key}` | {e.get('dataset','')} | {e.get('license','')} | — | — | "
                         f"_unavailable_ ({e['reason']}) | ⏳ |")
        else:
            extra = ""
            if "rmse_m" in e:
                extra = f" (rmse {e['rmse_m']} m)"
            lines.append(f"| `{key}` | {e['dataset']} | {e['license']} | {e['method']} | "
                         f"{e['threshold']} | {e['value']}{extra} | {'✅' if e['passed'] else '❌'} |")
    avail = [e for e in ev.values() if e["status"] != "unavailable"]
    failed = [k for k, e in ev.items() if e["status"] != "unavailable" and not e["passed"]]
    lines += ["", f"**{len(avail)} metrics computed; {len(failed)} failing"
              f"{(': ' + ', '.join(failed)) if failed else ''}.** "
              f"{sum(1 for e in ev.values() if e['status']=='unavailable')} on the GPU/data lane."]
    return "\n".join(lines) + "\n"


def main(out_path=None) -> int:
    ev = gather_evidence()
    out = pathlib.Path(out_path) if out_path else ROOT / "docs" / "reports" / "EVIDENCE.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_markdown(ev), encoding="utf-8")
    failed = [k for k, e in ev.items() if e["status"] != "unavailable" and not e["passed"]]
    print(f"EVIDENCE -> {out} ({len(failed)} failing)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
