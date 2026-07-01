# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Reality-capture mapping (Phase 4, part 1 — §6.5; ADR 0004/0007/0001).

The differentiating layer: turn a captured cloud into confidence-scored progress observations mapped
onto the schedule graph. We INTEGRATE capture and OWN the mapping (ADR 0004) — registration + geometric
coverage + element↔activity↔zone roll-up → a `ProgressObservation` that feeds the same confidence-gated
ingest as manual actuals (`progress.py`). Observations are evidence: they reference activities only by
value and never mutate an authoring entity or a baseline (ADR 0001/0007).

Semantic class confirmation is a PLUGGABLE hook (geometric default) — per ADR 0004 we lean on geometric
coverage + at most a lightweight/pretrained classifier and do NOT claim SOTA CV (proprietary CV is
year 2+). open3d is the only heavy dependency and lives in the opt-in `capture` extra.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import open3d as o3d

# Registration gates (spec §7.5) and detection defaults.
FITNESS_GATE = 0.6
RMSE_GATE = 0.03          # 3 cm
DEFAULT_VOXEL = 0.03
DEFAULT_TAU = 0.03        # a captured point this close to the element surface "covers" it
DEFAULT_THETA = 0.5       # installed if coverage exceeds this
DEFAULT_TOLERANCE = 0.02  # geometric deviation beyond this is a defect

# Tri-state element credit (+ the absent state) — defined in a dependency-light module and re-exported here
# so the forecast lane (rework/reforecast) can import them without pulling in open3d (ADR 0004).
from .capture_states import (  # noqa: E402,F401  (re-export: capture.NOT_DETECTED etc. stay the public API)
    INSTALLED_DEFECTIVE,
    NOT_DETECTED,
    VERIFIED_ACCEPTABLE,
    VISIBLE_INSTALLED,
)


@dataclass
class RegistrationResult:
    fitness: float
    inlier_rmse: float
    transformation: object        # 4x4 numpy array (or None when supplied for testing)
    confirmed: bool               # fitness > gate AND inlier_rmse < gate
    confidence: float             # [0,1] — folded into the observation; below gate stays < 1


@dataclass
class Detection:
    bim_guid: str
    state: str = NOT_DETECTED
    coverage: float = 0.0
    quality: float = 0.0          # earned-credit multiplier q ∈ [0,1]; defective < 1, absent = 0
    confidence: float = 0.0
    deviation: object = None
    defect_class: object = None   # semantic defect type (e.g. "crack"/"spalling") if a defect model flagged one
    detected: bool = False


@dataclass
class MapEntry:
    """One row of the element↔activity↔zone map (ADR 0007), by value (a BIM guid + a code)."""
    bim_guid: str
    activity_code: str
    weight: float = 1.0
    zone: object = None
    cost_code: object = None


def _pcd(points) -> o3d.geometry.PointCloud:
    pc = o3d.geometry.PointCloud()
    pc.points = o3d.utility.Vector3dVector(np.asarray(points, dtype=float))
    return pc


