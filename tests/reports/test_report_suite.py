"""B2 report suite — the monthly report package, generated in-app from the deterministic engine.

Each report is built into ONE structured `ReportModel` (rendered to BOTH pdf + docx from that single
model, so the two formats can't disagree), and every printed figure must RECONCILE to the engine result
that produced it (golden) AND be PRESENT in the rendered file (parse-back via pypdf / python-docx).
Building a report is read-only (ADR 0001/0005): the network hash is unchanged, and the narrative report
never invents a claim the engine didn't make.

RED until scheduling_platform.reports exists.
"""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

from scheduling_platform import cpm, dcma, evm, reports, sra
from scheduling_platform import agent, narrative
from scheduling_platform import importer
from scheduling_platform import models as M
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.contract

CONTINUOUS = [True] * 7
EPOCH = dt.date(2026, 6, 1)


# --------------------------------------------------------------------------- builders / introspection
def _chain(n=8, dur=5, data_date=EPOCH):
    """A fully-linked FS chain on a continuous calendar (working days == calendar days)."""
    p = M.Project(id=uuid.uuid4(), name="Demo Tower", data_date=data_date, status="active", tenant_id="acme")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=list(CONTINUOUS), exceptions=[])
    by = {}
    for i in range(n):
        by[f"A{i}"] = M.Activity(id=uuid.uuid4(), project=p, source_code=f"A{i}", name=f"Task {i}",
                                 duration_days=dur, calendar=cal)
    for i in range(n - 1):
        M.Relationship(id=uuid.uuid4(), project=p, predecessor=by[f"A{i}"], successor=by[f"A{i+1}"],
                       type=RT.FS, lag_days=0, calendar=cal)
    return p, by


def _tables(model):
    return [b for s in model.sections for b in s.blocks if isinstance(b, reports.Table)]


def _figures(model):
    return [b for s in model.sections for b in s.blocks if isinstance(b, reports.Figure)]


def _all_text(model):
    parts = [model.title, *(f"{k}: {v}" for k, v in model.meta.items())]
    for s in model.sections:
        parts.append(s.heading)
        for b in s.blocks:
            if isinstance(b, str):
                parts.append(b)
            elif isinstance(b, reports.Table):
                parts.append(" ".join(b.headings))
                for row in b.rows:
                    parts.append(" ".join(str(c) for c in row))
    return "\n".join(parts)


def _row_map(table, key_col=0, val_col=1):
    return {str(r[key_col]): str(r[val_col]) for r in table.rows}


def _pdf_text(path):
    import pypdf
    return "\n".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(path)).pages)


def _docx_text(path):
    import docx
    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.extend(c.text for c in row.cells)
    return "\n".join(parts)


def _docx_tables(path):
    """Every rendered DOCX table as a list of row-lists of cell text (for non-tautological parse-back)."""
    import docx
    return [[[c.text for c in row.cells] for row in t.rows] for t in docx.Document(str(path)).tables]


# --------------------------------------------------------------------------- 1. DCMA-14
def test_dcma_report_reconciles_and_renders(tmp_path):
    proj, _ = _chain()
    report = dcma.assess(proj)
    model = reports.build_dcma_report(proj, status_date=EPOCH)

    # reconcile: every check's value + verdict appears, equal to the engine
    table = next(t for t in _tables(model) if any("relationship_types" in str(c) for r in t.rows for c in r))
    by_check = {str(r[0]): r for r in table.rows}
    for name, chk in report.checks.items():
        assert name in by_check, f"DCMA report omits check {name}"
        row = by_check[name]
        # coerce both sides to float — one DCMA check (critical_path_test) is boolean-valued
        assert float(chk.value) == pytest.approx(float(row[1]), abs=1e-9), f"{name} value mismatch"
        assert ("PASS" if chk.passed else "FAIL") in " ".join(str(c) for c in row)
    assert ("PASS" if report.passed else "FAIL") in _all_text(model)

    pdf, docx_ = tmp_path / "dcma.pdf", tmp_path / "dcma.docx"
    reports.render_pdf(model, pdf)
    reports.render_docx(model, docx_)
    for blob in (_pdf_text(pdf), _docx_text(docx_)):
        assert "relationship_types" in blob and ("PASS" in blob or "FAIL" in blob)

    # non-tautological parse-back: each check's ACTUAL value (not just its label) survives into the
    # rendered DOCX table, equal to the engine's display value — so a wrong rendered number is caught.
    checks_table = next(t for t in _docx_tables(docx_) if any("relationship_types" in c for r in t for c in r))
    rendered_val = {r[0]: r[1] for r in checks_table[1:]}
    for name, chk in report.checks.items():
        assert rendered_val[name] == reports._disp(chk.value), f"{name} value did not render correctly"


