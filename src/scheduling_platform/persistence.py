# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""SQLAlchemy-backed store (Phase A1) — wires the canonical Postgres schema into the API runtime so
the authoring domain + baselines are durable across a process restart (ADR 0002).

Scope (see docs/specs/persistence.md): the `Project` graph + `BaselineVersion` are persisted and served
from Postgres; reads return detached, fully-eager-loaded graphs the CPM engine can traverse without a
live session. The remaining served-path stores are sequenced to their own components and kept as
in-memory shims here, NOT silently dropped: jobs + idempotency → A2 (Redis queue); narratives + audit
trail → A7; progress + portfolio + compare → a follow-up persistence pass.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path

from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import selectinload, sessionmaker

from . import models as M
from . import progress
from . import progress_repo
from .db import Base
from .models.observation import ProgressState

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

# Eager-load the whole project graph so a detached Project is fully traversable (CPM reads
# activities/calendars/relationships; WBS is loaded too so any consumer can walk it without a session).
_PROJECT_OPTS = (
    selectinload(M.Project.activities).selectinload(M.Activity.calendar),
    selectinload(M.Project.activities).selectinload(M.Activity.wbs),
    selectinload(M.Project.calendars),
    selectinload(M.Project.wbs_nodes),
    selectinload(M.Project.relationships).selectinload(M.Relationship.predecessor),
    selectinload(M.Project.relationships).selectinload(M.Relationship.successor),
    selectinload(M.Project.relationships).selectinload(M.Relationship.calendar),
)


def make_engine(url, *, pool_size: int = 5, max_overflow: int = 10):
    """A pooled Engine for the served runtime (`pool_pre_ping` so a dropped connection self-heals)."""
    return create_engine(str(url), future=True, pool_pre_ping=True,
                         pool_size=pool_size, max_overflow=max_overflow)


def run_migrations(url) -> None:
    """`alembic upgrade head` against `url` — migrations-on-boot."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", str(url))
    command.upgrade(cfg, "head")


def downgrade_base(url) -> None:
    """`alembic downgrade base` — drops all tables AND clears `alembic_version` (symmetric teardown
    so a shared test database is left pristine for the next test)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", str(url))
    command.downgrade(cfg, "base")


def backfill_tenant(engine, *, tenant) -> int:
    """Stamp `tenant_id = tenant` on every project with a NULL tenant (A4b S2 — the pre-flip ops step so
    no legacy row is orphaned when strict/fail-closed tenant isolation is enabled). Returns the row count;
    idempotent (a second run stamps 0). Already-tagged projects are untouched."""
    from sqlalchemy import update
    with engine.begin() as conn:
        result = conn.execute(
            update(M.Project).where(M.Project.tenant_id.is_(None)).values(tenant_id=tenant))
        return int(result.rowcount or 0)


