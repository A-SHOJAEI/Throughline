# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""B2 report suite — the monthly report package, generated in-app from the deterministic engine.

Each report is built into ONE structured :class:`ReportModel`, then rendered to PDF (reportlab), DOCX
(python-docx), and — for the tabular look-ahead — XLSX (openpyxl) from that single model. Rendering both
formats from one model is what guarantees they agree; every printed figure is read straight from the
engine result (``dcma.HealthReport`` / ``evm.EvmResult`` + ``EsResult`` / ``sra.SraResult`` /
``cpm.CpmResult`` / ``narrative.NarrativeResult``), so the report can never show a number the engine did
not produce. Building a report is strictly READ-ONLY (ADR 0001/0005): it never recomputes, mutates, or
writes a date back into the schedule.
"""
from __future__ import annotations

import datetime as dt
import io
from dataclasses import dataclass, field

from . import cpm, dcma as _dcma, sra as _sra


# --------------------------------------------------------------------------- the structured model
@dataclass(frozen=True)
class Table:
    headings: list
    rows: list


@dataclass(frozen=True)
class Figure:
    title: str
    png: bytes


@dataclass(frozen=True)
class Section:
    heading: str
    blocks: list  # each block is a str (paragraph), a Table, or a Figure


@dataclass(frozen=True)
class ReportModel:
    title: str
    meta: dict = field(default_factory=dict)
    sections: list = field(default_factory=list)


# --------------------------------------------------------------------------- display formatting
def _disp(v) -> str:
    """Human-readable cell text. Floats are trimmed to 4 dp (display only — the model keeps the raw
    value, so reconciliation reads exact engine numbers); dates render ISO; everything else str()."""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        s = f"{v:.4f}".rstrip("0").rstrip(".")
        return s if s not in ("", "-0") else "0"
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return str(v)


# --------------------------------------------------------------------------- figures (matplotlib → PNG)
def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    import matplotlib.pyplot as plt

    plt.close(fig)
    return buf.getvalue()


def _scurve_png(pv_curve, ev_curve, ac_curve) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.plot(range(1, len(pv_curve) + 1), pv_curve, label="PV (planned)", marker="o")
    if ev_curve:
        ax.plot(range(1, len(ev_curve) + 1), ev_curve, label="EV (earned)", marker="s")
    if ac_curve:
        ax.plot(range(1, len(ac_curve) + 1), ac_curve, label="AC (actual)", marker="^")
    ax.set_xlabel("period")
    ax.set_ylabel("cumulative value")
    ax.set_title("Cost / schedule S-curve")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    return _png(fig)


def _tornado_png(labels, scores) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, max(2.0, 0.4 * len(labels) + 1)))
    y = range(len(labels))
    ax.barh(list(y), scores, color="#c2410c")
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()  # highest score on top
    ax.set_xlabel("driver score (criticality × sensitivity)")
    ax.set_title("Schedule-risk drivers (tornado)")
    ax.grid(True, axis="x", alpha=0.3)
    return _png(fig)


# --------------------------------------------------------------------------- 1. DCMA-14
def build_dcma_report(project, *, status_date=None, deadline=None, actual_finishes=None,
                      resourced=None) -> ReportModel:
    report = _dcma.assess(project, status_date=status_date, deadline=deadline,
                          actual_finishes=actual_finishes, resourced=resourced)
    rows = []
    for name, chk in report.checks.items():
        rows.append([name, chk.value, _disp(chk.threshold), "PASS" if chk.passed else "FAIL",
                     len(chk.offenders)])
    checks_tbl = Table(["check", "value", "threshold", "result", "offenders"], rows)
    n_pass = sum(1 for c in report.checks.values() if c.passed)
    overall = f"Overall: {'PASS' if report.passed else 'FAIL'} ({n_pass}/{len(report.checks)} checks pass)"
    gao_tbl = Table(["best-practice area", "status"], [[k, _disp(v)] for k, v in report.gao.items()])
    meta = {
        "project": project.name,
        "status_date": _disp(status_date) if status_date else "—",
        "checks_passed": f"{n_pass}/{len(report.checks)}",
        "engine": report.provenance.get("engine", "scheduling_platform.dcma"),
    }
    return ReportModel(
        "DCMA-14 Schedule Health Report", meta,
        [Section("DCMA-14 checks", [checks_tbl, overall]),
         Section("GAO best-practices rollup", [gao_tbl])],
    )


# --------------------------------------------------------------------------- 2. EVM / ES + S-curve
def build_evm_report(evm_result, es_result, *, pv_curve, ev_curve=None, ac_curve=None) -> ReportModel:
    r, es = evm_result, es_result
    metrics = Table(
        ["metric", "value"],
        [["BAC", r.bac], ["PV", r.pv], ["EV", r.ev], ["AC", r.ac],
         ["SV", r.sv], ["CV", r.cv], ["SPI", r.spi], ["CPI", r.cpi],
         ["TCPI", r.tcpi], ["EAC", r.eac], ["ETC", r.etc],
         ["ES", es.es], ["AT", es.at], ["SV(t)", es.sv_t], ["SPI(t)", es.spi_t],
         ["IEAC(t)", es.ieac_t], ["PD", es.pd]],
    )
    figure = Figure("S-curve", _scurve_png(pv_curve, ev_curve or [], ac_curve or []))
    meta = {"method": "EVM (PMI) + Earned Schedule (Lipke)",
            "engine": r.provenance.get("engine", "scheduling_platform.evm")}
    return ReportModel(
        "Earned Value / Earned Schedule Report", meta,
        [Section("Performance metrics", [metrics]),
         Section("S-curve", [figure])],
    )


# --------------------------------------------------------------------------- 3. SRA tornado / criticality
def build_sra_report(sra_result, *, project=None) -> ReportModel:
    res = sra_result
    code = {a.id: a.source_code for a in project.activities} if project is not None else {}

    def label(aid):
        return code.get(aid, str(aid))

    driver_rows = [[label(d.activity_id), d.criticality, d.sensitivity, d.score] for d in res.drivers]
    drivers_tbl = Table(["driver", "criticality", "sensitivity", "score"], driver_rows)
    pct_tbl = Table(["percentile", "finish date"],
                    [[f"P{p}", res.percentiles[p]] for p in sorted(res.percentiles)])
    blocks: list = [drivers_tbl]
    if driver_rows:
        blocks.append(Figure("Driver tornado",
                             _tornado_png([r[0] for r in driver_rows[:15]],
                                          [r[3] for r in driver_rows[:15]])))
    meta = {"method": "Schedule Risk Analysis (Monte-Carlo, criticality × sensitivity)",
            "iterations": res.iterations, "seed": res.seed,
            "engine": res.provenance.get("engine", "scheduling_platform.sra")}
    return ReportModel(
        "Schedule Risk Analysis Report", meta,
        [Section("Forecast finish (percentiles)", [pct_tbl]),
         Section("Risk drivers (tornado)", blocks)],
    )


# --------------------------------------------------------------------------- 4. look-aheads 1/3/6 week
def build_lookahead_report(project, *, status_date, weeks) -> ReportModel:
    res = cpm.compute(project)
    horizon = status_date + dt.timedelta(weeks=weeks)
    rows = []
    for a in project.activities:
        es, ef = res.early[a.id]
        if es <= horizon and ef >= status_date:                     # the activity's window intersects
            rows.append([a.source_code, a.name, es, ef, res.total_float[a.id],
                         a.id in res.critical])
    rows.sort(key=lambda r: (r[2], r[0]))                           # by early start, then code
    table = Table(["activity", "name", "early start", "early finish", "total float", "critical"], rows)
    meta = {"project": project.name, "status_date": _disp(status_date),
            "window": f"{weeks}-week look-ahead", "activities": len(rows)}
    return ReportModel(f"{weeks}-Week Look-ahead", meta, [Section("Activities in window", [table])])


# --------------------------------------------------------------------------- 5. delay / variance narrative
def build_narrative_report(narrative_result) -> ReportModel:
    nr = narrative_result
    narr = nr.narrative
    claim_rows = [[c.fact_key, c.value, c.citation_id] for c in narr.claims]
    claims_tbl = Table(["fact", "value", "citation"], claim_rows)
    sections = [Section(name, [prose]) for name, prose in narr.sections]
    sections.append(Section("Cited figures", [claims_tbl]))
    meta = {"method": narr.method, "status": nr.status,
            "approver": _disp(nr.approver) if nr.approver else "—",
            "validation": "ok" if getattr(nr.validation, "ok", False) else "failed"}
    return ReportModel("Delay / Variance Narrative", meta, sections)


def build_rework_report(store, project_id, *, status_date=None) -> ReportModel:
    """Defect-driven rework register (ADR 0013). One row per ReworkProposal — approved rows are the ones that
    have re-timed the forecast; proposed rows are awaiting human review; rejected rows are kept for the audit
    trail. Every row carries its provenance (the defect model + the capture frame), so the rework is
    defensible from the report alone. Sorted decided-first, then by activity."""
    from . import rework as _rework

    proposals = [p for p in store.proposals.values() if p.project_id == project_id]
    order = {_rework.APPROVED: 0, _rework.PROPOSED: 1, _rework.REJECTED: 2}
    proposals.sort(key=lambda p: (order.get(p.review_state, 9), str(p.activity_code)))
    rows = [[p.activity_code, p.bim_guid, p.defect_class, round(float(p.rework_fraction), 4),
             round(float(p.confidence), 4), p.review_state, _disp(p.reviewed_by) if p.reviewed_by else "—",
             p.model_version, p.provenance_uri]
            for p in proposals]
    table = Table(["activity", "element", "defect", "rework_frac", "confidence", "state", "reviewed_by",
                   "model", "provenance"], rows)
    n_appr = sum(1 for p in proposals if p.review_state == _rework.APPROVED)
    n_pend = sum(1 for p in proposals if p.review_state == _rework.PROPOSED)
    summary = (f"{len(proposals)} defect-driven rework proposal(s): {n_appr} approved (forecast-affecting), "
               f"{n_pend} awaiting review. Approved rework discounts the affected activity's forecast %C "
               f"only — the contractual baseline is never altered (ADR 0001/0013).")
    meta = {"project_id": str(project_id), "approved": n_appr, "pending_review": n_pend,
            "status_date": _disp(status_date) if status_date else "—"}
    return ReportModel("Defect-Driven Rework Register", meta,
                       [Section("Rework proposals", [summary, table])])


# --------------------------------------------------------------------------- renderers
def render_pdf(model: ReportModel, path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer
    from reportlab.platypus import Table as RLTable
    from reportlab.platypus import TableStyle

    styles = getSampleStyleSheet()
    story: list = [Paragraph(model.title, styles["Title"])]
    for k, v in model.meta.items():
        story.append(Paragraph(f"<b>{k}:</b> {v}", styles["Normal"]))
    story.append(Spacer(1, 0.2 * inch))
    for section in model.sections:
        story.append(Paragraph(section.heading, styles["Heading2"]))
        for block in section.blocks:
            if isinstance(block, Table):
                data = [list(block.headings)] + [[_disp(c) for c in row] for row in block.rows]
                tbl = RLTable(data, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]))
                story.append(tbl)
            elif isinstance(block, Figure):
                story.append(Image(io.BytesIO(block.png), width=5.5 * inch, height=3.0 * inch))
            else:
                story.append(Paragraph(str(block), styles["Normal"]))
            story.append(Spacer(1, 0.12 * inch))
    SimpleDocTemplate(str(path), pagesize=letter).build(story)


def render_docx(model: ReportModel, path) -> None:
    import docx

    doc = docx.Document()
    doc.add_heading(model.title, level=0)
    for k, v in model.meta.items():
        doc.add_paragraph(f"{k}: {v}")
    for section in model.sections:
        doc.add_heading(section.heading, level=2)
        for block in section.blocks:
            if isinstance(block, Table):
                tbl = doc.add_table(rows=1, cols=len(block.headings))
                tbl.style = "Light Grid Accent 1"
                for cell, head in zip(tbl.rows[0].cells, block.headings):
                    cell.text = str(head)
                for row in block.rows:
                    cells = tbl.add_row().cells
                    for cell, val in zip(cells, row):
                        cell.text = _disp(val)
            elif isinstance(block, Figure):
                from docx.shared import Inches

                doc.add_picture(io.BytesIO(block.png), width=Inches(5.5))
            else:
                doc.add_paragraph(str(block))
    doc.save(str(path))


def render_xlsx(model: ReportModel, path) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    # Excel sheet titles forbid []:*?/\ and cap at 31 chars — sanitize so any report title is safe.
    safe = "".join(c for c in model.title if c not in r"[]:*?/\\")[:31].strip()
    ws.title = safe or "Report"
    first = next((b for s in model.sections for b in s.blocks if isinstance(b, Table)), None)
    if first is not None:
        ws.append(list(first.headings))
        for row in first.rows:
            ws.append([_disp(c) for c in row])
    wb.save(str(path))


# --------------------------------------------------------------------------- the monthly package
def build_monthly_package(project, *, status_date, evm_inputs, sra_dists, narrative_result,
                          out_dir, lookahead_weeks=(1, 3, 6), seed=0) -> list:
    """Produce the full monthly deliverable set as files in ``out_dir``; return the file paths."""
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list = []

    def emit(model, stem, *, xlsx=False):
        pdf, docx_ = out / f"{stem}.pdf", out / f"{stem}.docx"
        render_pdf(model, pdf)
        render_docx(model, docx_)
        paths.extend([pdf, docx_])
        if xlsx:
            xl = out / f"{stem}.xlsx"
            render_xlsx(model, xl)
            paths.append(xl)

    emit(build_dcma_report(project, status_date=status_date), "dcma-14-health")
    emit(build_evm_report(evm_inputs["result"], evm_inputs["es"],
                          pv_curve=evm_inputs["pv_curve"], ev_curve=evm_inputs.get("ev_curve"),
                          ac_curve=evm_inputs.get("ac_curve")), "evm-earned-schedule")
    emit(build_sra_report(_sra.simulate(project, sra_dists, n=evm_inputs.get("sra_n", 5000), seed=seed),
                          project=project), "sra-criticality")
    for w in lookahead_weeks:
        emit(build_lookahead_report(project, status_date=status_date, weeks=w),
             f"lookahead-{w}wk", xlsx=True)
    emit(build_narrative_report(narrative_result), "delay-narrative")
    return paths
