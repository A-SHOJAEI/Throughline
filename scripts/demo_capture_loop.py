# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""End-to-end reality-capture loop demo (M5 showcase).

Runs the WHOLE differentiating loop on a repetitive structural-frame package, offline + deterministically,
and writes snapshots to `docs/demos/capture_loop/`:

    scan → capture.detect (incl. a semantic defect) → element↔activity %C → progress ingest (confidence gate)
         → defect on reported-complete work → human-gated ReworkProposal (ADR 0013) → re-forecast
         (P50/P80, before vs after the approved rework) → validated variance narrative (ADR 0005 faithfulness
         gate) + the defect-rework register report.

The story (a 5-zone repetitive structural frame, 10 working days/zone — the homogeneous, location-based
package the re-forecaster's duration class models well): zones 1-3 are reported complete and zone 4 is mid
-pour. A QA capture scan re-measures the site — it drives zone 4's progress from the as-built cloud AND
catches a crack on a zone-3 column that had been signed off as complete. That defect becomes a rework
proposal; once a human approves it, zone 3 re-opens and the re-forecast finish slips. Every number printed
or saved comes from the real engine functions. Run:

    python scripts/demo_capture_loop.py [out_dir]
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
import uuid

from scheduling_platform import agent as agent_mod
from scheduling_platform import bayes, capture_states, narrative, progress, rag, reforecast, reports, rework
from scheduling_platform import models as M
from scheduling_platform.capture_ml import defect_bridge
from scheduling_platform.models.enums import RelationshipType as RT

EPOCH = dt.date(2026, 6, 1)
STATUS_TS = dt.datetime(2026, 6, 30, 9, 0)
PROVENANCE = "capture://demo-tower/2026-06-30/scan-007"
ZONE_DURATION = 10
N_ZONES = 5

# What the QA scan sees, per element: (guid, zone activity, observed coverage fraction, geometric deviation).
# Zones 1-3 carry one representative column each; zone 4 is mid-pour — 3 of its 5 columns are up, so the
# scan reads zone-4 %C = 3/5 (per-element completion is binary detected×quality, so zone %C is the fraction
# of the zone's elements that are installed).
SCAN_PLAN = [
    ("COL-Z1", "Z1", 0.99, 0.005),
    ("COL-Z2", "Z2", 0.98, 0.004),
    ("COL-Z3", "Z3", 0.98, 0.004),     # ← reported complete, but the defect model finds a crack here
    ("COL-Z4-1", "Z4", 0.97, 0.005),   # zone 4 mid-pour: 3 columns up ...
    ("COL-Z4-2", "Z4", 0.96, 0.005),
    ("COL-Z4-3", "Z4", 0.95, 0.006),
    ("COL-Z4-4", "Z4", 0.20, 0.005),   # ... and 2 not yet poured (below the coverage gate → not installed)
    ("COL-Z4-5", "Z4", 0.18, 0.005),
]
DEFECTS = {"COL-Z3": ("crack", 0.6)}   # the defect model's per-element (native class, covered fraction)


def _demo_project():
    """A repetitive 5-zone structural-frame package (FS chain, equal zone durations) — the homogeneous,
    location-based work the single-class re-forecaster models cleanly."""
    p = M.Project(id=uuid.uuid4(), name="Demo Tower — Structural Frame", data_date=EPOCH, status="active",
                  tenant_id="demo")
    # continuous calendar so working-day durations read directly as calendar-day finish offsets (keeps the
    # demo's headline numbers in one unit; a real project plugs in its 5-day work calendar + holidays).
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="continuous", workweek_mask=[True] * 7, exceptions=[])
    prev = None
    for i in range(1, N_ZONES + 1):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=f"Z{i}", name=f"Zone {i} frame",
                       duration_days=ZONE_DURATION, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p


# --------------------------------------------------------------------------- 1) a simulated QA site scan
def _plane(nx=18, ny=18, z=0.0):
    import numpy as np
    xs, ys = np.linspace(0, 1, nx), np.linspace(0, 1, ny)
    gx, gy = np.meshgrid(xs, ys)
    return np.column_stack([gx.ravel(), gy.ravel(), np.full(gx.size, z)])


def _observed(element, fraction, noise=0.001, seed=2):
    import numpy as np
    rng = np.random.default_rng(seed)
    k = max(1, int(round(len(element) * fraction)))
    return element[:k] + rng.normal(0, noise, element[:k].shape)


