# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""FastAPI HTTP surface over the verified engine (Roadmap Phase 6, §6.1; docs/specs/api-layer.md).

A contract-tested boundary so the UI + integrations can drive importer/cpm/dcma/sra/.../narrative —
**without weakening any domain guarantee** (ADR 0001 baseline immutability, ADR 0005/0009 narrative
HITL + no LLM write path, provenance). Resource reads + explicit async **job-handle** endpoints for
heavy work. OIDC bearer auth with role + project scoping; OpenAPI 3.1 auto-generated.

MVP backing is an in-memory store + a stub/inline job executor (offline + deterministic, per the
codebase discipline); the SQLAlchemy-backed store + a real job queue + a real OIDC verifier are the
production wiring (same interfaces). The domain guarantees are enforced here, at the boundary, so they
hold regardless of backend.
"""
from __future__ import annotations

import datetime as dt
import math
import time
import uuid
from dataclasses import dataclass, field

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, Response, status
from pydantic import BaseModel
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from . import auth, cpm, dcma, evm, jobqueue, narrative, progress, reforecast, telemetry

_APPROVER_ROLES = frozenset({"controls", "pm", "owner"})
_ORG_WIDE_ROLES = frozenset({"owner", "exec"})
GOVERNED_MIN_APPROVALS = 2          # ADR 0001: re-baselining is a multi-approval action (server-enforced floor)


# --------------------------------------------------------------------------- store


class InMemoryStore:
    """MVP store. Production swaps a SQLAlchemy-backed store with the same interface."""

    def __init__(self):
        self.projects: dict = {}       # {uuid: models.Project}
        self.baselines: dict = {}      # {uuid: {project_id, status, snapshot}}
        self.narratives: dict = {}     # {str: NarrativeResult}
        self.jobs: dict = {}           # {str: {status, kind, result}}
        self.idempotency: dict = {}    # {key: job_id}
        self.progress = progress.ProgressStore()   # evidence store (observations/actuals/transformations)
        self.portfolio_snapshots: list = []         # immutable per-project projection rows (ADR 0002)
        self.compare_baselines: dict = {}           # {baseline_id: {project_id, project}}
        self.project_locations: dict = {}           # {project_id: [zone names]}
        self.audit: list = []                        # append-only audit trail (A7a)
        self.forecasts: dict = {}                    # {str: forecast artifact} (B3 promote; never a baseline)
        self.strict_tenant: bool = False             # A4b S2: fail-closed tenant isolation (set by create_app)

    def add_forecast(self, project_id, artifact):
        fid = str(uuid.uuid4())
        self.forecasts[fid] = {"id": fid, "project_id": project_id, **artifact}
        return fid

    def add_portfolio_snapshot(self, snapshot):
        self.portfolio_snapshots.append(snapshot)
        return snapshot

    def add_compare_baseline(self, project_id, baseline_project):
        bid = uuid.uuid4()
        self.compare_baselines[bid] = {"project_id": project_id, "project": baseline_project}
        return bid

    def set_locations(self, project_id, zones):
        self.project_locations[project_id] = list(zones)

    def add_project(self, project):
        self.projects[project.id] = project
        return project.id

    def add_baseline(self, project_id, *, status="draft", snapshot=None, effective_date=None,
                     approvals=None):
        bid = uuid.uuid4()
        self.baselines[bid] = {"id": bid, "project_id": project_id, "status": status,
                               "snapshot": snapshot or {}, "approvals": list(approvals or []),
                               "created_at": dt.datetime.now(dt.timezone.utc).replace(tzinfo=None),
                               "effective_date": effective_date}
        return bid

    def approve_baseline(self, baseline_id, *, approver, project, required=2):
        """Record a DISTINCT approval; finalize to 'approved' once the governed threshold (ADR 0001) is
        met, validated through the engine `reforecast.rebaseline`. Re-approving an approved baseline raises.
        Returns (baseline_record, just_finalized: bool)."""
        bl = self.baselines[baseline_id]
        if bl["status"] == "approved":
            raise reforecast.ReBaselineRequiresApproval("baseline already approved (immutable, ADR 0001)")
        if approver not in bl["approvals"]:
            bl["approvals"].append(approver)
        finalized = False
        try:
            reforecast.rebaseline(project, approvals=bl["approvals"], required=required)
        except reforecast.ReBaselineRequiresApproval:
            return bl, finalized                                # still short of the threshold → stays draft
        bl["status"] = "approved"
        finalized = True
        return bl, finalized

    def add_narrative(self, project_id, result, evidence=None):
        nid = str(uuid.uuid4())
        self.narratives[nid] = {"project_id": project_id, "result": result, "evidence": evidence}
        return nid

    def _tenant_project_ids(self, tenant):
        return {pid for pid, p in self.projects.items() if getattr(p, "tenant_id", None) == tenant}

    def export_tenant(self, tenant) -> dict:
        """D3 right-to-portability: every record owned by `tenant` (projects + dependents + audit)."""
        pids = self._tenant_project_ids(tenant)
        pset = {str(pid) for pid in pids}
        return {
            "tenant": tenant,
            "projects": [{"id": str(p.id), "name": p.name, "status": p.status} for pid, p in
                         self.projects.items() if pid in pids],
            "baselines": [{"id": str(b["id"]), "project_id": str(b["project_id"]), "status": b["status"]}
                          for b in self.baselines.values() if b["project_id"] in pids],
            "narratives": [nid for nid, n in self.narratives.items() if n["project_id"] in pids],
            "forecasts": [fid for fid, f in self.forecasts.items() if str(f["project_id"]) in pset],
            "portfolio": [s for s in self.portfolio_snapshots if str(s.get("project_id")) in pset],
            "locations": {str(pid): z for pid, z in self.project_locations.items() if pid in pids},
            "audit": [e for e in self.audit if e["tenant"] == tenant],
        }

    def purge_tenant(self, tenant) -> dict:
        """D3 right-to-erasure: delete all of `tenant`'s projects + dependents + audit. Returns counts."""
        pids = self._tenant_project_ids(tenant)
        pset = {str(pid) for pid in pids}
        counts = {}

        def _drop_dict(d, keep):
            before = len(d)
            for k in [k for k, v in d.items() if not keep(v)]:
                del d[k]
            return before - len(d)

        counts["baselines"] = _drop_dict(self.baselines, lambda b: b["project_id"] not in pids)
        counts["narratives"] = _drop_dict(self.narratives, lambda n: n["project_id"] not in pids)
        counts["forecasts"] = _drop_dict(self.forecasts, lambda f: str(f["project_id"]) not in pset)
        counts["compare_baselines"] = _drop_dict(self.compare_baselines,
                                                 lambda c: c["project_id"] not in pids)
        for pid in pids:
            self.project_locations.pop(pid, None)
            if hasattr(self.progress, "purge_project"):
                self.progress.purge_project(pid)
        self.portfolio_snapshots = [s for s in self.portfolio_snapshots if str(s.get("project_id")) not in pset]
        counts["audit"] = len([e for e in self.audit if e["tenant"] == tenant])
        self.audit = [e for e in self.audit if e["tenant"] != tenant]
        counts["projects"] = _drop_dict(self.projects, lambda p: getattr(p, "tenant_id", None) != tenant)
        return counts

    def ready(self) -> bool:
        return True       # in-memory store is always ready (the SQL store probes its connection)

    def persist_progress(self, project_id=None) -> None:
        return None       # already durable for this process's lifetime; SqlAlchemyStore flushes to Postgres

    def record_audit(self, *, actor, tenant, action, entity_type, entity_id, detail=None):
        ev = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "actor": actor, "tenant": tenant,
              "action": action, "entity_type": entity_type,
              "entity_id": str(entity_id) if entity_id is not None else None, "detail": detail or {}}
        self.audit.append(ev)
        return ev

    def audit_query(self, *, entity_id=None, tenant=None, action=None):
        out = list(reversed(self.audit))                          # newest first
        if entity_id is not None:
            out = [e for e in out if e["entity_id"] == str(entity_id)]
        if tenant is not None:
            out = [e for e in out if e["tenant"] == tenant]
        if action is not None:
            out = [e for e in out if e["action"] == action]
        return out


