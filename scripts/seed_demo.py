# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""E5 one-command demo seed. Idempotently creates a small sample project + an approved baseline so a fresh
`docker compose up` shows the import→forecast→narrate→approve loop with real data. Store-agnostic: `seed(store)`
works on any store (in-memory or SqlAlchemy); `main()` wires the SqlAlchemy store from TL_DATABASE_URL and
runs migrations first. Safe to run repeatedly (skips if the demo project already exists)."""
from __future__ import annotations

import datetime as dt
import os
import uuid

from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

DEMO_NAME = "Demo Tower"
EPOCH = dt.date(2026, 6, 1)


def _demo_project():
    p = M.Project(id=uuid.uuid4(), name=DEMO_NAME, data_date=EPOCH, status="active", tenant_id="demo")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="5-day", workweek_mask=[True] * 5 + [False] * 2,
                     exceptions=[])
    prev = None
    for code, name, dur in [("A", "Excavate", 5), ("B", "Foundations", 8), ("C", "Structure", 20),
                            ("D", "Envelope", 15), ("E", "Fit-out", 25)]:
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=name, duration_days=dur,
                       calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p


def _already_seeded(store) -> bool:
    try:
        items = store.projects.items() if hasattr(store.projects, "items") else store.projects.items()
        return any(getattr(p, "name", None) == DEMO_NAME for _pid, p in items)
    except Exception:
        return False


def seed(store) -> str | None:
    """Add the demo project + an approved baseline to `store`. Returns the project id, or None if it already
    exists. Idempotent."""
    if _already_seeded(store):
        return None
    p = _demo_project()
    pid = store.add_project(p)
    # demo convenience only: a real baseline goes through approve_baseline's multi-approver gate (ADR 0001).
    store.add_baseline(pid, status="approved",
                       snapshot={"activities": [{"code": a.source_code, "dur": a.duration_days}
                                                for a in p.activities]})
    return str(pid)


def main() -> int:
    from scheduling_platform import persistence
    url = os.environ.get("TL_DATABASE_URL",
                         "postgresql+psycopg://throughline:throughline@postgres:5432/throughline")
    persistence.run_migrations(url)
    store = persistence.SqlAlchemyStore(persistence.make_engine(url))
    pid = seed(store)
    print(f"demo seed: {'created ' + pid if pid else 'already present'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