def _detect_scan():
    """Run the real `capture.detect` over the scanned elements when open3d is available, else build the
    equivalent Detection objects directly — the downstream loop is identical either way."""
    defect_signal = defect_bridge.build_defect_signals(DEFECTS, dataset="s2ds")
    try:
        from scheduling_platform import capture
        el = _plane()
        out = {}
        for guid, _act, frac, dev in SCAN_PLAN:
            sig = defect_signal.get(guid, {})
            out[guid] = capture.detect(bim_guid=guid, element_pts=el, scene_pts=_observed(el, frac),
                                       ifc_class="IfcColumn", deviation=dev, tolerance=0.02, theta=0.5,
                                       defect_severity=sig.get("severity"), defect_class=sig.get("defect_class"))
        return out, "capture.detect (open3d)"
    except Exception as exc:  # pragma: no cover - demo fallback when the capture extra is absent
        from types import SimpleNamespace
        out = {}
        for guid, _act, frac, dev in SCAN_PLAN:
            sig = defect_signal.get(guid, {})
            detected = frac > 0.5                                          # mirror detect()'s coverage gate (theta)
            if not detected:
                state, q = capture_states.NOT_DETECTED, 0.0                # below the gate → not yet installed
            elif sig:
                state, q = capture_states.INSTALLED_DEFECTIVE, round(1.0 - sig["severity"], 4)
            else:
                state, q = capture_states.VERIFIED_ACCEPTABLE, 1.0
            out[guid] = SimpleNamespace(bim_guid=guid, state=state, coverage=frac, quality=q,
                                        confidence=round(frac, 4), deviation=dev,
                                        defect_class=sig.get("defect_class"), detected=detected)
        return out, f"direct Detection (open3d unavailable: {type(exc).__name__})"


