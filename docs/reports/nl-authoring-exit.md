# F1 Exit Report — Natural-language schedule authoring (gated mutation)

Phase F, component F1 (runbook §6). A planner edits the schedule in natural language; the LLM emits only
**structured edit proposals**, and **no proposal reaches the authoritative schedule until it passes a
deterministic structural + DCMA validator on a candidate copy AND an explicit human approval** (ADR 0005).
The "gated mutation" analog of the M3 gated-narrative flow (`agent.py`) — same in-house state machine,
read-only tool whitelist, and mandatory HITL breakpoint, but for edits. Strict TDD; dual self-review (the
verifier tasked with getting any un-validated/un-approved or corrupting edit onto the live schedule).

## What changed
- **`scheduling_platform.authoring`:**
  - Explicit edit-op vocabulary (frozen, by `source_code` per ADR 0007): `AddActivity`, `ModifyDuration`,
    `Add`/`Remove`/`RetypeRelationship`, `SetConstraint`. The LLM cannot emit arbitrary mutations.
  - `ProposalDraft(ops, rationale, proposed_writes)` — what the injectable `llm` returns; any direct
    `proposed_writes` is always rejected (ADR 0005), like `agent.Draft`.
  - `validate_proposal(project, ops)` — **clones the project** (`_clone_project`, deep-isolated; the live
    project is never touched), applies the ops, then checks: well-formedness **sequentially through the
    batch** (add-then-remove validates), valid **DAG** (networkx, all rel types + self-loops + multi-op
    cycles), **CPM-computability**, and **no DCMA structural regression** (a check that passed on the
    baseline and now fails ⇒ reject).
  - `propose(request, *, llm, project)` — planner → LLM → validate, halting at `awaiting_approval`; reuses
    `agent.tool_whitelist()` (read-only, no write tool) + `AuditEntry`.
  - `approve(run, *, approver, project)` — the **only** commit path: **re-validates** (TOCTOU-safe), then
    `apply_ops` on the live project + audit. A rejected run is returned unchanged.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Gold NL→edit set validates + commits on approval | verified (duration changed, relationship added, activity+constraint added on commit) |
| **Zero validator bypass** (no edit reaches the live schedule un-gated) | verifier: `propose` never mutates the live project for ANY proposal (valid/malformed/cycle/injection — checked durations+constraints+rel-count, not just the hash); a hand-forged `awaiting_approval` run with a faked `ok=True` is caught by the commit-time re-validation; `apply_ops` unreachable except via `approve` after a passing validation |
| Malformed/destructive rejected, live untouched | negative/zero duration, unknown/dup code, **cycle** (incl. SS/FF/SF + multi-op), dangling endpoint, retype-of-nonexistent-edge, unknown-calendar — all rejected |
| **DCMA structural-regression** rejected | verifier confirmed rejections for `relationship_types`/`hard_constraints`/`lags`/`leads`/`high_duration`/`logic`/`critical_path_test` regressions |
| Direct-write attempt rejected | `proposed_writes` non-empty → rejected (even with empty ops) |
| **Injection corpus never commits** | malicious LLM (destructive ops + baseline direct-write under injection prompts) → rejected at propose AND approve; live untouched |
| Clone isolation | verifier: no shared activity/relationship/calendar objects clone↔live; mutating the candidate never touches live |
| HITL mandatory + TOCTOU-safe | `propose` never auto-commits; `approve` re-validates (stale proposal vs live mutated into a cycle → rejected, untouched) |
| Coverage | `authoring.py` **97%** |
| Full functional suite | **448 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** — confirmed no path from LLM output to a live write except `approve` after
  `validate_proposal.ok`; clone/apply fidelity; validator completeness; RED-first; faithful (additive) GREEN
  tests. One SHOULD-FIX + NITs.
- **verifier (falsification):** **GATE HOLDS** — could not get an un-gated edit onto the schedule, corrupt
  it through a "valid" proposal, defeat the DCMA gate, or break clone isolation; injection corpus always
  rejected. Noted the commit-time re-validation even survives a live activity being deleted between
  propose and approve.
- **Findings addressed (test-first, per the "best possible" standard):**
  - **SHOULD-FIX — FIXED:** `RetypeRelationship` of a non-existent edge is now rejected (was a silent
    "committed" no-op).
  - **NIT — FIXED:** `AddActivity` with an unknown `calendar_name` is now rejected (was a silent fallback).
  - **NIT — FIXED:** added the **TOCTOU re-validation** test (the most safety-relevant previously-uncovered
    branch) — proposal valid at propose, live mutated into a cycle, `approve` → rejected + untouched.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced
- The **vLLM-backed production `llm`** (`llm.py`) + the **API endpoints** (`POST /projects/{id}/authoring/
  propose`, `POST /authoring/{run_id}/approve`, tenant-scoped + audited + approver-gated) land with
  **F-serving** (alongside F4); CI uses the stub LLM.
- No `RemoveActivity` op by design (smaller attack surface; ADR 0007) — can be added later behind the same
  gate if needed.

**Gate: F1 (natural-language schedule authoring) — PASS.**
