"""A clean Postgres URL for the A1 persistence tests, backed by the shared session-scoped
testcontainer (`_pg` in the root conftest). Each test manages its own schema lifecycle so the
restart round-trip can commit (not roll back) and a second engine can read it back."""
from __future__ import annotations

import pytest


@pytest.fixture
def sql_url(_pg):
    """The live testcontainer Postgres URL (skips when Docker is unavailable, via `_pg`)."""
    return _pg.get_connection_url()