def register(source, target, *, voxel: float = DEFAULT_VOXEL, seed: int = 0) -> RegistrationResult:
    """Voxel downsample → estimate normals → FPFH → Fast Global Registration (deterministic) → point-to-plane
    ICP refine. Gates as-built confirmation on fitness > 0.6 AND inlier_rmse < 3 cm; carries a confidence
    score; below the gate it is NOT confirmed (flagged for review by the caller). `seed` is retained for API
    stability and to pin any RNG fallback path, but FGR itself is deterministic (no random sampling)."""
    np.random.seed(seed)                     # pin any numpy-RNG fallback path (FGR itself is deterministic)
    try:
        o3d.utility.random.seed(seed)        # harmless with FGR; kept so a future RANSAC path stays seeded
    except AttributeError:  # pragma: no cover - older open3d without the helper
        pass

    src, tgt = _pcd(source).voxel_down_sample(voxel), _pcd(target).voxel_down_sample(voxel)
    normals = o3d.geometry.KDTreeSearchParamHybrid(radius=voxel * 2, max_nn=30)
    for pc in (src, tgt):
        pc.estimate_normals(normals)
        pc.orient_normals_to_align_with_direction()   # deterministic normal sign → stable FPFH descriptors
    feat = o3d.geometry.KDTreeSearchParamHybrid(radius=voxel * 5, max_nn=100)
    sf = o3d.pipelines.registration.compute_fpfh_feature(src, feat)
    tf = o3d.pipelines.registration.compute_fpfh_feature(tgt, feat)

    dist = voxel * 1.5
    # Fast Global Registration (FGR) for the coarse alignment instead of RANSAC: FGR is DETERMINISTIC (no
    # random sampling), so the gate no longer depends on thread scheduling. RANSAC's seed/thread behaviour in
    # open3d 0.19 left the result flaky across a shared process (the mutual-filter correspondence count drifted
    # 94<->137 run to run, occasionally seeding a basin ICP couldn't recover under the 3 cm gate). FGR + the
    # point-to-plane ICP refine below gives a stable, repeatable alignment on this well-constrained input.
    fgr = o3d.pipelines.registration.registration_fgr_based_on_feature_matching(
        src, tgt, sf, tf,
        o3d.pipelines.registration.FastGlobalRegistrationOption(maximum_correspondence_distance=dist))
    icp = o3d.pipelines.registration.registration_icp(
        src, tgt, dist, fgr.transformation,
        o3d.pipelines.registration.TransformationEstimationPointToPlane())

    fitness, rmse = float(icp.fitness), float(icp.inlier_rmse)
    confirmed = fitness > FITNESS_GATE and rmse < RMSE_GATE
    base = max(0.0, min(1.0, fitness))
    confidence = round(base * (1.0 if confirmed else 0.5), 4)
    return RegistrationResult(fitness=fitness, inlier_rmse=rmse,
                              transformation=np.asarray(icp.transformation),
                              confirmed=confirmed, confidence=confidence)


def coverage(element_pts, scene_pts, *, tau: float = DEFAULT_TAU) -> float:
    """Coverage(e) = (element surface points with a captured point within τ) / (expected sampled
    surface). A geometric, model-agnostic existence signal (ADR 0004 — own the mapping, not the CV)."""
    el = np.asarray(element_pts, dtype=float)
    sc = np.asarray(scene_pts, dtype=float)
    if el.size == 0 or sc.size == 0:
        return 0.0
    kdt = o3d.geometry.KDTreeFlann(_pcd(sc))
    hits = sum(1 for p in el if kdt.search_radius_vector_3d(p, tau)[0] > 0)
    return hits / len(el)


def detect(*, bim_guid: str, element_pts, scene_pts, ifc_class=None, classifier=None,
           tau: float = DEFAULT_TAU, theta: float = DEFAULT_THETA,
           tolerance: float = DEFAULT_TOLERANCE, deviation=None,
           defect_severity: float | None = None, defect_class=None) -> Detection:
    """Element existence + tri-state credit. Installed if coverage > θ AND the class is confirmed (the
    classifier hook; geometric default confirms). A geometric deviation beyond tolerance REDUCES the earned
    credit and never increases it.

    `defect_severity` ∈ [0,1] is an optional SEMANTIC defect signal from a defect-segmentation model
    (capture2d-defect-*, via `defect_bridge`) — e.g. cracking/spalling/corrosion on the element. A defect
    (severity > 0) downgrades the element to INSTALLED_DEFECTIVE and caps credit at `1 - severity`, taking
    the WORST of the geometric and semantic quality (a defect can only reduce credit, never raise it). With
    `defect_severity=None` (default) behaviour is identical to the geometric-only path."""
    cov = coverage(element_pts, scene_pts, tau=tau)
    class_ok = True if classifier is None else bool(
        classifier(bim_guid=bim_guid, ifc_class=ifc_class, coverage=cov))
    confidence = round(max(0.0, min(1.0, cov)), 4)

    if not (cov > theta and class_ok):
        return Detection(bim_guid=bim_guid, state=NOT_DETECTED, coverage=cov, quality=0.0,
                         confidence=confidence, deviation=deviation, detected=False)
    # geometric QC (unchanged)
    if deviation is None:
        state, quality = VISIBLE_INSTALLED, 1.0
    elif deviation > tolerance:
        # monotone in the deviation; strictly < 1 so a defect can never out-earn an acceptable element.
        state, quality = INSTALLED_DEFECTIVE, max(0.0, tolerance / deviation)
    else:
        state, quality = VERIFIED_ACCEPTABLE, 1.0
    # semantic defect QC (a detected defect downgrades + can only REDUCE credit; worst-case of the two)
    flagged = None
    if defect_severity is not None and defect_severity > 0.0:
        sev = max(0.0, min(1.0, float(defect_severity)))
        state, quality, flagged = INSTALLED_DEFECTIVE, min(quality, 1.0 - sev), defect_class
    return Detection(bim_guid=bim_guid, state=state, coverage=cov, quality=quality,
                     confidence=confidence, deviation=deviation, defect_class=flagged, detected=True)