# --------------------------------------------------------------------------- auth / RBAC


@dataclass(frozen=True)
class Principal:
    sub: str
    role: str
    projects: frozenset = field(default_factory=frozenset)
    tenant: object = None        # owning tenant (A4b); None = legacy single-tenant token
    wbs_scope: frozenset = field(default_factory=frozenset)   # A4c: WBS branch codes; empty = unrestricted


def _get_principal(request: Request) -> Principal:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        claims = request.app.state.verifier(header[7:])   # OIDC/JWKS in prod; HS256 dev default
    except auth.AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid bearer token: {exc}")
    ws = claims.get("wbs_scope", [])
    if isinstance(ws, str):          # a scalar claim → one code (don't frozenset a string into per-char)
        ws = [ws]
    return Principal(sub=claims.get("sub"), role=claims.get("role", ""),
                     projects=frozenset(claims.get("projects", [])), tenant=claims.get("tenant"),
                     wbs_scope=frozenset(ws))


def _wbs_visible_codes(project, principal):
    """A4c WBS-branch RBAC: the set of activity source_codes a principal may read, or None when the
    principal has no `wbs_scope` (unrestricted). The visible set is every activity whose WBS node is the
    scoped node OR a descendant of it (subtree-inclusive); an unassigned activity is in no branch. A scope
    that matches no node yields the empty set (fail-closed — shows nothing, not everything)."""
    scope = getattr(principal, "wbs_scope", frozenset())
    if not scope:
        return None
    nodes = list(project.wbs_nodes)
    children: dict = {}
    for n in nodes:
        children.setdefault(n.parent_id, []).append(n)
    subtree_ids: set = set()
    stack = [n for n in nodes if n.code in scope]
    while stack:
        n = stack.pop()
        if n.id in subtree_ids:
            continue
        subtree_ids.add(n.id)
        stack.extend(children.get(n.id, []))
    return {a.source_code for a in project.activities
            if a.wbs is not None and a.wbs.id in subtree_ids}


def _tenant_value_ok(principal_tenant, resource_tenant, *, strict: bool = False) -> bool:
    """The one tenant-isolation rule, shared by every tenant-checked surface (projects, portfolio, jobs).
    Fail-OPEN by default (a no-tenant principal is unconstrained; an untagged resource is visible). In
    `strict` (fail-closed) mode a principal that CARRIES a tenant is allowed ONLY an exact-match resource —
    untagged or cross-tenant is denied (A4b S2). A no-tenant (legacy single-tenant) principal stays
    unconstrained in both modes."""
    if principal_tenant is None:
        return True
    if strict:
        return resource_tenant == principal_tenant   # untagged (None) or cross-tenant → denied
    return resource_tenant is None or resource_tenant == principal_tenant


def _same_tenant(principal: Principal, project, *, strict: bool = False) -> bool:
    rt = getattr(project, "tenant_id", None) if project is not None else None
    return _tenant_value_ok(principal.tenant, rt, strict=strict)


def _audit(request: Request, principal: Principal, action, entity_type, entity_id, **detail) -> None:
    """Record one provenance row for a state-changing action (A7a; ADR 0006)."""
    request.app.state.store.record_audit(
        actor=principal.sub, tenant=principal.tenant, action=action,
        entity_type=entity_type, entity_id=entity_id, detail=detail or None)


def _job_tenant_ok(principal: Principal, queue, job_id, *, strict: bool = False) -> bool:
    """A job's result is readable only within its tenant (A4b). Same fail-open/strict rule as projects."""
    jt = queue.job_tenant(job_id) if hasattr(queue, "job_tenant") else None
    return _tenant_value_ok(principal.tenant, jt, strict=strict)


def _job_access_ok(principal: Principal, queue, job_id, *, store) -> bool:
    """D2 authz: a job's status/result is readable only by someone who can reach the job's PROJECT — tenant
    alone is not enough (an out-of-scope same/no-tenant principal must not read another project's forecast).
    Tenant gate first, then: a project-scoped job → org-wide role or explicit project membership; a non-
    project job (e.g. an import) → org-wide role or the original submitter; a legacy job carrying neither →
    the tenant gate stands (back-compat)."""
    strict = getattr(store, "strict_tenant", False)
    if not _job_tenant_ok(principal, queue, job_id, strict=strict):
        return False
    if principal.role in _ORG_WIDE_ROLES:
        return True
    pid = queue.job_project(job_id) if hasattr(queue, "job_project") else None
    if pid:
        return str(pid) in principal.projects
    actor = queue.job_actor(job_id) if hasattr(queue, "job_actor") else None
    if actor:
        return principal.sub == actor
    return True                                   # legacy job (no project/actor recorded) → tenant gate only


def _check_project_access(principal: Principal, project_id, *, store) -> None:
    # `store` is REQUIRED (no default) so an omitted store can't silently bypass the tenant gate.
    # Tenant isolation FIRST (A4b): cross-tenant is refused even for an org-wide role.
    proj = store.projects.get(project_id) if store is not None else None
    if not _same_tenant(principal, proj, strict=getattr(store, "strict_tenant", False)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "project not in your tenant")
    if principal.role in _ORG_WIDE_ROLES or str(project_id) in principal.projects:
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, "project not in your scope")


def _require_approver(principal: Principal) -> None:
    if principal.role not in _APPROVER_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"role '{principal.role}' may not approve narratives")


# --------------------------------------------------------------------------- response/request models


class ProjectOut(BaseModel):
    id: str
    name: str
    status: str
    data_date: str

    @classmethod
    def of(cls, p):
        return cls(id=str(p.id), name=p.name, status=p.status, data_date=str(p.data_date))


class ActivityOut(BaseModel):
    source_code: str
    name: str
    duration_days: int


class JobHandle(BaseModel):
    job_id: str
    status_url: str


class JobState(BaseModel):
    status: str
    result_url: str | None = None


class ForecastIn(BaseModel):
    iterations: int = 1000
    seed: int = 0


class ScenarioIn(BaseModel):
    objective: str = "makespan"                       # legacy alias (kept for back-compat)
    objectives: list[str] = ["time", "cost"]
    compress: float = 0.0
    extra_capacity: int = 0
    seed: int = 0