def schema_drift(engine) -> list:
    """Autogenerate-compare the ORM models against the live schema; `[]` ⇒ no drift (ADR 0002 contract)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        return compare_metadata(ctx, Base.metadata)


class _ProjectView:
    """Dict-like read view so the API (which does `store.projects.get(id)` / `.items()`) is unchanged."""

    def __init__(self, store: "SqlAlchemyStore"):
        self._store = store

    def get(self, project_id):
        return self._store.get_project(project_id)

    def items(self):
        return [(p.id, p) for p in self._store.list_projects()]


class _BaselineView:
    def __init__(self, store: "SqlAlchemyStore"):
        self._store = store

    def get(self, baseline_id):
        return self._store.get_baseline(baseline_id)


class _ForecastView:
    """Read view exposing persisted forecasts in the same shape as InMemoryStore.forecasts —
    `{fid: {"id": fid, "project_id": <uuid>, **payload}}` — so export/purge + readers are store-agnostic."""
    def __init__(self, store: "SqlAlchemyStore"):
        self._store = store

    def get(self, fid):
        return self._store.get_forecast(fid)

    def items(self):
        return self._store.list_forecasts().items()

    def values(self):
        return self._store.list_forecasts().values()


class SqlAlchemyStore:
    """Production store: authoring + baselines in Postgres; the same surface as the in-memory store."""

    def __init__(self, engine):
        self.engine = engine
        # expire_on_commit=False so a returned object stays usable (with its loaded graph) after the
        # session closes — the engine traverses detached Project graphs outside any session.
        self._Session = sessionmaker(bind=engine, future=True, expire_on_commit=False)
        self.projects = _ProjectView(self)
        self.baselines = _BaselineView(self)
        self.forecasts = _ForecastView(self)   # Track B.2: durable forecasts (forecast_version table)
        self.strict_tenant = False         # A4b S2: fail-closed tenant isolation (set by create_app)
        # Track B.1: the progress aggregate is durable (hydrated from progress_state, flushed on write).
        self.progress = progress.ProgressStore()
        self._hydrate_progress()
        # --- still-in-memory served-path stores (documented; sequenced to A2/B.2/follow-up) ---
        self.jobs: dict = {}
        self.idempotency: dict = {}
        self.narratives: dict = {}
        self.portfolio_snapshots: list = []
        self.compare_baselines: dict = {}
        self.project_locations: dict = {}

    def _hydrate_progress(self) -> None:
        """Load every persisted per-project progress snapshot into the in-memory aggregate (restart-safe)."""
        with self._Session() as s:
            for row in s.execute(select(ProgressState)).scalars():
                progress_repo.load_into(self.progress, row.project_id, row.payload)

    def persist_progress(self, project_id=None) -> None:
        """Flush the progress aggregate to Postgres — one project (after a mutation) or all. Upserts the
        project's progress_state row so the reality-capture/status-update state survives a restart."""
        pids = ([project_id] if project_id is not None
                else ({o.project_id for o in self.progress.observations.values()}
                      | {p.project_id for p in self.progress.periods}))
        with self._Session() as s:
            for pid in pids:
                payload = progress_repo.dump_project(self.progress, pid)
                row = s.get(ProgressState, pid)
                if row is None:
                    s.add(ProgressState(project_id=pid, payload=payload))
                else:
                    row.payload = payload
            s.commit()

    def purge_project(self, project_id) -> None:
        """Erasure (D3): drop the project's in-memory progress + its durable snapshot row."""
        self.progress.purge_project(project_id)
        with self._Session() as s:
            row = s.get(ProgressState, project_id)
            if row is not None:
                s.delete(row)
                s.commit()

    # --- Track B.2: durable forecasts (ADR 0001: a forecast is NEVER a baseline) ---------------------
    def _forecast_record(self, row) -> dict:
        """Same shape as InMemoryStore.forecasts[fid]: id + project_id + the artifact payload fields."""
        return {"id": str(row.id), "project_id": row.project_id, **(row.payload or {})}

    def add_forecast(self, project_id, artifact) -> str:
        from .models.authoring import ForecastVersion
        dd = artifact.get("data_date")
        # coerce the payload to JSON-safe values (date/datetime/uuid → str) so JSONB insert never crashes;
        # the typed data_date column keeps the real date.
        payload = json.loads(json.dumps(dict(artifact), default=str))
        with self._Session() as s:
            row = ForecastVersion(project_id=project_id, payload=payload,
                                  status=str(artifact.get("status", "forecast")),
                                  data_date=dd if isinstance(dd, dt.date) else None)
            s.add(row)
            s.commit()
            return str(row.id)

    def get_forecast(self, fid):
        from .models.authoring import ForecastVersion
        try:
            key = uuid.UUID(str(fid))                  # a malformed key → None (parity with dict.get)
        except (ValueError, TypeError):
            return None
        with self._Session() as s:
            row = s.get(ForecastVersion, key)
            return self._forecast_record(row) if row is not None else None

    def list_forecasts(self) -> dict:
        from .models.authoring import ForecastVersion
        with self._Session() as s:
            return {str(r.id): self._forecast_record(r)
                    for r in s.execute(select(ForecastVersion)).scalars()}

    # --- B.3: D3 tenant export/erasure on the production store -----------------------------------------
    def _tenant_project_ids(self, tenant):
        with self._Session() as s:
            return [p.id for p in
                    s.execute(select(M.Project).where(M.Project.tenant_id == tenant)).scalars()]

    def export_tenant(self, tenant) -> dict:
        """D3 portability on Postgres — same bundle shape as InMemoryStore.export_tenant."""
        from .models.authoring import BaselineVersion
        pids = set(self._tenant_project_ids(tenant))
        pset = {str(x) for x in pids}
        with self._Session() as s:
            projects = [{"id": str(p.id), "name": p.name, "status": p.status} for p in
                        s.execute(select(M.Project).where(M.Project.tenant_id == tenant)).scalars()]
            baselines = ([{"id": str(b.id), "project_id": str(b.project_id), "status": b.status} for b in
                          s.execute(select(BaselineVersion)
                                    .where(BaselineVersion.project_id.in_(pids))).scalars()] if pids else [])
        return {
            "tenant": tenant, "projects": projects, "baselines": baselines,
            "narratives": [nid for nid, n in self.narratives.items() if n["project_id"] in pids],
            "forecasts": [fid for fid, f in self.list_forecasts().items() if str(f["project_id"]) in pset],
            "portfolio": [snap for snap in self.portfolio_snapshots if str(snap.get("project_id")) in pset],
            "locations": {str(pid): z for pid, z in self.project_locations.items() if pid in pids},
            "audit": self.audit_query(tenant=tenant),
        }

    def purge_tenant(self, tenant) -> dict:
        """D3 right-to-erasure on Postgres — delete the tenant's projects (+ cascade) + baselines/forecasts/
        progress + audit + in-memory shims. Returns per-kind counts."""
        from .models.authoring import BaselineVersion, ForecastVersion
        from .models.observation import AuditEvent
        pids = self._tenant_project_ids(tenant)
        pset = {str(x) for x in pids}
        counts = {}
        for pid in pids:                              # progress_state row + in-memory progress aggregate
            self.purge_project(pid)
        with self._Session() as s:
            if pids:
                counts["forecasts"] = s.execute(
                    delete(ForecastVersion).where(ForecastVersion.project_id.in_(pids))).rowcount
                counts["baselines"] = s.execute(
                    delete(BaselineVersion).where(BaselineVersion.project_id.in_(pids))).rowcount
            counts["audit"] = s.execute(delete(AuditEvent).where(AuditEvent.tenant == tenant)).rowcount
            projs = list(s.execute(select(M.Project).where(M.Project.tenant_id == tenant)).scalars())
            for p in projs:
                s.delete(p)                           # cascades activities/calendars/wbs/relationships
            counts["projects"] = len(projs)
            s.commit()
        # in-memory shims (narratives/portfolio/compare/locations) — same scoping as InMemoryStore
        self.narratives = {k: v for k, v in self.narratives.items() if v["project_id"] not in pids}
        self.compare_baselines = {k: v for k, v in self.compare_baselines.items()
                                  if v["project_id"] not in pids}
        self.portfolio_snapshots = [s2 for s2 in self.portfolio_snapshots
                                    if str(s2.get("project_id")) not in pset]
        for pid in pids:
            self.project_locations.pop(pid, None)
        return counts

    def record_audit(self, *, actor, tenant, action, entity_type, entity_id, detail=None):
        ev = M.AuditEvent(actor=actor, tenant=tenant, action=action, entity_type=entity_type,
                          entity_id=str(entity_id) if entity_id is not None else None, detail=detail or {})
        with self._Session.begin() as s:
            s.add(ev)
        return {"action": action, "entity_id": ev.entity_id}

    def audit_query(self, *, entity_id=None, tenant=None, action=None):
        # NOTE: the /audit endpoint tenant-scopes in Python (keeping legacy None-tenant rows visible).
        # Don't "optimize" that into this WHERE — pushing tenant here would drop legacy rows (A4b/A7a).
        with self._Session() as s:
            stmt = select(M.AuditEvent).order_by(M.AuditEvent.ts.desc())
            if entity_id is not None:
                stmt = stmt.where(M.AuditEvent.entity_id == str(entity_id))
            if tenant is not None:
                stmt = stmt.where(M.AuditEvent.tenant == tenant)
            if action is not None:
                stmt = stmt.where(M.AuditEvent.action == action)
            return [{"ts": e.ts.isoformat() if e.ts else None, "actor": e.actor, "tenant": e.tenant,
                     "action": e.action, "entity_type": e.entity_type, "entity_id": e.entity_id,
                     "detail": e.detail or {}} for e in s.scalars(stmt).all()]

    def ready(self) -> bool:
        """Readiness probe (A6): the database connection is reachable."""
        from sqlalchemy import text
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    # ---- authoring (persisted) ------------------------------------------------------
    def add_project(self, project):
        with self._Session.begin() as s:
            s.add(project)                     # cascades to activities / calendars / relationships
        return project.id

    def get_project(self, project_id):
        with self._Session() as s:
            p = s.get(M.Project, project_id, options=list(_PROJECT_OPTS))
            if p is None:
                return None
            s.expunge_all()                    # detach with the graph fully loaded
            return p

    def list_projects(self):
        with self._Session() as s:
            # .unique() is defensive (a no-op for selectinload, which fans out per-relationship IN
            # queries rather than a cartesian join); it only matters if a collection joinedload is added.
            ps = s.scalars(select(M.Project).options(*_PROJECT_OPTS)).unique().all()
            s.expunge_all()
            return list(ps)

    # ---- baselines (persisted; ADR 0001 immutability enforced by the ORM event listener) -------
    def add_baseline(self, project_id, *, status="draft", snapshot=None, approvals=None):
        bv = M.BaselineVersion(project_id=project_id, status=status,
                               snapshot=snapshot or {}, approvals=list(approvals or []))
        with self._Session.begin() as s:
            s.add(bv)
        return bv.id

    def get_baseline(self, baseline_id):
        with self._Session() as s:
            bv = s.get(M.BaselineVersion, baseline_id)
            if bv is None:
                return None
            return {"id": bv.id, "project_id": bv.project_id, "status": bv.status,
                    "snapshot": bv.snapshot, "approvals": list(bv.approvals)}

    def approve_baseline(self, baseline_id, *, approver=None):
        """The governed draft→approved transition (allowed by the ORM listener). Appends `approver` to
        the logged approvals. Re-approving an already-approved baseline raises (immutable, ADR 0001)."""
        with self._Session.begin() as s:
            bv = s.get(M.BaselineVersion, baseline_id)
            if bv is None:
                raise KeyError(baseline_id)
            bv.status = "approved"
            if approver is not None:
                bv.approvals = list(bv.approvals or []) + [approver]
        return baseline_id

    def mutate_baseline(self, baseline_id, **changes):
        """Apply changes to a baseline; the ORM before_update listener rejects mutating an APPROVED one."""
        with self._Session.begin() as s:
            bv = s.get(M.BaselineVersion, baseline_id)
            if bv is None:
                raise KeyError(baseline_id)
            for k, v in changes.items():
                setattr(bv, k, v)              # commit → before_update → BaselineImmutableError if approved

    # ---- in-memory shims for the sequenced stores (drop-in compatibility) ----------------------
    def add_portfolio_snapshot(self, snapshot):
        self.portfolio_snapshots.append(snapshot)
        return snapshot

    def add_compare_baseline(self, project_id, baseline_project):
        import uuid
        bid = uuid.uuid4()
        self.compare_baselines[bid] = {"project_id": project_id, "project": baseline_project}
        return bid

    def set_locations(self, project_id, zones):
        self.project_locations[project_id] = list(zones)

    def add_narrative(self, project_id, result, evidence=None):
        import uuid
        nid = str(uuid.uuid4())
        self.narratives[nid] = {"project_id": project_id, "result": result, "evidence": evidence}
        return nid