def _quality(detections: dict, guid: str) -> float:
    d = detections.get(guid)
    return d.quality if (d is not None and d.detected) else 0.0


def _weighted(entries, detections, key) -> dict:
    acc = defaultdict(lambda: [0.0, 0.0])     # key -> [Σ w·q, Σ w]
    for e in entries:
        k = key(e)
        if k is None:
            continue
        acc[k][0] += e.weight * _quality(detections, e.bim_guid)
        acc[k][1] += e.weight
    return {k: num / den for k, (num, den) in acc.items() if den > 0}


def aggregate_pct(entries, detections: dict) -> dict:
    """Activity %C_a = Σ(w · I_detected · q_quality) / Σ(w) over its mapped elements (ADR 0007)."""
    return _weighted(entries, detections, key=lambda e: e.activity_code)


def aggregate_zone_pct(entries, detections: dict) -> dict:
    """Zone-level (LBMS) roll-up of the same weighted credit — the location aggregation the flowline +
    reality-capture share."""
    return _weighted(entries, detections, key=lambda e: e.zone)


def to_observations(entries, detections: dict, *, project_id, status_ts, provenance_uri,
                    source_system: str = "capture", registration: RegistrationResult | None = None) -> list:
    """Emit one confidence-scored ProgressObservation payload per activity, ready for `progress.ingest`.
    Confidence folds the registration confidence with the contributing detections' confidence, so a
    below-gate registration yields a low-confidence observation that ingest routes to human review.
    Carries the capture-frame pointer as provenance and references elements/activities only by value."""
    reg_conf = registration.confidence if registration is not None else 1.0
    pct = aggregate_pct(entries, detections)
    by_act: dict = defaultdict(list)
    for e in entries:
        by_act[e.activity_code].append(e)

    observations = []
    for code, es in by_act.items():
        guids = [e.bim_guid for e in es]
        if not any(g in detections for g in guids):
            continue                                   # no captured evidence → emit nothing (never fabricate)
        zones = sorted({e.zone for e in es if e.zone is not None})
        # Fold confidence over ALL mapped elements: an unobserved element contributes 0, so a
        # partially-observed activity is honestly less certain and routes to review — confidence
        # tracks observation completeness the same way est_pct does.
        det_mean = sum(detections[g].confidence if g in detections else 0.0 for g in guids) / len(guids)
        est_pct = max(0.0, min(1.0, pct.get(code, 0.0)))   # producer keeps %C in [0,1] (ADR 0007 / ingest)
        observations.append({
            "project_id": project_id,
            "status_ts": status_ts,
            "source_system": source_system,
            "confidence": round(max(0.0, min(1.0, reg_conf * det_mean)), 4),
            "provenance_uri": provenance_uri,          # the capture frame/file pointer (ADR 0007)
            "candidate_activity": [code],
            "est_pct": round(est_pct, 6),
            "implicated_guid": guids,
            "location": zones or None,
        })
    return observations