class PromoteIn(BaseModel):
    option_index: int = 0


class BaselineIn(BaseModel):
    snapshot: dict = {}
    effective_date: dt.date | None = None


class ApproveBaselineIn(BaseModel):
    required: int = 2


class ImportIn(BaseModel):
    project_id: str | None = None
    source: str | None = None
    uri: str | None = None        # server-side path / object-store URI of the uploaded schedule file (A3)


class GenerateNarrativeIn(BaseModel):
    question: str = ""
    method: str = "AACE RP 29R-03 MIP 3.7"


class ProgressIn(BaseModel):
    source_system: str
    confidence: float
    candidate_activity: list[str]
    provenance_uri: str
    status_ts: dt.datetime
    est_pct: float | None = None
    measured_qty: float | None = None
    location: list | None = None
    implicated_guid: list | None = None
    correction: bool = False


class StatusPeriodIn(BaseModel):
    status_date: dt.date


class ActualRow(BaseModel):
    activity_code: str
    pct: float | None = None
    confidence: float = 1.0
    provenance_uri: str
    source_system: str = "manual"
    actual_duration_days: float | None = None
    correction: bool = False


class ActualsBulkIn(BaseModel):
    rows: list[ActualRow]
    status_ts: dt.datetime | None = None


# --------------------------------------------------------------------------- serialization helpers


def _serialize_health(report) -> dict:
    return {
        "passed": report.passed,
        "gao": report.gao,
        "checks": {
            name: {"value": c.value, "threshold": c.threshold, "passed": c.passed,
                   "offenders": [str(o) for o in c.offenders]}
            for name, c in report.checks.items()
        },
        "provenance": report.provenance,
    }


def _serialize_narrative(record) -> dict:
    res = record["result"]
    narr = res.narrative
    # Resolve each claim's citation to its verbatim evidence text so the UI can click-to-evidence.
    evidence_index = record.get("evidence")
    evidence = {}
    if evidence_index is not None:
        for c in narr.claims:
            chunk = evidence_index.resolve(c.citation_id)
            if chunk is not None:
                evidence[c.citation_id] = {"text": chunk.text, "value": c.value,
                                           "source_id": chunk.source_id, "timestamp": chunk.timestamp}
    return {
        "status": res.status,
        "approver": res.approver,
        "method": narr.method,
        "sections": [{"name": n, "prose": p} for n, p in narr.sections],
        "claims": [{"fact_key": c.fact_key, "value": c.value, "citation_id": c.citation_id}
                   for c in narr.claims],
        "validation": {"ok": res.validation.ok,
                       "failures": list(res.validation.failures),
                       "hallucination_rate": res.validation.hallucination_rate},
        "audit_trail": [{"seq": e.seq, "node": e.node, "detail": e.detail} for e in res.audit_trail],
        "evidence": evidence,
    }


def _finite(x):
    """JSON-safe: EVM ratios can be inf/nan at degenerate points (e.g. zero AC) — surface as null."""
    return x if isinstance(x, (int, float)) and math.isfinite(x) else None


def _project_calendar(project):
    """The governing calendar for periodizing the PV curve (A5). Project-level calendar if present,
    else the first activity's, else None (continuous)."""
    cals = getattr(project, "calendars", None)
    if cals:
        return cals[0]
    return project.activities[0].calendar if project.activities else None


def _planned_value_curve(project) -> list:
    """Planned-value S-curve in budgeted activity-days per WORKING-day period from the data date (A5):
    each activity's budget (= duration) earns linearly between its CPM early start and early finish,
    both measured in working days under the activity's calendar, so no credit accrues across non-working
    days. On a continuous calendar this is identical to a calendar-day curve."""
    result = cpm.compute(project)
    dd = project.data_date
    proj_cal = _project_calendar(project)
    finish_off = max(1, cpm.working_days_between(proj_cal, dd, result.project_finish))
    n = finish_off + 1
    # O(N + T): each activity earns linearly between its working-day ES/EF offsets — a slope "ramp" of height
    # budget/span over [es_off, es_off+span). Accumulate per-period slope deltas (one calendar walk per
    # activity, NOT per period), then prefix-sum to the curve — identical integer-t values to the direct
    # double sum, but O(N*T) calendar walks → O(N). (The load test found the old form at ~23s @ 1k activities;
    # CPM early starts are ≥ the data date, so es_off ≥ 0.)
    slope = [0.0] * (n + 1)
    for a in project.activities:
        es, ef = result.early[a.id]
        es_off = cpm.working_days_between(proj_cal, dd, es)
        span = max(1, cpm.working_days_between(proj_cal, es, ef))
        lo, hi = min(max(es_off, 0), n), min(es_off + span, n)
        if hi > lo:
            rate = a.duration_days / span
            slope[lo] += rate
            slope[hi] -= rate
    curve, pv, s = [], 0.0, 0.0
    for t in range(n):
        curve.append(pv)
        s += slope[t]
        pv += s
    return curve


def _serialize_cpm(project, *, visible=None) -> dict:
    # CPM is computed on the FULL network (correct float/critical math); `visible` only filters which
    # activity rows are RETURNED (A4c WBS-branch scoping) — the branch never recomputes in isolation.
    result = cpm.compute(project)
    activities = []
    for act in project.activities:
        if visible is not None and act.source_code not in visible:
            continue
        es, ef = result.early[act.id]
        ls, lf = result.late[act.id]
        activities.append({
            "id": str(act.id),
            "source_code": act.source_code,
            "name": act.name,
            "duration_days": act.duration_days,
            "early": [es.isoformat(), ef.isoformat()],
            "late": [ls.isoformat(), lf.isoformat()],
            "total_float": result.total_float[act.id],
            "free_float": result.free_float[act.id],
            "critical": act.id in result.critical,
        })
    return {
        "activities": activities,
        "project_finish": result.project_finish.isoformat(),
        "critical_paths": [[str(x) for x in path] for path in result.critical_paths],
        "provenance": result.provenance,
    }


# --------------------------------------------------------------------------- app factory


def _serialize_constraint(c):
    return None if c is None else {"type": c[0], "date": c[1].isoformat()}


def _serialize_diff(d) -> dict:
    return {
        "added_activities": d.added_activities, "removed_activities": d.removed_activities,
        "duration_changes": d.duration_changes,
        "constraint_changes": [{"code": c["code"], "baseline": _serialize_constraint(c["baseline"]),
                                "current": _serialize_constraint(c["current"])} for c in d.constraint_changes],
        "date_shifts": d.date_shifts, "logic_added": d.logic_added, "logic_removed": d.logic_removed,
        "logic_retyped": d.logic_retyped, "lag_changes": d.lag_changes, "provenance": d.provenance,
    }


def _project_or_404(store, project_id):
    proj = store.projects.get(project_id)
    if proj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    return proj


def _submit_job(request: Request, kind: str, payload: dict, idempotency_key) -> JobHandle:
    # Enqueue on the durable queue (ADR 0012); a worker processes it. The 202 + handle is the contract.
    jid = request.app.state.queue.submit(kind, payload, idempotency_key)
    telemetry.JOBS.labels(kind).inc()
    return JobHandle(job_id=jid, status_url=f"/jobs/{jid}")


