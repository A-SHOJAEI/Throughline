"""Contract / audit invariants (ADR 0001 baseline immutability + authoring/observation
separation, ADR 0007 provenance). Per docs/specs/canonical-schema.md.

RED until the models are implemented (Step 2).
"""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy.exc import IntegrityError, StatementError

from scheduling_platform import models as M
from scheduling_platform import network
from scheduling_platform.errors import BaselineImmutableError, ScheduleCycleError

pytestmark = pytest.mark.contract


def _project(session):
    p = M.Project(name="P", data_date=dt.date(2026, 6, 1), status="active")
    session.add(p)
    session.flush()
    return p


# (a) An *approved* BaselineVersion can never be mutated.
def test_approved_baseline_cannot_be_mutated(db_session):
    p = _project(db_session)
    bl = M.BaselineVersion(
        project=p, status="approved", snapshot={"activities": []}, approvals=["pm", "owner"]
    )
    db_session.add(bl)
    db_session.flush()  # initial insert of the approved baseline is allowed
    with pytest.raises(BaselineImmutableError):
        bl.snapshot = {"activities": [{"tampered": True}]}
        db_session.flush()  # mutation of an approved baseline must be rejected


# (b) ProgressObservation.provenance_uri and .confidence are NOT NULL.
def test_progress_observation_provenance_uri_not_null(db_session):
    obs = M.ProgressObservation(
        status_ts=dt.datetime(2026, 6, 1, 12, 0), source_system="cv-vendor",
        est_pct=10.0, confidence=0.8, provenance_uri=None,
    )
    db_session.add(obs)
    with pytest.raises((IntegrityError, StatementError)):
        db_session.flush()


def test_progress_observation_confidence_not_null(db_session):
    obs = M.ProgressObservation(
        status_ts=dt.datetime(2026, 6, 1, 12, 0), source_system="cv-vendor",
        est_pct=10.0, confidence=None, provenance_uri="s3://evidence/1.json",
    )
    db_session.add(obs)
    with pytest.raises((IntegrityError, StatementError)):
        db_session.flush()


# (c) "Where did this number come from?" resolves in ONE single-row query.
def test_provenance_is_answerable_in_one_query(db_session):
    obs = M.ProgressObservation(
        status_ts=dt.datetime(2026, 6, 1, 12, 0), source_system="reconstruct-api",
        est_pct=42.0, confidence=0.9, provenance_uri="s3://evidence/scan-42.json",
    )
    db_session.add(obs)
    db_session.commit()
    db_session.expire_all()
    row = db_session.get(M.ProgressObservation, obs.id)  # single-row SELECT, no join
    assert row.provenance_uri == "s3://evidence/scan-42.json"
    assert row.source_system == "reconstruct-api"


# (d) The observation write-path cannot update an authoring entity in place.
def test_observation_write_path_does_not_mutate_authoring_entity(db_session):
    p = _project(db_session)
    cal = M.Calendar(project=p, name="c", workweek_mask=[True] * 5 + [False] * 2, exceptions=[])
    act = M.Activity(project=p, calendar=cal, source_code="A1", name="A1", duration_days=5)
    db_session.add(act)
    db_session.commit()
    original_name, original_duration = act.name, act.duration_days

    obs = M.ProgressObservation(
        status_ts=dt.datetime(2026, 6, 2, 9, 0), source_system="cv", est_pct=50.0,
        confidence=0.7, provenance_uri="s3://evidence/2.json",
        candidate_activity=[str(act.id)], implicated_guid=["guid-1"],
    )
    db_session.add(obs)
    db_session.commit()
    db_session.expire_all()

    reloaded = db_session.get(M.Activity, act.id)
    assert reloaded.name == original_name  # authoring entity untouched by the observation write
    assert reloaded.duration_days == original_duration


# DAG enforcement at the write path (ADR-aligned: cycles can never be committed).
def test_validated_insert_path_rejects_a_cycle(db_session):
    p = _project(db_session)
    cal = M.Calendar(project=p, name="c", workweek_mask=[True] * 5 + [False] * 2, exceptions=[])
    a = M.Activity(project=p, calendar=cal, source_code="A", name="A", duration_days=1)
    b = M.Activity(project=p, calendar=cal, source_code="B", name="B", duration_days=1)
    db_session.add_all([a, b])
    db_session.flush()
    network.add_relationship(db_session, a, b, M.RelationshipType.FS, 0)
    with pytest.raises(ScheduleCycleError):
        network.add_relationship(db_session, b, a, M.RelationshipType.FS, 0)  # closes A->B->A
