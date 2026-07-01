"""Alembic migration is reversible and matches the models with no autogenerate drift.
Per docs/specs/canonical-schema.md. Runs against the testcontainer Postgres.

RED until the Alembic env + models are implemented (Step 2): the top-level app import fails, and
`alembic.ini` does not yet exist.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from scheduling_platform.db import Base  # noqa: F401  (RED: not implemented yet)
import scheduling_platform.models  # noqa: F401

pytestmark = pytest.mark.contract

REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _config(url: str) -> Config:
    assert ALEMBIC_INI.exists(), f"missing {ALEMBIC_INI} (implement the Alembic env in Step 2)"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_upgrade_head_then_downgrade_base_is_reversible(engine):
    cfg = _config(engine.url.render_as_string(hide_password=False))
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")  # must not raise -> migration is fully reversible
    command.upgrade(cfg, "head")  # and re-appliable
    command.downgrade(cfg, "base")


def test_models_match_head_with_no_autogenerate_drift(engine):
    cfg = _config(engine.url.render_as_string(hide_password=False))
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        diff = compare_metadata(ctx, Base.metadata)
    command.downgrade(cfg, "base")
    assert diff == [], f"schema drift between models and migration head: {diff}"
