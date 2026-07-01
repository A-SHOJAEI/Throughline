"""B2 export wedge — a project exports to XER / P6-XML and re-imports ISOMORPHICALLY (round-trip hash
identical), and the /export endpoint returns a downloadable, re-importable, tenant-scoped, audited file.
RED until export_schedule supports 'xer' + the endpoint exists. Real MPXJ (JVM).
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, importer
from scheduling_platform import models as M

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def _project(tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="Export", data_date=dt.date(2026, 6, 1), status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True, True, True, True, True, False, False],
                     exceptions=[])
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A1000", name="Excavate", duration_days=5, calendar=cal)
    b = M.Activity(id=uuid.uuid4(), project=p, source_code="A1010", name="Pour", duration_days=3, calendar=cal)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=b, type=M.RelationshipType.FS,
                   lag_days=2, calendar=cal)
    return p


def _token(tenant="acme", role="owner"):
    return jwt.encode({"sub": "alice", "role": role, "tenant": tenant, "projects": []}, SECRET, algorithm="HS256")


def _rich_project():
    """A richer project (WBS + 2 calendars + FS/SS rels + planned dates) so the round-trip is asserted on
    more than the hash — durations and planned dates must survive too (the hash omits them)."""
    p = M.Project(id=uuid.uuid4(), name="Rich", data_date=dt.date(2026, 6, 1), status="active", tenant_id="acme")
    c5 = M.Calendar(id=uuid.uuid4(), project=p, name="5day", workweek_mask=[True] * 5 + [False, False], exceptions=[])
    c7 = M.Calendar(id=uuid.uuid4(), project=p, name="7day", workweek_mask=[True] * 7, exceptions=[])
    wbs = M.WBSNode(id=uuid.uuid4(), project=p, code="1", name="Phase 1")
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A1000", name="Excavate", duration_days=5, calendar=c5,
                   wbs=wbs, planned_start=dt.datetime(2026, 6, 1, 8, 0), planned_finish=dt.datetime(2026, 6, 5, 16, 0))
    b = M.Activity(id=uuid.uuid4(), project=p, source_code="A1010", name="Pour", duration_days=3, calendar=c7,
                   planned_start=dt.datetime(2026, 6, 8, 8, 0), planned_finish=dt.datetime(2026, 6, 10, 16, 0))
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=b, type=M.RelationshipType.SS,
                   lag_days=2, calendar=c5)
    return p


def _by_code(project):
    return {x.source_code: x for x in project.activities if x.source_code not in {n.name for n in project.wbs_nodes}}


def test_xer_export_reimports_isomorphically_incl_durations_and_dates(tmp_path):
    # Stronger oracle than the network hash (which omits dates/durations AND is confounded by the
    # documented summary-task-as-activity modelling): assert LEAF identity + durations + planned dates +
    # logic + calendars + WBS structure all survive the XER round-trip.
    p = _rich_project()
    out = tmp_path / "out.xer"
    importer.export_schedule(p, "xer", out)
    assert out.exists() and out.stat().st_size > 0
    reimported = importer.import_schedule(out)

    orig, got = _by_code(p), _by_code(reimported)
    assert set(got) == set(orig)                                   # leaf source codes preserved
    for code, a in orig.items():
        r = got[code]
        assert r.duration_days == a.duration_days, f"{code} duration lost: {r.duration_days} != {a.duration_days}"
        assert r.planned_start.date() == a.planned_start.date(), f"{code} start lost"
        assert r.planned_finish.date() == a.planned_finish.date(), f"{code} finish lost"

    # logic (SS + lag), calendars (the two masks), and WBS structure round-trip
    rels = {(r.predecessor.source_code, r.successor.source_code, r.type.value, r.lag_days)
            for r in reimported.relationships}
    assert ("A1000", "A1010", "SS", 2) in rels
    assert {tuple(c.workweek_mask) for c in reimported.calendars} == {tuple(c.workweek_mask) for c in p.calendars}
    assert "Phase 1" in {n.name for n in reimported.wbs_nodes}


def test_export_endpoint_returns_reimportable_file_and_audits(tmp_path):
    store = api.InMemoryStore()
    p = _project("acme")
    store.add_project(p)
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}

    r = client.get(f"/projects/{p.id}/export?format=pmxml", headers=h)
    assert r.status_code == 200 and r.content
    out = tmp_path / "dl.xml"
    out.write_bytes(r.content)
    assert importer.network_version_hash(importer.import_schedule(out)) == importer.network_version_hash(p)

    # tenant-scoped + audited
    assert client.get(f"/projects/{p.id}/export?format=pmxml",
                      headers={"Authorization": f"Bearer {_token('globex')}"}).status_code == 403
    assert any(e["action"] == "schedule.export" for e in client.get(f"/audit?entity_id={p.id}", headers=h).json())
    assert client.get(f"/projects/{p.id}/export?format=bogus", headers=h).status_code in (400, 422)
