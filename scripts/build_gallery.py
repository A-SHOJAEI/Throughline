# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Build the platform capability gallery — accurate, meaningful visuals of each engine segment, generated
from REAL engine runs (no hand-drawn mockups). Writes PNGs + an animated GIF + the actual monthly report
package (PDF/DOCX/XLSX the product emits) into `docs/demos/gallery/`, plus a README index.

Every figure reconciles to the engine result that produced it — the S-curve/tornado are the product's own
report figures, the Gantt is the CPM critical path, and the capture-loop panels come from the same demo the
smoke test asserts. Headless (matplotlib Agg + Pillow). Run:  python scripts/build_gallery.py [out_dir]
"""
from __future__ import annotations

import datetime as dt
import io
import pathlib
import sys
import uuid

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

from scheduling_platform import agent, cpm, evm, narrative, reports, sra
from scheduling_platform import models as M
from scheduling_platform.models import RelationshipType as RT

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import demo_capture_loop as demo  # noqa: E402

EPOCH = dt.date(2026, 6, 1)
# realistic cumulative cost curves (planned / earned / actual) — the same shape the report suite validates
PV = [50.0, 150.0, 300.0, 500.0, 700.0, 850.0, 950.0, 1000.0]
EVC = [50.0, 140.0, 260.0, 420.0, 600.0]
ACC = [55.0, 150.0, 280.0, 450.0, 650.0]


def _chain(n=8, dur=5):
    p = M.Project(id=uuid.uuid4(), name="Demo Tower", data_date=EPOCH, status="active", tenant_id="demo")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="continuous", workweek_mask=[True] * 7, exceptions=[])
    prev = None
    for i in range(n):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=f"A{i}", name=f"Task {i}", duration_days=dur,
                       calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS, lag_days=0,
                           calendar=cal)
        prev = a
    return p


def _network():
    """A phased construction network with a PARALLEL branch (MEP vs Envelope after Structure) so the CPM has
    a genuine critical path + a branch that carries float — a more legible Gantt + risk tornado than a chain."""
    p = M.Project(id=uuid.uuid4(), name="Demo Tower", data_date=EPOCH, status="active", tenant_id="demo")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="continuous", workweek_mask=[True] * 7, exceptions=[])
    a = {}
    for code, name, dur in [("MOB", "Mobilize", 2), ("EXC", "Excavate", 5), ("FND", "Foundations", 8),
                            ("STR", "Structure", 20), ("ENV", "Envelope", 15), ("MEP", "MEP rough-in", 18),
                            ("CX", "Commissioning", 5)]:
        a[code] = M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=name, duration_days=dur,
                             calendar=cal)
    for pre, suc in [("MOB", "EXC"), ("EXC", "FND"), ("FND", "STR"), ("STR", "ENV"), ("STR", "MEP"),
                     ("ENV", "CX"), ("MEP", "CX")]:   # MEP(18) > ENV(15) → MEP critical, ENV carries float
        M.Relationship(id=uuid.uuid4(), project=p, predecessor=a[pre], successor=a[suc], type=RT.FS,
                       lag_days=0, calendar=cal)
    return p, a


def _fig_bytes(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _extract_platform_figure(model) -> bytes | None:
    for s in model.sections:
        for b in s.blocks:
            if isinstance(b, reports.Figure):
                return b.png
    return None


# --------------------------------------------------------------------------- 1) CPM Gantt (critical path)
def gantt_png(project) -> bytes:
    res = cpm.compute(project)
    acts = sorted(project.activities, key=lambda a: res.early[a.id][0])
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(acts) + 1))
    for row, a in enumerate(acts):
        es, ef = res.early[a.id]
        crit = a.id in res.critical
        ax.barh(row, (ef - es).days or 1, left=(es - project.data_date).days,
                color="#d1495b" if crit else "#5b8def", edgecolor="white")
        ax.text(-0.5, row, a.source_code, ha="right", va="center", fontsize=8)
    ax.set_yticks([])
    ax.invert_yaxis()
    ax.set_xlabel("working days from data date")
    ax.set_title(f"CPM schedule — critical path in red (finish {(res.project_finish - project.data_date).days} wd)")
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#d1495b"),
                       plt.Rectangle((0, 0), 1, 1, color="#5b8def")],
              labels=["critical (TF≤0)", "has float"], loc="lower right", fontsize=8)
    return _fig_bytes(fig)


# --------------------------------------------------------------------------- 4) capture-loop point cloud
def capture_pointcloud_png():
    """3D scatter of the scanned elements, colored by the REAL capture.detect state."""
    from scheduling_platform import capture
    import numpy as np
    detections, _ = demo._detect_scan()
    color = {capture.VERIFIED_ACCEPTABLE: "#2a9d8f", capture.VISIBLE_INSTALLED: "#5b8def",
             capture.INSTALLED_DEFECTIVE: "#d1495b", capture.NOT_DETECTED: "#b0b0b0"}
    fig = plt.figure(figsize=(8, 6))
    ax = fig.add_subplot(111, projection="3d")
    base = demo._plane()
    for i, (guid, _act, frac, _dev) in enumerate(demo.SCAN_PLAN):
        pts = demo._observed(base, frac)
        off = np.array([(i % 3) * 1.6, (i // 3) * 1.6, 0.0])
        d = detections[guid]
        ax.scatter(pts[:, 0] + off[0], pts[:, 1] + off[1], pts[:, 2], s=2,
                   color=color.get(d.state, "#b0b0b0"))
        ax.text(off[0] + 0.5, off[1], 0.15, guid, fontsize=6)
    ax.set_title("Capture scan → per-element detection state\n(green=verified, blue=installed, red=defective, gray=not-installed)")
    ax.set_axis_off()
    ax.view_init(elev=55, azim=-60)
    return _fig_bytes(fig)


# --------------------------------------------------------------------------- 5) capture-loop composite
def capture_loop_png(snap):
    rf = snap["reforecast"]
    states = {}
    for d in snap["detections"].values():
        states[d["state"]] = states.get(d["state"], 0) + 1
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].bar(range(len(states)), list(states.values()), color="#5b8def")
    axes[0].set_xticks(range(len(states)))
    axes[0].set_xticklabels([s.replace("installed-but-", "") for s in states], rotation=20, fontsize=8, ha="right")
    axes[0].set_title(f"Detected elements by state (zone-4 %C = {snap['zone4_pct_from_scan']*100:.0f}%)")
    axes[0].set_ylabel("elements")
    p50 = [rf["p50_before_wd"], rf["p50_after_rework_wd"]]
    p80 = [rf["p80_before_wd"], rf["p80_after_rework_wd"]]
    x = [0, 1]
    axes[1].plot(x, p80, "-o", color="#d1495b", label="P80")
    axes[1].plot(x, p50, "-o", color="#2a9d8f", label="P50")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(["before rework", "after approved\nrework"])
    axes[1].set_ylabel("forecast finish (wd)")
    axes[1].set_title(f"Human-gated rework → forecast-only slip (+{rf['rework_slip_wd']} wd)\nbaseline untouched (ADR 0013)")
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    return _fig_bytes(fig)


# --------------------------------------------------------------------------- 6) capture-loop animation
def capture_loop_gif(snap) -> list:
    rf = snap["reforecast"]
    steps = [
        ("1. Site scan", f"{len(snap['detections'])} elements captured\n{snap['scan']['provenance']}"),
        ("2. Detect → %C", f"zone-4 = {snap['zone4_pct_from_scan']*100:.0f}% installed (from the as-built cloud)"),
        ("3. Defect found", f"crack on a reported-complete column\n→ {snap['rework']['proposed_and_queued']} rework proposal QUEUED"),
        ("4. Human approves", f"PM approves the rework (ADR 0013)\nnever auto-applied, baseline untouched"),
        ("5. Re-forecast", f"P80 {rf['p80_before_wd']:.0f} → {rf['p80_after_rework_wd']:.0f} wd  (+{rf['rework_slip_wd']})\n+ faithfulness-validated narrative"),
    ]
    frames = []
    for i, (title, body) in enumerate(steps):
        fig, ax = plt.subplots(figsize=(7, 3.2))
        ax.axis("off")
        ax.add_patch(plt.Rectangle((0.02, 0.02), 0.96, 0.96, fill=False, edgecolor="#5b8def", lw=2))
        for j in range(len(steps)):
            ax.add_patch(plt.Circle((0.1 + j * 0.13, 0.85), 0.03,
                                    color="#2a9d8f" if j <= i else "#d9d9d9"))
        ax.text(0.5, 0.55, title, ha="center", fontsize=17, weight="bold")
        ax.text(0.5, 0.30, body, ha="center", fontsize=11)
        ax.text(0.5, 0.08, "Reality-capture loop — Demo Tower", ha="center", fontsize=8, color="#888")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        frames.append(Image.open(io.BytesIO(_fig_bytes(fig))).convert("P"))
    return frames


def run(out_dir: pathlib.Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "reports").mkdir(exist_ok=True)
    project, acts = _network()

    # --- scheduling segment figures (the platform's own outputs) ---
    (out_dir / "gantt.png").write_bytes(gantt_png(project))

    r = evm.evm(PV, ev=600.0, ac=650.0, period=5)
    es = evm.earned_schedule(PV, ev_now=600.0, at=5)
    evm_model = reports.build_evm_report(r, es, pv_curve=PV, ev_curve=EVC, ac_curve=ACC)
    (out_dir / "evm_scurve.png").write_bytes(_extract_platform_figure(evm_model))

    # SRA on the same network — Structure + MEP carry the real uncertainty, so they top the tornado
    sdists = {acts["STR"].id: sra.Triangular(18, 20, 45), acts["MEP"].id: sra.Triangular(16, 18, 30)}
    for act in project.activities:
        sdists.setdefault(act.id, sra.Triangular(0.95 * act.duration_days, act.duration_days,
                                                 1.15 * act.duration_days))
    sres = sra.simulate(project, sdists, n=4000, seed=7)
    sra_model = reports.build_sra_report(sres, project=project)
    (out_dir / "sra_tornado.png").write_bytes(_extract_platform_figure(sra_model))

    # --- the actual monthly report package the product emits (PDF/DOCX/XLSX) ---
    def _narr():
        cid = "rfi-204#3"

        class _Ev:
            def resolve(self, c):
                return object() if c == cid else None
        narr = narrative.Narrative(
            method="AACE RP 29R-03 MIP 3.7",
            sections=(("Findings", "A differing site condition delayed the foundations."),),
            claims=(agent.Claim(fact_key="delay_days", value=12, citation_id=cid),
                    agent.Claim(fact_key="float_consumed_days", value=5, citation_id=cid)))
        val = narrative.NarrativeValidation(ok=True, failures=(), hallucination_rate=0.0)
        return narrative.NarrativeResult(status="finalized", narrative=narr, validation=val,
                                         audit_trail=(), approver="pm@site")
    pkg = reports.build_monthly_package(
        project, status_date=EPOCH,
        evm_inputs={"result": r, "es": es, "pv_curve": PV, "ev_curve": EVC, "ac_curve": ACC},
        sra_dists=sdists, narrative_result=_narr(), out_dir=out_dir / "reports")

    # --- reality-capture loop (real run → figures + animation) ---
    import tempfile
    with tempfile.TemporaryDirectory() as _tmp:
        snap = demo.run_demo(pathlib.Path(_tmp))   # its md/json snapshots already live in docs/demos/capture_loop
    (out_dir / "capture_pointcloud.png").write_bytes(capture_pointcloud_png())
    (out_dir / "capture_loop.png").write_bytes(capture_loop_png(snap))
    frames = capture_loop_gif(snap)
    frames[0].save(out_dir / "capture_loop.gif", save_all=True, append_images=frames[1:],
                   duration=1600, loop=0)

    return {"figures": ["gantt.png", "evm_scurve.png", "sra_tornado.png", "capture_pointcloud.png",
                        "capture_loop.png", "capture_loop.gif"],
            "reports": sorted(p.name for p in pkg), "snapshot": snap}


def main() -> int:
    out_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else (
        pathlib.Path(__file__).resolve().parent.parent / "docs" / "demos" / "gallery")
    res = run(out_dir)
    print("gallery figures :", ", ".join(res["figures"]))
    print("report package  :", ", ".join(res["reports"]))
    print("out             :", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
