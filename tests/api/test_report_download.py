"""Hardening — report download endpoint: surface the gated B2 report engine (reports.py) over HTTP.
DCMA / look-ahead / narrative reports → PDF/DOCX/XLSX, tenant-scoped + audited, bad inputs rejected.

RED until GET /projects/{id}/reports/{kind} exists.
"""
from __future__ import annotations

import datetime as dt
import io
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import agent, api, narrative
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

pytestmark = pytest.mark.contract

EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _project(tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="Rep", data_date=EPOCH, status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    prev = None
    for c in ("A", "B", "C"):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=5, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p


def _token(tenant="acme", role="owner"):
    return jwt.encode({"sub": "pm", "role": role, "tenant": tenant, "projects": []}, SECRET, algorithm="HS256")


def _client(store):
    return TestClient(api.create_app(store=store, jwt_secret=SECRET))


def _stored_narrative(store, project_id):
    narr = narrative.Narrative(
        method="AACE RP 29R-03 MIP 3.7",
        sections=(("Findings", "A differing site condition delayed the foundations."),),
        claims=(agent.Claim(fact_key="delay_days", value=12, citation_id="rfi-1#0"),))
    val = narrative.NarrativeValidation(ok=True, failures=(), hallucination_rate=0.0)
    res = narrative.NarrativeResult(status="finalized", narrative=narr, validation=val, audit_trail=(),
                                    approver="alice")
    return store.add_narrative(project_id, res)


# --------------------------------------------------------------------------- downloads
def test_dcma_pdf_and_docx_download():
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}

    r = client.get(f"/projects/{p.id}/reports/dcma?format=pdf", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
    assert r.content[:5] == b"%PDF-" and "attachment" in r.headers.get("content-disposition", "")

    d = client.get(f"/projects/{p.id}/reports/dcma?format=docx", headers=h)
    assert d.status_code == 200
    import docx
    doc = docx.Document(io.BytesIO(d.content))
    text = "\n".join(p.text for p in doc.paragraphs) + "".join(
        c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "relationship_types" in text


def test_lookahead_xlsx_download():
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}
    r = client.get(f"/projects/{p.id}/reports/lookahead?format=xlsx&weeks=3", headers=h)
    assert r.status_code == 200
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.active is not None


def test_narrative_download_and_missing_id():
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    nid = _stored_narrative(store, p.id)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}

    r = client.get(f"/projects/{p.id}/reports/narrative?format=docx&narrative_id={nid}", headers=h)
    assert r.status_code == 200
    import docx
    text = "\n".join(par.text for par in docx.Document(io.BytesIO(r.content)).paragraphs)
    assert "29R-03" in text or "AACE" in text
    # unknown narrative id -> 404
    assert client.get(f"/projects/{p.id}/reports/narrative?format=docx&narrative_id=nope",
                      headers=h).status_code == 404


# --------------------------------------------------------------------------- bad inputs + authz
def test_narrative_xlsx_does_not_500_on_a_slashed_title():
    # the narrative report title contains "/", which is an invalid xlsx sheet-title char — must not 500
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    nid = _stored_narrative(store, p.id)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}
    r = client.get(f"/projects/{p.id}/reports/narrative?format=xlsx&narrative_id={nid}", headers=h)
    assert r.status_code == 200
    import openpyxl
    assert openpyxl.load_workbook(io.BytesIO(r.content)).active is not None


def test_unknown_kind_and_format_are_422():
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}
    assert client.get(f"/projects/{p.id}/reports/bogus?format=pdf", headers=h).status_code == 422
    assert client.get(f"/projects/{p.id}/reports/dcma?format=bogus", headers=h).status_code == 422


def test_tenant_scoped_and_audited():
    store = api.InMemoryStore()
    p = _project("acme")
    store.add_project(p)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token('acme')}"}
    assert client.get(f"/projects/{p.id}/reports/dcma?format=pdf", headers=h).status_code == 200
    # cross-tenant denied
    assert client.get(f"/projects/{p.id}/reports/dcma?format=pdf",
                      headers={"Authorization": f"Bearer {_token('globex')}"}).status_code == 403
    audit = client.get(f"/audit?entity_id={p.id}", headers=h).json()
    assert any(e["action"] == "report.download" for e in audit)