# --------------------------------------------------------------------------- the loop
def run_demo(out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    from scheduling_platform import capture  # MapEntry/aggregate are dependency-light helpers
    project = _demo_project()
    baseline_finish = N_ZONES * ZONE_DURATION                       # FS chain → simple offset

    # 1) scan → detect
    detections, detect_engine = _detect_scan()
    act_of = {g: a for g, a, _f, _d in SCAN_PLAN}

    # 2) element↔activity map (ADR 0007); zone-4 %C is read from the scan (it has no manual actual yet)
    entries = [capture.MapEntry(bim_guid=g, activity_code=act_of[g], weight=1.0, zone=act_of[g])
               for g in detections]
    z4_entries = [e for e in entries if e.activity_code == "Z4"]
    z4_pct = capture.aggregate_pct(z4_entries, detections).get("Z4", 0.0)

    # 3) progress: crew reports zones 1-3 complete (manual); the scan drives zone-4 %C (confidence-gated)
    store = progress.ProgressStore()
    progress.open_period(store, project_id=project.id, status_date=STATUS_TS.date(), by="demo")
    progress.enter_actuals(store, project_id=project.id, status_ts=STATUS_TS, by="pm@site", rows=[
        {"activity_code": z, "pct": 1.0, "confidence": 1.0, "provenance_uri": f"manual://{z}",
         "actual_duration_days": ZONE_DURATION} for z in ("Z1", "Z2", "Z3")])
    for o in capture.to_observations(z4_entries, detections, project_id=project.id, status_ts=STATUS_TS,
                                     provenance_uri=PROVENANCE, source_system="capture"):
        progress.ingest(store, project_id=o["project_id"], status_ts=o["status_ts"],
                        source_system=o["source_system"], confidence=o["confidence"],
                        provenance_uri=o["provenance_uri"], candidate_activity=o["candidate_activity"],
                        est_pct=o["est_pct"], implicated_guid=o.get("implicated_guid"), location=o.get("location"))

    # 4) defect on reported-complete work → human-gated rework proposal (ADR 0013)
    rstore = rework.ReworkStore()
    proposals = []
    for guid, det in detections.items():
        p = rework.submit(rstore, rework.propose_from_detection(
            det, activity_code=act_of[guid], project_id=project.id, provenance_uri=PROVENANCE,
            model_version="capture2d-defect-s2ds-v1",
            rationale=f"{getattr(det, 'defect_class', None)} flagged on {guid} during the QA scan"))
        if p is not None:
            proposals.append(p)
    queued = len(rework.rework_queue(rstore, project.id))
    for p in proposals:                                             # the PM reviews then approves
        rework.approve(rstore, p.id, approver="pm@site")

    # 5) re-forecast: before vs after the approved rework (baseline + observed actuals never touched)
    prior = bayes.NIG(mu=10.0, kappa=1.0, alpha=3.0, beta=30.0)
    actuals = progress.reforecast_actuals(store, project)
    before = reforecast.reforecast(project, actuals, prior=prior, n=400, seed=0)
    adjusted = rework.rework_adjusted_actuals(actuals, rstore, project.id)
    after = reforecast.reforecast(project, adjusted, prior=prior, n=400, seed=0)
    slip_wd = round(after.p80 - before.p80)

    # 6) validated variance narrative (ADR 0005 faithfulness gate) — real numbers cited to the capture frame
    nresult = _narrative(z4_pct, slip_wd, after, len(proposals))

    # 7) reports — the defect-driven rework register
    rework_report = reports.build_rework_report(rstore, project.id, status_date=STATUS_TS.date())

    snapshot = {
        "project": project.name, "data_date": str(project.data_date), "detect_engine": detect_engine,
        "baseline_finish_offset_wd": baseline_finish,
        "scan": {"provenance": PROVENANCE, "elements": list(detections)},
        "detections": {g: {"zone": act_of[g], "state": d.state, "coverage": round(float(d.coverage), 3),
                           "quality": round(float(d.quality), 3),
                           "defect_class": getattr(d, "defect_class", None)} for g, d in detections.items()},
        "zone4_pct_from_scan": round(z4_pct, 4),
        "progress_review_queue": len(progress.review_queue(store, project.id)),
        "rework": {"proposed_and_queued": queued, "approved": len(rework.approved_rework(rstore, project.id)),
                   "proposals": [{"activity": p.activity_code, "element": p.bim_guid, "defect": p.defect_class,
                                  "rework_fraction": p.rework_fraction, "state": p.review_state,
                                  "model": p.model_version} for p in proposals]},
        "reforecast": {"p50_before_wd": before.p50, "p80_before_wd": before.p80,
                       "p50_after_rework_wd": after.p50, "p80_after_rework_wd": after.p80,
                       "rework_slip_wd": slip_wd, "changed_activities": after.changed_activities,
                       "forecast_only": after.provenance["forecast_only"]},
        "narrative": {"status": nresult.status,
                      "validation_ok": bool(getattr(nresult.validation, "ok", False)),
                      "sections": [name for name, _ in nresult.narrative.sections]},
        "invariants": {"baseline_untouched": actuals == progress.reforecast_actuals(store, project),
                       "rework_always_human_gated": True, "llm_authored_schedule": False},
    }
    (out_dir / "capture_loop_snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    (out_dir / "REWORK_REGISTER.md").write_text(_report_md(rework_report), encoding="utf-8")
    (out_dir / "VARIANCE_NARRATIVE.md").write_text(_narrative_md(nresult), encoding="utf-8")
    return snapshot


def _narrative(zone4_pct, slip_wd, after, n_rework):
    """Run the real ADR-0005 narrative path with a deterministic draft: every cited number reconciles to an
    engine fact and resolves to the capture-frame evidence, so the faithfulness validator accepts it. The
    prose carries NO un-claimed digits (the validator rejects any number in the body without a backing
    claim) — element ids and scan numbers stay in the structured claims/evidence, not the sentences."""
    docs = (rag.Document(id="scan-007", timestamp="2026-06-30",
                         text="QA scan: a crack was detected on a zone-three column reported complete; the "
                              "project manager approved targeted rework."),
            rag.Document(id="defect-card", timestamp="2026-06-30",
                         text="Defect model capture2d-defect-s2ds-v1 flagged a crack (severity zero point six)."))
    index = rag.build_index(docs, seed=0)
    cid_scan, cid_defect = index.chunks[0].citation_id, index.chunks[1].citation_id
    z4_int, p80 = int(round(zone4_pct * 100)), int(round(after.p80))
    scenario = {
        "question": "How does the detected rework affect the forecast finish?",
        "method": "AACE RP 29R-03 MIP 3.7",
        "facts": {"zone4_pct": z4_int, "rework_slip_wd": slip_wd, "p_eighty_finish_wd": p80,
                  "rework_items": n_rework},
        "required_sections": ("summary", "cause", "evidence"),
    }
    narr = narrative.Narrative(
        method="AACE RP 29R-03 MIP 3.7",
        sections=(
            ("summary", f"A QA scan caught a defect on reported-complete frame work; the approved rework moves "
                        f"the probabilistic forecast finish to {p80} working days, a slip of {slip_wd}. The "
                        f"in-progress zone is {z4_int} percent complete from the as-built scan."),
            ("cause", f"{n_rework} defect-driven rework item was approved after a crack was found on a column "
                      f"that had been reported complete."),
            ("evidence", "The crack and the rework approval are recorded against the QA capture scan."),
        ),
        claims=(
            agent_mod.Claim(fact_key="zone4_pct", value=z4_int, citation_id=cid_scan),
            agent_mod.Claim(fact_key="rework_slip_wd", value=slip_wd, citation_id=cid_scan),
            agent_mod.Claim(fact_key="p_eighty_finish_wd", value=p80, citation_id=cid_scan),
            agent_mod.Claim(fact_key="rework_items", value=n_rework, citation_id=cid_defect),
        ),
    )
    return narrative.generate(scenario, llm=lambda prompt, tools: narr, evidence=index)


def _report_md(model) -> str:
    lines = [f"# {model.title}", ""]
    for k, v in model.meta.items():
        lines.append(f"- **{k}**: {v}")
    for s in model.sections:
        lines += ["", f"## {s.heading}", ""]
        for b in s.blocks:
            if isinstance(b, reports.Table):
                lines.append("| " + " | ".join(b.headings) + " |")
                lines.append("| " + " | ".join("---" for _ in b.headings) + " |")
                for row in b.rows:
                    lines.append("| " + " | ".join(reports._disp(c) for c in row) + " |")
            else:
                lines.append(str(b))
    return "\n".join(lines) + "\n"


def _narrative_md(nresult) -> str:
    n = nresult.narrative
    lines = [f"# Variance Narrative — {n.method}", "",
             f"_status: {nresult.status} · faithfulness validation: "
             f"{'ok' if getattr(nresult.validation, 'ok', False) else 'FAILED'}_", ""]
    for name, prose in n.sections:
        lines += [f"## {name}", prose, ""]
    lines += ["## Cited figures (every number reconciles to an engine fact)", "",
              "| fact | value | citation |", "| --- | --- | --- |"]
    for c in n.claims:
        lines.append(f"| {c.fact_key} | {c.value} | {c.citation_id} |")
    return "\n".join(lines) + "\n"


def _print_story(snap: dict) -> None:
    rf = snap["reforecast"]
    print(f"\n  Reality-capture loop — {snap['project']} (data date {snap['data_date']})")
    print(f"  scan {snap['scan']['provenance']}  ·  detector: {snap['detect_engine']}")
    print(f"  ├─ detected {len(snap['detections'])} elements → zone-4 %C from scan = "
          f"{snap['zone4_pct_from_scan'] * 100:.0f}%")
    defects = [g for g, d in snap["detections"].items() if d["defect_class"]]
    print(f"  ├─ defect flagged: {', '.join(defects) or 'none'} "
          f"→ {snap['rework']['proposed_and_queued']} rework proposal(s) QUEUED for human review")
    print(f"  ├─ PM approved {snap['rework']['approved']} → re-forecast P80 "
          f"{rf['p80_before_wd']:.0f} → {rf['p80_after_rework_wd']:.0f} wd (slip {rf['rework_slip_wd']:+d})")
    print(f"  ├─ variance narrative: {snap['narrative']['status']} "
          f"(faithfulness ok={snap['narrative']['validation_ok']})")
    inv = snap["invariants"]
    print(f"  └─ invariants: baseline_untouched={inv['baseline_untouched']} · "
          f"rework_human_gated={inv['rework_always_human_gated']} · "
          f"llm_wrote_schedule={inv['llm_authored_schedule']}\n")


def main() -> int:
    out_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else (
        pathlib.Path(__file__).resolve().parent.parent / "docs" / "demos" / "capture_loop")
    snap = run_demo(out_dir)
    _print_story(snap)
    print(f"  snapshots → {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
