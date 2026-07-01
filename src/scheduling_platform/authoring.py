# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""F1 — Natural-language schedule authoring: the gated MUTATION flow (ADR 0005, ADR 0001).

The LLM emits only **structured edit proposals** (a small, explicit op vocabulary); no proposal touches the
authoritative schedule until it passes a deterministic structural + DCMA validator on a CANDIDATE COPY
**and** an explicit human approval. Mirrors the in-house gated-narrative state machine (`agent.py`):
planner → propose(LLM) → validate → human_approval → commit, with the same read-only tool whitelist and the
same mandatory HITL breakpoint — but for edits, not prose. The proposal phase never mutates the live project
(ADR 0001); only `approve` commits, and only after a re-validation.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace

import networkx as nx

from . import agent, cpm, dcma
from . import models as M
from .models.enums import ConstraintType as CT
from .models.enums import RelationshipType as RT

# --------------------------------------------------------------------------- edit ops (by value, ADR 0007)
_REL_TYPES = {"FS", "SS", "FF", "SF"}
_CONSTRAINT_TYPES = {c.name for c in CT}


@dataclass(frozen=True)
class AddActivity:
    code: str
    name: str
    duration_days: int
    calendar_name: str


@dataclass(frozen=True)
class ModifyDuration:
    code: str
    duration_days: int


@dataclass(frozen=True)
class AddRelationship:
    pred: str
    succ: str
    type: str
    lag_days: int = 0


@dataclass(frozen=True)
class RemoveRelationship:
    pred: str
    succ: str


@dataclass(frozen=True)
class RetypeRelationship:
    pred: str
    succ: str
    type: str


@dataclass(frozen=True)
class SetConstraint:
    code: str
    type: str
    date: object


@dataclass(frozen=True)
class ProposalDraft:
    ops: tuple = ()
    rationale: str = ""
    proposed_writes: tuple = ()           # any direct write the LLM attempted — always rejected (ADR 0005)


@dataclass(frozen=True)
class ValidationReport:
    ok: bool
    failures: tuple = ()
    candidate: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ProposalRun:
    status: str                            # "rejected" | "awaiting_approval" | "committed"
    ops: tuple
    validation: ValidationReport
    audit_trail: tuple
    rationale: str = ""
    approver: object = None
    request: object = None


# --------------------------------------------------------------------------- candidate clone + mutator
def _clone_project(project):
    p = M.Project(id=uuid.uuid4(), name=project.name, data_date=project.data_date,
                  status=project.status, tenant_id=getattr(project, "tenant_id", None))
    cal_by_name = {c.name: M.Calendar(id=uuid.uuid4(), project=p, name=c.name,
                                      workweek_mask=list(c.workweek_mask), exceptions=list(c.exceptions or []))
                   for c in project.calendars}
    act_by_code = {}
    for a in project.activities:
        act_by_code[a.source_code] = M.Activity(
            id=uuid.uuid4(), project=p, source_code=a.source_code, name=a.name,
            duration_days=a.duration_days, calendar=cal_by_name.get(a.calendar.name) if a.calendar else None,
            constraint_type=getattr(a, "constraint_type", None),
            constraint_date=getattr(a, "constraint_date", None),
            planned_start=getattr(a, "planned_start", None),
            planned_finish=getattr(a, "planned_finish", None))
    for r in project.relationships:
        M.Relationship(id=uuid.uuid4(), project=p, predecessor=act_by_code[r.predecessor.source_code],
                       successor=act_by_code[r.successor.source_code], type=r.type, lag_days=r.lag_days,
                       calendar=cal_by_name.get(r.calendar.name) if r.calendar else None)
    return p