# --------------------------------------------------------------------------- 2. EVM / ES + S-curve
PV = [50.0, 150.0, 300.0, 500.0, 700.0, 850.0, 950.0, 1000.0]
EVC = [50.0, 140.0, 260.0, 420.0, 600.0]
ACC = [55.0, 150.0, 280.0, 450.0, 650.0]


def test_evm_report_reconciles_renders_and_has_scurve(tmp_path):
    r = evm.evm(PV, ev=600.0, ac=650.0, period=5)
    es = evm.earned_schedule(PV, ev_now=600.0, at=5)
    model = reports.build_evm_report(r, es, pv_curve=PV, ev_curve=EVC, ac_curve=ACC)

    metrics = {}
    for t in _tables(model):
        metrics.update(_row_map(t))
    assert pytest.approx(r.spi, abs=1e-4) == float(metrics["SPI"])
    assert pytest.approx(r.cpi, abs=1e-4) == float(metrics["CPI"])
    assert pytest.approx(r.eac, abs=1e-2) == float(metrics["EAC"])
    assert pytest.approx(es.spi_t, abs=1e-4) == float(metrics["SPI(t)"])
    assert _figures(model), "EVM report must embed an S-curve figure"
    assert _figures(model)[0].png and _figures(model)[0].png[:8] == b"\x89PNG\r\n\x1a\n"

    pdf, docx_ = tmp_path / "evm.pdf", tmp_path / "evm.docx"
    reports.render_pdf(model, pdf)
    reports.render_docx(model, docx_)
    assert "SPI" in _pdf_text(pdf) and "SPI" in _docx_text(docx_)
    # the rendered docx actually embeds the figure as an image part
    import docx as _d
    assert any("image" in (rel.target_ref or "") for rel in _d.Document(str(docx_)).part.rels.values())


# --------------------------------------------------------------------------- 3. SRA tornado / criticality
def test_sra_report_reconciles_driver_order_and_percentiles(tmp_path):
    proj, by = _chain(n=4, dur=10)
    dists = {by["A0"].id: sra.Triangular(8, 10, 30), by["A1"].id: sra.Triangular(9, 10, 12),
             by["A2"].id: sra.Triangular(8, 10, 25), by["A3"].id: sra.Triangular(9, 10, 11)}
    res = sra.simulate(proj, dists, n=8000, seed=7)
    code = {a.id: a.source_code for a in proj.activities}
    model = reports.build_sra_report(res, project=proj)

    # driver tornado preserves the engine's score-descending order (by source code)
    tornado = next(t for t in _tables(model) if "driver" in t.headings[0].lower()
                   or any("score" in h.lower() for h in t.headings))
    listed = [str(r[0]) for r in tornado.rows]
    expected = [code[d.activity_id] for d in res.drivers if d.activity_id in code]
    assert listed[:len(expected)] == expected, "tornado must list drivers in engine score order"

    # P50 / P80 finish dates present and equal to the engine
    txt = _all_text(model)
    assert res.percentiles[50].isoformat() in txt and res.percentiles[80].isoformat() in txt

    pdf = tmp_path / "sra.pdf"
    reports.render_pdf(model, pdf)
    assert res.percentiles[80].isoformat() in _pdf_text(pdf)