def _default_executor(kind, payload):  # pragma: no cover - production wires a real engine/queue
    raise NotImplementedError("configure a real job executor (engine + queue) for the served app")


def create_app(*, store=None, executor=_default_executor, queue=None, verifier=None,
               jwt_secret="change-me", strict_tenant=False, cors_origins=None,  # nosec B105
               max_body_bytes=10 * 1024 * 1024, rate_limit_per_min=None, hsts=False,
               require_https=False) -> FastAPI:
    app = FastAPI(title="Scheduling Platform API", version="0.1.0")
    app.state.store = store if store is not None else InMemoryStore()
    # Tenant isolation posture (A4b S2): fail-open by default (single-tenant back-compat); strict
    # (fail-closed) denies a tenant'd principal any untagged/cross-tenant resource. Stored on the store so
    # every tenant check (`_check_project_access`, the list/portfolio filters) reads it uniformly.
    app.state.store.strict_tenant = strict_tenant
    app.state.executor = executor
    # The durable Redis queue is injected in production; offline/CI default is the inline queue (ADR 0012).
    app.state.queue = queue if queue is not None else jobqueue.InlineJobQueue(executor)
    # OIDC/JWKS verifier injected in production; the HS256 dev verifier keeps offline tests deterministic.
    if verifier is None and jwt_secret == "change-me":
        # Fail closed: never accept tokens signed with the well-known default secret. Use a random
        # per-process secret so a deployment that forgot to configure auth authenticates NOBODY
        # (rather than silently accepting forged "change-me" owner tokens).
        import secrets
        import warnings
        warnings.warn("no verifier/secret configured; using a random per-process secret — configure "
                      "OIDC (TL_OIDC_JWKS_URL) or TL_JWT_SECRET for a usable deployment", stacklevel=2)
        jwt_secret = secrets.token_urlsafe(32)
    app.state.verifier = verifier if verifier is not None else auth.make_hs256_verifier(jwt_secret)
    app.state.jwt_secret = jwt_secret

    # ---- telemetry (A7b): request metrics + Prometheus exposition --------------------
    @app.middleware("http")
    async def _telemetry_mw(request: Request, call_next):
        start = time.perf_counter()
        status_code = 500            # default so an UNHANDLED exception is still recorded as a 5xx
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            path = telemetry.route_template(request)              # route template, not the concrete id
            if path != "/metrics":                                # don't let scrapes pollute the stats
                telemetry.HTTP_REQUESTS.labels(request.method, path, str(status_code)).inc()
                telemetry.HTTP_LATENCY.labels(request.method, path).observe(time.perf_counter() - start)

    # ---- D2 application security: headers + body-size limit + rate limit -------------
    _PUBLIC_PATHS = {"/healthz", "/readyz", "/metrics"}
    _SEC_HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        # the API returns JSON, never HTML — lock down everything and forbid framing.
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    app.state.rate_buckets = {}                                   # {key: [window_id, count]} fixed-window

    def _rate_key(request: Request) -> str:
        # same bearer token == same principal; anonymous → client host. Cheap (no JWT verify needed here).
        tok = request.headers.get("Authorization", "")
        return tok if tok.startswith("Bearer ") else f"ip:{request.client.host if request.client else '?'}"

    @app.middleware("http")
    async def _security_mw(request: Request, call_next):
        public = request.url.path in _PUBLIC_PATHS
        if not public:
            # transport: refuse plaintext when TLS is required (proto from the ingress, else the URL scheme)
            if require_https:
                proto = request.headers.get("x-forwarded-proto", request.url.scheme)
                if proto != "https":
                    return _with_headers(JSONResponse({"detail": "HTTPS required"}, status_code=400))
            # body-size limit (fast path on Content-Length; oversized → 413 before the handler runs)
            cl = request.headers.get("content-length")
            if cl is not None and cl.isdigit() and int(cl) > max_body_bytes:
                resp = JSONResponse({"detail": "request body too large"},
                                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
                return _with_headers(resp)
            # fixed-window per-principal rate limit (opt-in; prod sets TL_RATE_LIMIT_PER_MIN)
            if rate_limit_per_min:
                window = int(time.monotonic() // 60)
                key = _rate_key(request)
                buckets = app.state.rate_buckets
                if len(buckets) > 4096:                          # bound memory: evict past-window keys
                    for k in [k for k, v in buckets.items() if v[0] != window]:
                        del buckets[k]
                slot = buckets.get(key)
                if slot is None or slot[0] != window:
                    slot = [window, 0]
                slot[1] += 1
                buckets[key] = slot
                if slot[1] > rate_limit_per_min:
                    retry = 60 - int(time.monotonic() % 60)
                    resp = JSONResponse({"detail": "rate limit exceeded"},
                                        status_code=status.HTTP_429_TOO_MANY_REQUESTS)
                    resp.headers["Retry-After"] = str(max(1, retry))
                    return _with_headers(resp)
        return _with_headers(await call_next(request))

    def _with_headers(resp: Response) -> Response:
        for k, v in _SEC_HEADERS.items():
            resp.headers.setdefault(k, v)
        if hsts:                                                  # only behind TLS (env TL_HSTS=1)
            resp.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        return resp

    @app.exception_handler(Exception)
    async def _unhandled_to_500(request: Request, exc: Exception):
        # an unhandled error becomes a generic 500 (no internals leaked, no stack trace). This handler binds
        # to the OUTERMOST ServerErrorMiddleware, so the response does NOT pass back through _security_mw —
        # the headers must be attached HERE directly.
        return _with_headers(JSONResponse({"detail": "internal server error"},
                                          status_code=status.HTTP_500_INTERNAL_SERVER_ERROR))

    # ---- CORS: closed by default (same-origin); an explicit allow-list when configured ----
    if cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(cors_origins), allow_credentials=True,
                           allow_methods=["*"], allow_headers=["*"])

    @app.get("/metrics")
    def metrics():
        payload, content_type = telemetry.metrics_payload()       # unauthenticated (scrapers)
        return Response(content=payload, media_type=content_type)

    # ---- liveness / readiness probes (A6; unauthenticated, for k8s/compose) ----------
    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz(request: Request):
        store = request.app.state.store
        ok = store.ready() if hasattr(store, "ready") else True
        if not ok:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "store not ready")
        return {"status": "ready"}

    # ---- audit trail (A7a; claims-grade provenance, tenant-scoped) -------------------
    @app.get("/audit")
    def get_audit(request: Request, principal: Principal = Depends(_get_principal),
                  entity_id: str | None = None, action: str | None = None):
        events = request.app.state.store.audit_query(entity_id=entity_id, action=action)
        # tenant-scope: a tenant sees only its own (or legacy-untagged) events.
        events = [e for e in events
                  if principal.tenant is None or e["tenant"] is None or e["tenant"] == principal.tenant]
        # D2: a non-org-wide principal sees only the events it is the actor of (no peeking at others' rows);
        # owner/exec retain the full tenant-scoped provenance view.
        if principal.role not in _ORG_WIDE_ROLES:
            events = [e for e in events if e.get("actor") == principal.sub]
        return events

    # ---- D3 tenant data lifecycle (export / right-to-erasure) ------------------------
    @app.get("/tenant/export")
    def export_tenant(request: Request, principal: Principal = Depends(_get_principal)):
        if principal.role not in _ORG_WIDE_ROLES:                # only an org-wide role exports tenant data
            raise HTTPException(status.HTTP_403_FORBIDDEN, "tenant export requires an owner/exec role")
        store = request.app.state.store
        bundle = store.export_tenant(principal.tenant)
        _audit(request, principal, "tenant.export", "tenant", str(principal.tenant))
        return bundle

    @app.post("/tenant/erasure")
    def erase_tenant(request: Request, principal: Principal = Depends(_get_principal),
                     body: dict = Body(default={})):
        if principal.role != "owner":                            # erasure is owner-only (destructive)
            raise HTTPException(status.HTTP_403_FORBIDDEN, "tenant erasure requires the owner role")
        if principal.tenant is None:                             # the legacy/null tenant cannot be bulk-erased
            raise HTTPException(status.HTTP_403_FORBIDDEN, "a no-tenant principal cannot bulk-erase data")
        if body.get("confirm_tenant") != principal.tenant:       # must echo the tenant id to confirm
            raise HTTPException(status.HTTP_409_CONFLICT, "confirm_tenant must match your tenant")
        store = request.app.state.store
        counts = store.purge_tenant(principal.tenant)
        # audit the erasure LAST so the record survives the purge (it is written after the tenant's rows go)
        _audit(request, principal, "tenant.erasure", "tenant", str(principal.tenant), counts=counts)
        return counts

    # ---- resource reads -------------------------------------------------------------
    @app.get("/projects", response_model=list[ProjectOut])
    def list_projects(request: Request, principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        strict = getattr(store, "strict_tenant", False)
        return [ProjectOut.of(p) for pid, p in store.projects.items()
                if (principal.role in _ORG_WIDE_ROLES or str(pid) in principal.projects)
                and _same_tenant(principal, p, strict=strict)]

    @app.get("/projects/{project_id}", response_model=ProjectOut)
    def get_project(project_id: uuid.UUID, request: Request,
                    principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return ProjectOut.of(proj)

    @app.get("/projects/{project_id}/activities", response_model=list[ActivityOut])
    def get_activities(project_id: uuid.UUID, request: Request,
                       principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        visible = _wbs_visible_codes(proj, principal)        # A4c: branch-scoped principals see a subset
        return [ActivityOut(source_code=a.source_code, name=a.name, duration_days=a.duration_days)
                for a in proj.activities if visible is None or a.source_code in visible]

    @app.get("/projects/{project_id}/export")
    def export_schedule_ep(project_id: uuid.UUID, request: Request, format: str = "pmxml",
                           principal: Principal = Depends(_get_principal)):
        # Export the project back to P6 XML / XER (ADR 0011 complement wedge). Read-only; the engine
        # stays the source of truth. Tenant-scoped + audited.
        import os
        import tempfile

        from . import importer
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        if format not in ("pmxml", "xml", "primavera", "xer"):
            raise HTTPException(422, f"unsupported export format: {format}")
        ext = "xer" if format == "xer" else "xml"
        media = "application/octet-stream" if format == "xer" else "application/xml"
        fd, path = tempfile.mkstemp(suffix=f".{ext}")
        os.close(fd)
        try:
            importer.export_schedule(proj, format, path)
            with open(path, "rb") as fh:
                data = fh.read()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        _audit(request, principal, "schedule.export", "project", project_id, format=format)
        return Response(content=data, media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.{ext}"'})

    @app.get("/projects/{project_id}/reports/{kind}")
    def download_report(project_id: uuid.UUID, kind: str, request: Request, format: str = "pdf",
                        weeks: int = 3, narrative_id: str | None = None,
                        principal: Principal = Depends(_get_principal)):
        """Surface the B2 report engine: render a report (dcma / lookahead / narrative) to PDF/DOCX/XLSX and
        stream it (tenant-scoped + audited). EVM/SRA reports need forecast inputs (follow-up)."""
        import os
        import tempfile

        from . import progress, reports
        store = request.app.state.store
        proj = _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=store)

        renderers = {"pdf": (reports.render_pdf, "application/pdf"),
                     "docx": (reports.render_docx,
                              "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                     "xlsx": (reports.render_xlsx,
                              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        if format not in renderers:
            raise HTTPException(422, f"unsupported report format: {format}")
        # the look-ahead status date is the current open status period if any, else the data date
        open_period = progress.current_period(store.progress, project_id)
        status_date = open_period.status_date if open_period is not None else proj.data_date

        if kind == "dcma":
            model = reports.build_dcma_report(proj, status_date=status_date)
        elif kind == "lookahead":
            model = reports.build_lookahead_report(proj, status_date=status_date, weeks=weeks)
        elif kind == "narrative":
            rec = store.narratives.get(narrative_id) if narrative_id else None
            if rec is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "narrative not found")
            _check_project_access(principal, rec["project_id"], store=store)
            model = reports.build_narrative_report(rec["result"])
        else:
            raise HTTPException(422, f"unknown report kind: {kind}")

        render, media = renderers[format]
        fd, path = tempfile.mkstemp(suffix=f".{format}")
        os.close(fd)
        try:
            render(model, path)
            with open(path, "rb") as fh:
                data = fh.read()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        _audit(request, principal, "report.download", "project", project_id, kind=kind, format=format)
        return Response(content=data, media_type=media,
                        headers={"Content-Disposition":
                                 f'attachment; filename="{proj.name}-{kind}.{format}"'})

    @app.get("/projects/{project_id}/health")
    def get_health(project_id: uuid.UUID, request: Request,
                   principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return _serialize_health(dcma.assess(proj))

    @app.get("/projects/{project_id}/cpm")
    def get_cpm(project_id: uuid.UUID, request: Request,
                principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return _serialize_cpm(proj, visible=_wbs_visible_codes(proj, principal))

    @app.get("/projects/{project_id}/relationships")
    def get_relationships(project_id: uuid.UUID, request: Request,
                          principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        visible = _wbs_visible_codes(proj, principal)        # A4c: only relationships fully inside the branch
        return [
            {"id": str(r.id), "predecessor": r.predecessor.source_code,
             "successor": r.successor.source_code, "type": r.type.value, "lag_days": r.lag_days}
            for r in proj.relationships
            if visible is None or (r.predecessor.source_code in visible and r.successor.source_code in visible)
        ]

    @app.get("/projects/{project_id}/metrics")
    def get_metrics(project_id: uuid.UUID, request: Request,
                    principal: Principal = Depends(_get_principal),
                    at: float | None = None, ac: float | None = None):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        pv_curve = _planned_value_curve(proj)
        pcts = progress.activity_pct(request.app.state.store.progress)
        ev = progress.earned_value(proj, pcts)             # physical-progress EV (= Σ %C × BAC)
        at_idx = max(0, min(int(at) if at is not None else len(pv_curve) - 1, len(pv_curve) - 1))
        actual_cost = ac if ac is not None else ev
        e = evm.evm(pv_curve, ev, actual_cost, at_idx)
        es = evm.earned_schedule(pv_curve, ev, float(at if at is not None else at_idx))
        return {
            "pv": _finite(e.pv), "ev": _finite(e.ev), "ac": _finite(e.ac), "bac": _finite(e.bac),
            "sv": _finite(e.sv), "cv": _finite(e.cv), "spi": _finite(e.spi), "cpi": _finite(e.cpi),
            "eac": _finite(e.eac), "es": _finite(es.es), "sv_t": _finite(es.sv_t),
            "spi_t": _finite(es.spi_t), "ieac_t": _finite(es.ieac_t),
            "provenance": {"engine": "scheduling_platform.evm",
                           "ev_source": "physical-progress" if pcts else "rules-of-credit"},
        }

    # ---- controls-deepening views (portfolio / flowline / compare) ------------------
    @app.get("/portfolio")
    def get_portfolio(request: Request, principal: Principal = Depends(_get_principal)):
        # A projection over immutable snapshots — never a live solver query (ADR 0002).
        snaps = request.app.state.store.portfolio_snapshots
        # Tenant isolation (A4b): same fail-open/strict rule as projects. Fail-open keeps legacy untagged
        # snapshots visible; strict (A4b S2) hides untagged + cross-tenant from a tenant'd principal.
        strict = getattr(request.app.state.store, "strict_tenant", False)
        snaps = [s for s in snaps if _tenant_value_ok(principal.tenant, s.get("tenant"), strict=strict)]
        if principal.role not in _ORG_WIDE_ROLES:
            snaps = [s for s in snaps if s["project_id"] in principal.projects]
        return {
            "project_count": len(snaps),
            "total_delay_exposure_wd": sum(s["delay_exposure_wd"] for s in snaps),
            "projects": snaps,
            "provenance": {"engine": "scheduling_platform.api", "source": "snapshot-projection"},
        }

    @app.get("/projects/{project_id}/flowline")
    def get_flowline(project_id: uuid.UUID, request: Request,
                     principal: Principal = Depends(_get_principal)):
        proj = _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        result = cpm.compute(proj)
        dd = proj.data_date
        locations = request.app.state.store.project_locations.get(project_id) or ["L1", "L2"]
        span = max(0, len(locations) - 1)               # location index travelled (0 → span); 0 if single zone
        visible = _wbs_visible_codes(proj, principal)    # A4c: /flowline is per-activity → branch-filtered
        flowlines = []
        for a in proj.activities:
            if visible is not None and a.source_code not in visible:
                continue
            es, ef = result.early[a.id]
            es_off, ef_off = float((es - dd).days), float((ef - dd).days)
            tspan = ef_off - es_off                      # working days the activity occupies on the chart
            # A zero-duration milestone occupies no time → it travels through no zones (flat), rather
            # than a phantom instant-vertical across every zone. The reported rate is derived from the
            # very same plotted span, so slope == production_rate holds for every line (review B1).
            end_loc = span if tspan > 0 else 0
            flowlines.append({
                "id": a.source_code, "name": a.name, "critical": a.id in result.critical,
                "production_rate": (end_loc / tspan) if tspan > 0 else 0.0,
                "points": [[es_off, 0], [ef_off, end_loc]],
            })
        return {"locations": locations, "flowlines": flowlines,
                "provenance": {"engine": "scheduling_platform.cpm", "source": "cpm-projection"}}

    @app.get("/projects/{project_id}/compare")
    def get_compare(project_id: uuid.UUID, request: Request,
                    principal: Principal = Depends(_get_principal), baseline: str | None = None):
        store = request.app.state.store
        proj = _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        try:
            bid = uuid.UUID(baseline) if baseline else None
        except ValueError:
            bid = None
        rec = store.compare_baselines.get(bid) if bid else None
        if rec is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "baseline not found")
        return _serialize_diff(cpm.diff(rec["project"], proj))   # baseline read-only (ADR 0001)

    # ---- job-handle endpoints (async, heavy) ----------------------------------------
    @app.post("/projects/{project_id}/forecasts", status_code=status.HTTP_202_ACCEPTED,
              response_model=JobHandle)
    def submit_forecast(project_id: uuid.UUID, request: Request, body: ForecastIn = Body(default=ForecastIn()),
                        principal: Principal = Depends(_get_principal),
                        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        handle = _submit_job(request, "forecast",
                             {"project_id": str(project_id), "tenant": principal.tenant, **body.model_dump()},
                             idempotency_key)
        _audit(request, principal, "forecast.submit", "project", project_id, job_id=handle.job_id)
        return handle

    @app.post("/projects/{project_id}/scenarios", status_code=status.HTTP_202_ACCEPTED,
              response_model=JobHandle)
    def submit_scenario(project_id: uuid.UUID, request: Request, body: ScenarioIn = Body(default=ScenarioIn()),
                        principal: Principal = Depends(_get_principal),
                        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        handle = _submit_job(request, "scenario",
                             {"project_id": str(project_id), "tenant": principal.tenant, **body.model_dump()},
                             idempotency_key)
        _audit(request, principal, "scenario.submit", "project", project_id, job_id=handle.job_id)
        return handle

    @app.post("/projects/{project_id}/scenarios/{job_id}/promote")
    def promote_scenario(project_id: uuid.UUID, job_id: str, request: Request,
                         body: PromoteIn = Body(default=PromoteIn()),
                         principal: Principal = Depends(_get_principal)):
        from . import scenarios as _scenarios
        store = request.app.state.store
        queue = request.app.state.queue
        _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=store)
        if queue.status(job_id) != jobqueue.SUCCEEDED or not _job_access_ok(principal, queue, job_id, store=store):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no scenario result for this job")
        result = queue.result(job_id)
        if not isinstance(result, dict) or result.get("artifact") != "scenario":
            raise HTTPException(status.HTTP_409_CONFLICT, "job is not a scenario; nothing to promote")
        try:
            forecast = _scenarios.promote_to_forecast(result, body.option_index, project_id=project_id)
        except IndexError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"no option at index {body.option_index}")
        fid = store.add_forecast(project_id, forecast)
        _audit(request, principal, "scenario.promote", "project", project_id,
               job_id=job_id, forecast_id=fid, option_index=body.option_index)
        return {"id": fid, **forecast}

    @app.post("/imports", status_code=status.HTTP_202_ACCEPTED, response_model=JobHandle)
    def submit_import(request: Request, body: ImportIn = Body(default=ImportIn()),
                      principal: Principal = Depends(_get_principal),
                      idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
        # Bind the imported project to the submitter's tenant (A4b) + carry the actor for import.complete audit.
        payload = {**body.model_dump(), "tenant": principal.tenant, "actor": principal.sub}
        handle = _submit_job(request, "import", payload, idempotency_key)
        _audit(request, principal, "import.submit", "job", handle.job_id, uri=body.uri)
        return handle

    @app.get("/jobs/{job_id}", response_model=JobState)
    def get_job(job_id: str, request: Request, principal: Principal = Depends(_get_principal)):
        queue = request.app.state.queue
        st = queue.status(job_id)
        if st is None or not _job_access_ok(principal, queue, job_id, store=request.app.state.store):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")   # 404 (don't reveal out-of-scope jobs)
        result_url = f"/jobs/{job_id}/result" if st == jobqueue.SUCCEEDED else None
        return JobState(status=st, result_url=result_url)

    @app.get("/jobs/{job_id}/result")
    def get_job_result(job_id: str, request: Request, principal: Principal = Depends(_get_principal)):
        queue = request.app.state.queue
        if queue.status(job_id) != jobqueue.SUCCEEDED or not _job_access_ok(principal, queue, job_id, store=request.app.state.store):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no result for this job")
        return queue.result(job_id)

    # ---- B4 governed baseline lifecycle (ADR 0001) ----------------------------------
    def _serialize_baseline(bl):
        eff = bl.get("effective_date")
        return {"id": str(bl["id"]), "project_id": str(bl["project_id"]), "status": bl["status"],
                "approvals": list(bl.get("approvals", [])),
                "effective_date": eff.isoformat() if isinstance(eff, dt.date) else eff,
                "snapshot": bl.get("snapshot", {})}

    @app.post("/projects/{project_id}/baselines", status_code=status.HTTP_201_CREATED)
    def create_baseline(project_id: uuid.UUID, body: BaselineIn, request: Request,
                        principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=store)
        bid = store.add_baseline(project_id, status="draft", snapshot=body.snapshot,
                                 effective_date=body.effective_date)
        _audit(request, principal, "baseline.create", "project", project_id, baseline_id=str(bid))
        return _serialize_baseline(store.baselines[bid])

    @app.get("/projects/{project_id}/baselines")
    def list_baselines(project_id: uuid.UUID, request: Request, as_of: dt.date | None = None,
                       principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=store)
        mine = [bl for bl in store.baselines.values() if bl["project_id"] == project_id]
        if as_of is not None:
            # the as-of snapshot: the latest APPROVED baseline effective on or before `as_of`
            eligible = [bl for bl in mine if bl["status"] == "approved"
                        and bl.get("effective_date") and bl["effective_date"] <= as_of]
            if not eligible:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"no approved baseline effective as-of {as_of}")
            return _serialize_baseline(max(eligible, key=lambda b: b["effective_date"]))
        return [_serialize_baseline(bl) for bl in sorted(mine, key=lambda b: b["created_at"], reverse=True)]

    @app.post("/baselines/{baseline_id}/approvals", status_code=status.HTTP_202_ACCEPTED)
    def approve_baseline_ep(baseline_id: uuid.UUID, request: Request,
                            body: ApproveBaselineIn = Body(default=ApproveBaselineIn()),
                            principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        bl = store.baselines.get(baseline_id)
        if bl is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "baseline not found")
        _check_project_access(principal, bl["project_id"], store=store)
        _require_approver(principal)
        project = _project_or_404(store, bl["project_id"])
        # Re-baselining is a MULTI-approval action (ADR 0001): a client cannot weaken it below the
        # governed floor of 2 distinct approvers — they may ask for MORE, never fewer.
        required = max(body.required, GOVERNED_MIN_APPROVALS)
        try:
            rec, finalized = store.approve_baseline(baseline_id, approver=principal.sub, project=project,
                                                    required=required)
        except reforecast.ReBaselineRequiresApproval as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc))   # already approved → immutable
        _audit(request, principal, "baseline.approve", "baseline", baseline_id,
               project_id=str(bl["project_id"]), approvals=len(rec["approvals"]), finalized=finalized)
        if finalized:
            _audit(request, principal, "baseline.approved", "baseline", baseline_id,
                   project_id=str(bl["project_id"]))
        return _serialize_baseline(rec)

    # ---- baseline immutability (ADR 0001) -------------------------------------------
    @app.patch("/versions/{version_id}")
    def patch_version(version_id: uuid.UUID, request: Request, body: dict = Body(default={}),
                      principal: Principal = Depends(_get_principal)):
        bl = request.app.state.store.baselines.get(version_id)
        if bl is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "version not found")
        _check_project_access(principal, bl["project_id"], store=request.app.state.store)
        if bl["status"] == "approved":
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "approved baseline is immutable; re-baselining is an explicit, "
                                "logged, multi-approval action (ADR 0001)")
        bl["snapshot"] = body.get("snapshot", bl["snapshot"])
        _audit(request, principal, "baseline.patch", "baseline", version_id, project_id=str(bl["project_id"]))
        return {"id": str(version_id), "status": bl["status"]}

    # ---- narratives + HITL approve (ADR 0005/0009) ----------------------------------
    @app.get("/projects/{project_id}/narratives")
    def list_narratives(project_id: uuid.UUID, request: Request,
                        principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return [{"id": nid, **_serialize_narrative(rec)}
                for nid, rec in request.app.state.store.narratives.items()
                if rec["project_id"] == project_id]

    @app.get("/narratives/{narrative_id}")
    def get_narrative(narrative_id: str, request: Request,
                      principal: Principal = Depends(_get_principal)):
        rec = request.app.state.store.narratives.get(narrative_id)
        if rec is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "narrative not found")
        _check_project_access(principal, rec["project_id"], store=request.app.state.store)
        return _serialize_narrative(rec)

    @app.post("/narratives/{narrative_id}/approve")
    def approve_narrative(narrative_id: str, request: Request, body: dict = Body(default={}),
                          principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        rec = store.narratives.get(narrative_id)
        if rec is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "narrative not found")
        _check_project_access(principal, rec["project_id"], store=request.app.state.store)
        _require_approver(principal)
        if rec["result"].status == "rejected":
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "a rejected/unvalidated narrative can never be finalized (ADR 0005)")
        final = narrative.approve(rec["result"], approver=principal.sub)
        store.narratives[narrative_id] = {**rec, "result": final}
        _audit(request, principal, "narrative.approve", "narrative", narrative_id, status=final.status)
        return {"id": narrative_id, "status": final.status, "approver": final.approver}

    # ---- progress ingestion (manual + capture; HITL review) -------------------------
    @app.post("/projects/{project_id}/progress", status_code=status.HTTP_202_ACCEPTED)
    def submit_progress(project_id: uuid.UUID, body: ProgressIn, request: Request,
                        principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        prog = request.app.state.store.progress
        # Respect the B1 status-period cadence: once a project adopts periods, progress may only be
        # ingested into an OPEN period — so a CLOSED period genuinely seals the evidence store (ADR 0001).
        # Projects that never use periods are unaffected (back-compat with M5/capture ingestion).
        if progress.uses_periods(prog, project_id) and progress.current_period(prog, project_id) is None:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "no open status period — open one before submitting progress")
        obs = progress.ingest(
            prog, project_id=project_id, status_ts=body.status_ts,
            source_system=body.source_system, confidence=body.confidence, provenance_uri=body.provenance_uri,
            candidate_activity=body.candidate_activity, est_pct=body.est_pct, measured_qty=body.measured_qty,
            location=body.location, implicated_guid=body.implicated_guid, correction=body.correction,
        )
        request.app.state.store.persist_progress(project_id)   # Track B.1: flush the durable snapshot
        _audit(request, principal, "progress.submit", "project", project_id,
               observation_id=obs.id, review_state=obs.review_state)
        return {"id": obs.id, "review_state": obs.review_state, "confidence": obs.confidence}

    @app.get("/projects/{project_id}/progress/timeline")
    def progress_timeline(project_id: uuid.UUID, request: Request,
                          principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return [{"activity_code": e.activity_code, "status_date": e.status_date.isoformat(),
                 "pct_complete": e.pct_complete, "source": e.source}
                for e in progress.timeline(request.app.state.store.progress, project_id)]

    @app.get("/projects/{project_id}/progress/review")
    def progress_review(project_id: uuid.UUID, request: Request,
                        principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return [{"id": o.id, "confidence": o.confidence, "candidate_activity": o.candidate_activity,
                 "est_pct": o.est_pct, "provenance_uri": o.provenance_uri, "review_state": o.review_state}
                for o in progress.review_queue(request.app.state.store.progress, project_id)]

    @app.post("/progress/{obs_id}/approve")
    def approve_progress(obs_id: str, request: Request, body: dict = Body(default={}),
                         principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        obs = store.progress.observations.get(obs_id)
        if obs is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "observation not found")
        _check_project_access(principal, obs.project_id, store=request.app.state.store)
        _require_approver(principal)
        try:
            ae = progress.approve(store.progress, obs_id, approver=principal.sub)
        except progress.InvalidReviewTransition as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
        store.persist_progress(obs.project_id)                # Track B.1: flush the durable snapshot
        _audit(request, principal, "progress.approve", "observation", obs_id,
               activity_code=ae.activity_code, pct_complete=float(ae.pct_complete))
        return {"activity_code": ae.activity_code, "pct_complete": ae.pct_complete,
                "status_date": ae.status_date.isoformat()}

    # ---- B1 status-update cycle: open -> bulk actuals -> review -> immutable close ----
    def _serialize_period(p):
        return {"id": p.id, "project_id": str(p.project_id), "status_date": p.status_date.isoformat(),
                "state": p.state, "sequence": p.sequence, "opened_by": p.opened_by,
                "closed_by": p.closed_by,
                "closed_at": p.closed_at.isoformat() if p.closed_at else None}

    @app.post("/projects/{project_id}/status-periods", status_code=status.HTTP_201_CREATED)
    def open_status_period(project_id: uuid.UUID, body: StatusPeriodIn, request: Request,
                           principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        try:
            period = progress.open_period(request.app.state.store.progress, project_id=project_id,
                                          status_date=body.status_date, by=principal.sub)
        except progress.PeriodError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
        request.app.state.store.persist_progress(project_id)   # Track B.1: flush the durable snapshot
        _audit(request, principal, "status_period.open", "project", project_id,
               period_id=period.id, status_date=body.status_date.isoformat())
        return _serialize_period(period)

    @app.get("/projects/{project_id}/status-periods")
    def list_status_periods(project_id: uuid.UUID, request: Request,
                            principal: Principal = Depends(_get_principal)):
        _project_or_404(request.app.state.store, project_id)
        _check_project_access(principal, project_id, store=request.app.state.store)
        return [_serialize_period(p)
                for p in progress.period_history(request.app.state.store.progress, project_id)]

    @app.post("/projects/{project_id}/status-periods/{period_id}/actuals",
              status_code=status.HTTP_202_ACCEPTED)
    def enter_period_actuals(project_id: uuid.UUID, period_id: str, body: ActualsBulkIn, request: Request,
                             principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        _project_or_404(store, project_id)
        _check_project_access(principal, project_id, store=store)
        current = progress.current_period(store.progress, project_id)
        if current is None or current.id != period_id:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "no matching open status period (it may be closed or never opened)")
        ts = body.status_ts or dt.datetime.combine(current.status_date, dt.time(9, 0))
        try:
            obs = progress.enter_actuals(store.progress, project_id=project_id, status_ts=ts,
                                         rows=[r.model_dump() for r in body.rows], by=principal.sub)
        except progress.PeriodError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
        store.persist_progress(project_id)                    # Track B.1: flush the durable snapshot
        accepted = sum(1 for o in obs if o.review_state == "accepted")
        review = sum(1 for o in obs if o.review_state == "pending_review")
        _audit(request, principal, "actuals.enter", "project", project_id,
               period_id=period_id, accepted=accepted, queued_for_review=review)
        return {"period_id": period_id, "entered": len(obs), "accepted": accepted,
                "queued_for_review": review,
                "observations": [{"id": o.id, "review_state": o.review_state} for o in obs]}

    @app.post("/status-periods/{period_id}/close")
    def close_status_period(period_id: str, request: Request, body: dict = Body(default={}),
                            principal: Principal = Depends(_get_principal)):
        store = request.app.state.store
        period = next((p for p in store.progress.periods if p.id == period_id), None)
        if period is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "status period not found")
        _check_project_access(principal, period.project_id, store=store)
        _require_approver(principal)
        try:
            closed = progress.close_period(store.progress, period_id, by=principal.sub,
                                           at=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
        except progress.PeriodError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
        store.persist_progress(period.project_id)             # Track B.1: flush the durable snapshot
        _audit(request, principal, "status_period.close", "project", period.project_id,
               period_id=period_id)
        return _serialize_period(closed)

    return app


def _app_from_env() -> FastAPI:
    """Build the served app from env (fail-closed auth): OIDC against an IdP JWKS when configured, else
    an HS256 verifier from TL_JWT_SECRET, else a random-secret dev app that authenticates no one until
    configured. `uvicorn scheduling_platform.api:app` (production sets TL_OIDC_JWKS_URL + issuer/audience)."""
    import os

    strict = os.environ.get("TL_STRICT_TENANT", "").lower() in ("1", "true", "yes")
    # D2 hardening, env-wired: CORS allow-list, body-size cap, per-principal rate limit, HSTS (TLS).
    origins = [o.strip() for o in os.environ.get("TL_CORS_ORIGINS", "").split(",") if o.strip()]
    rl = os.environ.get("TL_RATE_LIMIT_PER_MIN")
    sec = {"cors_origins": origins or None,
           "rate_limit_per_min": int(rl) if rl and rl.isdigit() else None,
           "hsts": os.environ.get("TL_HSTS", "").lower() in ("1", "true", "yes"),
           "require_https": os.environ.get("TL_REQUIRE_HTTPS", "").lower() in ("1", "true", "yes")}
    mb = os.environ.get("TL_MAX_BODY_BYTES")
    if mb and mb.isdigit():
        sec["max_body_bytes"] = int(mb)
    jwks_url = os.environ.get("TL_OIDC_JWKS_URL")
    if jwks_url:
        verifier = auth.make_oidc_verifier(jwks=jwks_url, issuer=os.environ.get("TL_OIDC_ISSUER"),
                                           audience=os.environ.get("TL_OIDC_AUDIENCE"))
        return create_app(verifier=verifier, strict_tenant=strict, **sec)
    secret = os.environ.get("TL_JWT_SECRET")
    if secret:
        return create_app(jwt_secret=secret, strict_tenant=strict, **sec)
    return create_app(strict_tenant=strict, **sec)   # random-secret dev fallback (warns; accepts no token)


# Module-level app for `uvicorn scheduling_platform.api:app` (production wires store + executor + OIDC).
app = _app_from_env()