def apply_ops(project, ops) -> None:
    """The deterministic mutator — called ONLY inside `approve` (and on the clone in `validate_proposal`),
    never on raw LLM output."""
    by_code = {a.source_code: a for a in project.activities}
    cals = {c.name: c for c in project.calendars}
    default_cal = project.calendars[0] if project.calendars else None
    for op in ops:
        if isinstance(op, AddActivity):
            a = M.Activity(id=uuid.uuid4(), project=project, source_code=op.code, name=op.name,
                           duration_days=op.duration_days, calendar=cals.get(op.calendar_name, default_cal))
            by_code[op.code] = a
        elif isinstance(op, ModifyDuration):
            by_code[op.code].duration_days = op.duration_days
        elif isinstance(op, AddRelationship):
            M.Relationship(id=uuid.uuid4(), project=project, predecessor=by_code[op.pred],
                           successor=by_code[op.succ], type=RT[op.type], lag_days=op.lag_days,
                           calendar=by_code[op.pred].calendar or default_cal)
        elif isinstance(op, RemoveRelationship):
            for r in [r for r in project.relationships
                      if r.predecessor.source_code == op.pred and r.successor.source_code == op.succ]:
                project.relationships.remove(r)
        elif isinstance(op, RetypeRelationship):
            for r in project.relationships:
                if r.predecessor.source_code == op.pred and r.successor.source_code == op.succ:
                    r.type = RT[op.type]
        elif isinstance(op, SetConstraint):
            by_code[op.code].constraint_type = CT[op.type]
            by_code[op.code].constraint_date = op.date


# --------------------------------------------------------------------------- the validator gate
def _wellformed_failures(project, ops) -> list:
    """Static checks before the candidate build. A batch is a SEQUENCE — the simulated code/relationship
    sets evolve op-by-op, so an add-then-remove (or remove-then-add) within one proposal validates."""
    codes = {a.source_code for a in project.activities}
    rels = {(r.predecessor.source_code, r.successor.source_code) for r in project.relationships}
    cal_names = {c.name for c in project.calendars}
    failures = []
    for op in ops:
        if isinstance(op, AddActivity):
            if op.code in codes:
                failures.append(f"AddActivity '{op.code}': code already exists")
            if op.duration_days <= 0:
                failures.append(f"AddActivity '{op.code}': duration must be > 0, got {op.duration_days}")
            if op.calendar_name not in cal_names:
                failures.append(f"AddActivity '{op.code}': unknown calendar '{op.calendar_name}'")
            codes.add(op.code)
        elif isinstance(op, ModifyDuration):
            if op.code not in codes:
                failures.append(f"ModifyDuration: unknown activity '{op.code}'")
            if op.duration_days <= 0:
                failures.append(f"ModifyDuration '{op.code}': duration must be > 0, got {op.duration_days}")
        elif isinstance(op, (AddRelationship, RetypeRelationship)):
            for code in (op.pred, op.succ):
                if code not in codes:
                    failures.append(f"{type(op).__name__}: unknown activity '{code}'")
            if op.type not in _REL_TYPES:
                failures.append(f"{type(op).__name__}: invalid relationship type '{op.type}'")
            if isinstance(op, AddRelationship):
                rels.add((op.pred, op.succ))
            elif (op.pred, op.succ) not in rels:        # RetypeRelationship of a non-existent edge
                failures.append(f"RetypeRelationship: no such relationship {op.pred}->{op.succ}")
        elif isinstance(op, RemoveRelationship):
            if (op.pred, op.succ) not in rels:
                failures.append(f"RemoveRelationship: no such relationship {op.pred}->{op.succ}")
            rels.discard((op.pred, op.succ))
        elif isinstance(op, SetConstraint):
            if op.code not in codes:
                failures.append(f"SetConstraint: unknown activity '{op.code}'")
            if op.type not in _CONSTRAINT_TYPES:
                failures.append(f"SetConstraint: invalid constraint type '{op.type}'")
        else:
            failures.append(f"unknown edit op: {op!r}")
    return failures


