"""Shared pytest fixtures.

ADR 0002 makes PostgreSQL the system of record, so the schema tests run against a real,
ephemeral Postgres started via Docker testcontainers (smoke-verified: postgres:16-alpine,
driver=psycopg). Each test runs inside an outer transaction that is rolled back, so tests are
isolated while the schema is built once per session.

This module is INFRA ONLY — it must not import the application package, so it stays importable
while `scheduling_platform` does not yet exist. The schema tests import the app themselves and
err with ImportError until the models land (Step 2); that is the intended RED.
"""
from __future__ import annotations

import pytest

PG_IMAGE = "postgres:16-alpine"


@pytest.fixture(scope="session")
def _pg():
    pytest.importorskip("testcontainers.postgres", reason="testcontainers not installed")
    from testcontainers.postgres import PostgresContainer

    try:
        container = PostgresContainer(PG_IMAGE, driver="psycopg")
        container.start()
    except Exception as exc:  # Docker daemon down / image pull blocked
        pytest.skip(f"Docker Postgres testcontainer unavailable: {exc}")
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture(scope="session")
def engine(_pg):
    from sqlalchemy import create_engine

    eng = create_engine(_pg.get_connection_url(), future=True)
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture
def _schema(engine):
    """Create the canonical schema per ORM test, dropping it afterward.

    Function-scoped (and drop-first) so the shared container database is left clean for the
    migration tests, which run `alembic upgrade head` and would otherwise collide with tables
    created here.
    """
    from scheduling_platform.db import Base
    import scheduling_platform.models  # noqa: F401  -- import so every mapper is registered

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    try:
        yield
    finally:
        Base.metadata.drop_all(engine)


@pytest.fixture
def db_session(engine, _schema):
    """A Session wrapped in an outer transaction that is rolled back after each test, so tests
    are isolated even though the schema is created once per session."""
    from sqlalchemy.orm import Session

    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        if outer.is_active:
            outer.rollback()
        connection.close()
