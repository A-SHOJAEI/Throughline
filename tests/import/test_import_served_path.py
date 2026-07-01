"""A3 — a real committed P6 XER imports through the served POST /imports job and PERSISTS in Postgres,
readable via the API and surviving a process restart. No stub: the real MPXJ JVM path runs end-to-end.
RED until scheduling_platform.executors.import_executor exists + ImportIn carries a uri.

Real MPXJ (JVM) + real Postgres (testcontainers; via the shared `_pg`).
"""
from __future__ import annotations

import pathlib
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, executors, jobqueue, persistence
from scheduling_platform.db import Base

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"
COMMITTED = pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "committed"
XER = COMMITTED / "engineering-community-primavera-sample.xer"


@pytest.fixture
def sql_url(_pg):
    return _pg.get_connection_url()


def test_import_executor_rejects_bad_input_and_path_traversal():
    # Offline guards (no DB/JVM): wrong kind / missing uri / a uri escaping the import root are refused.
    ex = executors.import_executor(store=None, import_root=COMMITTED)
    with pytest.raises(ValueError):
        ex("forecast", {})
    with pytest.raises(ValueError):
        ex("import", {})
    with pytest.raises(PermissionError):
        ex("import", {"uri": "/etc/passwd"})                       # outside the root
    with pytest.raises(PermissionError):
        ex("import", {"uri": str(COMMITTED / ".." / ".." / "secret.txt")})  # traversal


def test_real_xer_imports_through_the_job_and_persists(sql_url):
    if not XER.exists():
        pytest.skip(f"missing committed fixture {XER}")

    eng = persistence.make_engine(sql_url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    try:
        store = persistence.SqlAlchemyStore(eng)
        # served path: a durable-queue-shaped app whose import executor is the REAL MPXJ importer + persist
        app = api.create_app(
            store=store,
            queue=jobqueue.InlineJobQueue(executors.import_executor(store, import_root=COMMITTED)),
            jwt_secret=SECRET)
        client = TestClient(app)
        token = jwt.encode({"sub": "u1", "role": "owner", "projects": [], "tenant": "acme"}, SECRET, algorithm="HS256")
        h = {"Authorization": f"Bearer {token}"}

        handle = client.post("/imports", headers=h, json={"uri": str(XER)}).json()
        state = client.get(f"/jobs/{handle['job_id']}", headers=h).json()
        assert state["status"] == jobqueue.SUCCEEDED            # real import ran (no stub)
        result = client.get(state["result_url"], headers=h).json()
        assert result["provenance"]["engine"] == "mpxj"
        assert result["activities"] > 0                          # the XER had real tasks
        pid = result["project_id"]

        # the imported schedule is persisted + visible through the API
        assert client.get(f"/projects/{pid}", headers=h).json()["id"] == pid
        acts = client.get(f"/projects/{pid}/activities", headers=h).json()
        assert len(acts) == result["activities"]
        # the imported project is auditable by its own id (A7a import.complete provenance)
        audit = client.get(f"/audit?entity_id={pid}", headers=h).json()
        assert any(e["action"] == "import.complete" for e in audit)
    finally:
        eng.dispose()

    # survives a process restart (fresh engine reads it from Postgres)
    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)
        p2 = store2.get_project(uuid.UUID(pid))
        assert p2 is not None
        # the imported CHILD graph survived, not just the Project row (the real A3 guarantee)
        assert len(p2.activities) == result["activities"]
        assert len(p2.relationships) > 0          # the XER carries real logic
        assert p2.tenant_id == "acme"             # imported project is bound to the submitter's tenant (A4b)
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()