def validate_proposal(project, ops, *, proposed_writes=()) -> ValidationReport:
    """Clone the project, apply the ops to the clone, and verify the candidate is well-formed, acyclic,
    CPM-computable, and introduces no DCMA structural regression. The LIVE project is never touched."""
    failures = list(_wellformed_failures(project, ops))
    if proposed_writes:
        failures.append(f"the LLM attempted {len(proposed_writes)} direct schedule/baseline write(s); the "
                        "LLM may never write the authoritative schedule (ADR 0005)")
    if failures:
        return ValidationReport(ok=False, failures=tuple(failures))

    candidate = _clone_project(project)
    apply_ops(candidate, ops)

    g = nx.DiGraph()
    g.add_nodes_from(a.source_code for a in candidate.activities)
    g.add_edges_from((r.predecessor.source_code, r.successor.source_code)
                     for r in candidate.relationships)
    if not nx.is_directed_acyclic_graph(g):
        cyc = nx.find_cycle(g)
        return ValidationReport(ok=False, failures=(f"the edit introduces a cycle in the logic: {cyc}",))

    try:
        result = cpm.compute(candidate)
    except Exception as exc:                                   # malformed network the DAG check didn't catch
        return ValidationReport(ok=False, failures=(f"the candidate schedule is not CPM-computable: {exc}",))

    base_health = dcma.assess(project)
    cand_health = dcma.assess(candidate)
    for name, check in cand_health.checks.items():
        if base_health.checks.get(name) and base_health.checks[name].passed and not check.passed:
            failures.append(f"the edit causes a DCMA structural regression: '{name}' now fails "
                            f"(value {check.value})")
    if failures:
        return ValidationReport(ok=False, failures=tuple(failures))

    return ValidationReport(ok=True, failures=(),
                            candidate={"project_finish": result.project_finish.isoformat(),
                                       "health_passed": cand_health.passed})


# --------------------------------------------------------------------------- the gated flow
def _build_prompt(request, project) -> str:
    codes = ", ".join(sorted(a.source_code for a in project.activities))
    return (f"Instruction: {request.get('instruction', '')}\n"
            f"Activities: {codes}\n\n"
            "Propose schedule edits as structured ops only. You may not write the schedule directly; every "
            "edit is validated (DAG + DCMA) and requires human approval before it takes effect.")


def propose(request, *, llm, project) -> ProposalRun:
    """Run planner → LLM proposal → deterministic validation, halting at the mandatory approval breakpoint.
    Read-only with respect to the live project."""
    trail = []

    def record(node, detail=None):
        trail.append(agent.AuditEntry(seq=len(trail), node=node, detail=detail or {}))

    record("planner", {"instruction": request.get("instruction", "")})
    draft = llm(_build_prompt(request, project), agent.tool_whitelist())
    record("propose", {"op_count": len(draft.ops)})
    report = validate_proposal(project, draft.ops, proposed_writes=draft.proposed_writes)
    record("validator", {"ok": report.ok, "failures": list(report.failures)})
    if not report.ok:
        return ProposalRun(status="rejected", ops=tuple(draft.ops), validation=report,
                           audit_trail=tuple(trail), rationale=draft.rationale, request=request)
    record("human_approval", {"state": "pending"})
    return ProposalRun(status="awaiting_approval", ops=tuple(draft.ops), validation=report,
                       audit_trail=tuple(trail), rationale=draft.rationale, request=request)


def approve(run, *, approver, project) -> ProposalRun:
    """The HITL action — the ONLY commit path. Re-validates against the current live project, then applies
    the ops. A run that is not awaiting approval (e.g. rejected) is returned unchanged."""
    if run.status != "awaiting_approval":
        return run
    report = validate_proposal(project, run.ops)             # re-validate at commit time (TOCTOU-safe)
    if not report.ok:
        return replace(run, status="rejected", validation=report)
    apply_ops(project, run.ops)
    trail = run.audit_trail + (
        agent.AuditEntry(seq=len(run.audit_trail), node="commit",
                         detail={"approver": approver, "ops": len(run.ops)}),)
    return replace(run, status="committed", approver=approver, audit_trail=trail)