# --------------------------------------------------------------------------- 4. look-aheads 1/3/6 week
def test_lookahead_windows_are_nested_and_export_xlsx(tmp_path):
    proj, by = _chain(n=10, dur=5)            # ~50 working days; activities march out in time
    res = cpm.compute(proj)

    def codes(weeks):
        m = reports.build_lookahead_report(proj, status_date=EPOCH, weeks=weeks)
        t = _tables(m)[0]
        return {str(r[0]) for r in t.rows}

    one, three, six = codes(1), codes(3), codes(6)
    assert one and one <= three <= six, "1wk ⊆ 3wk ⊆ 6wk look-ahead"
    # an activity whose early start is beyond 6 weeks is absent from the 1-week window
    horizon = EPOCH + dt.timedelta(weeks=1)
    for a in proj.activities:
        es = res.early[a.id][0]
        if es > horizon:
            assert a.source_code not in one, f"{a.source_code} (ES {es}) leaked into the 1-week look-ahead"

    xlsx = tmp_path / "la.xlsx"
    reports.render_xlsx(reports.build_lookahead_report(proj, status_date=EPOCH, weeks=3), xlsx)
    import openpyxl
    ws = openpyxl.load_workbook(str(xlsx)).active
    cells = {str(c.value) for row in ws.iter_rows() for c in row}
    assert three <= cells, "every 3-week look-ahead activity must appear in the XLSX"


# --------------------------------------------------------------------------- 5. delay / variance narrative
def _narr_result():
    cid = "rfi-204#3"

    class _Ev:
        def resolve(self, c):
            return object() if c == cid else None

    narr = narrative.Narrative(
        method="AACE RP 29R-03 MIP 3.7",
        sections=(("Findings", "A differing site condition delayed the foundations."),),
        claims=(agent.Claim(fact_key="delay_days", value=12, citation_id=cid),
                agent.Claim(fact_key="float_consumed_days", value=5, citation_id=cid)),
    )
    val = narrative.NarrativeValidation(ok=True, failures=(), hallucination_rate=0.0)
    return narrative.NarrativeResult(status="finalized", narrative=narr, validation=val,
                                     audit_trail=(), approver="alice")


def test_narrative_report_carries_method_and_only_real_claims(tmp_path):
    nr = _narr_result()
    model = reports.build_narrative_report(nr)
    txt = _all_text(model)

    assert nr.narrative.method in txt, "the AACE/SCL method label must be printed verbatim"
    # every printed claim is one the engine actually made — and each is shown
    claim_table = next(t for t in _tables(model) if any("delay_days" in str(c) for r in t.rows for c in r))
    printed_keys = {str(r[0]) for r in claim_table.rows}
    assert printed_keys == {c.fact_key for c in nr.narrative.claims}
    for c in nr.narrative.claims:
        assert str(c.value) in " ".join(str(x) for r in claim_table.rows for x in r)
        assert c.citation_id in txt

    pdf, docx_ = tmp_path / "narr.pdf", tmp_path / "narr.docx"
    reports.render_pdf(model, pdf)
    reports.render_docx(model, docx_)
    for blob in (_pdf_text(pdf), _docx_text(docx_)):
        assert "29R-03" in blob and "delay_days" in blob


# --------------------------------------------------------------------------- 6. read-only contract
def test_building_reports_is_read_only(tmp_path):
    proj, by = _chain(n=6, dur=5)
    before = importer.network_version_hash(proj)
    reports.build_dcma_report(proj, status_date=EPOCH)
    reports.build_lookahead_report(proj, status_date=EPOCH, weeks=3)
    dists = {a.id: sra.Triangular(4, 5, 8) for a in proj.activities}
    reports.build_sra_report(sra.simulate(proj, dists, n=500, seed=1), project=proj)
    assert importer.network_version_hash(proj) == before, "report building must not mutate the network"


# --------------------------------------------------------------------------- 7. monthly package
def test_monthly_package_writes_all_deliverables(tmp_path):
    proj, by = _chain(n=8, dur=5)
    r = evm.evm(PV, ev=600.0, ac=650.0, period=5)
    es = evm.earned_schedule(PV, ev_now=600.0, at=5)
    dists = {a.id: sra.Triangular(4, 5, 9) for a in proj.activities}
    paths = reports.build_monthly_package(
        proj, status_date=EPOCH,
        evm_inputs={"result": r, "es": es, "pv_curve": PV, "ev_curve": EVC, "ac_curve": ACC},
        sra_dists=dists, narrative_result=_narr_result(), out_dir=tmp_path,
    )
    assert paths, "package must produce files"
    suffixes = {p.suffix for p in paths}
    assert {".pdf", ".docx", ".xlsx"} <= suffixes
    for p in paths:
        assert p.exists() and p.stat().st_size > 0
    # the package covers all five reports (by filename stem)
    stems = " ".join(p.stem.lower() for p in paths)
    for kind in ("dcma", "evm", "sra", "lookahead", "narrative"):
        assert kind in stems, f"package missing the {kind} report"
