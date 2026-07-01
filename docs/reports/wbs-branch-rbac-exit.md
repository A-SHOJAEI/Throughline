# Hardening Exit Report — A4c WBS-branch RBAC

Hardening pass (pre-V/D), sub-component 3. Closes the deferred A4c authz item (`BLOCKERS.md`): a principal
**scoped to a WBS branch** reads only that branch's activities (subtree-inclusive). Tenant isolation (A4b)
is the outer ring; WBS-branch scoping is the finer-grained per-activity read filter, applied after tenant +
project access. Strict TDD; dual self-review (the verifier tasked with an out-of-branch leak).

## What changed
- **`Principal.wbs_scope`** — a `frozenset` of WBS codes from the JWT claim `wbs_scope`; empty → unrestricted.
  `_get_principal` coerces a scalar (string) claim to a single code (no per-character explosion).
- **`_wbs_visible_codes(project, principal)`** — `None` when unscoped; else walks the WBS `parent_id` tree
  to the **subtree** of each scoped code (scoped node + all descendants; revisit-guarded so cycles/orphans
  terminate) → the visible activity `source_code` set. Unassigned activities excluded; unknown scope →
  empty (**fail-closed**). Per-project (`project.wbs_nodes`/`activities`) — no cross-project bleed.
- **Filtered per-activity reads** (after `_check_project_access`): `/activities`, `/cpm`
  (`_serialize_cpm(visible=)` — CPM computed whole-network so float/critical stay correct; only rows
  filtered), `/relationships` (both endpoints in scope), and **`/flowline`** (added in review — it is
  per-activity too).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Branch scope sees only its subtree | verifier ran **27 probes** (multi-root, 4-deep, leaf vs interior, multi-code): interior `1.1.1` → {itself + descendant} only; no sibling/ancestor/unassigned leak; relationship crossing out of scope excluded |
| Fail-closed / edges | unknown scope → empty (not all); empty/no claim → unrestricted; cross-project code reuse → no bleed; `parent_id` cycle terminates (guard) |
| **CPM math whole-network** | a diamond where in-scope `short` has float 8 from a parallel out-of-scope path: the branch view reports float **8** (not 0) — proves no sub-graph recompute |
| `/flowline` filtered (review closure) | per-activity flowlines branch-filtered to {A,B}; out-of-branch codes no longer inferable |
| non-list claim safe (review) | a string `wbs_scope="1.1"` → the single code "1.1" (not per-char) |
| Applied after tenant+role | scoped principal still can't cross tenants (strict 403); org-wide role is still WBS-filtered (read-narrowing only) |
| Coverage | helper + changed reads covered; suite green |
| Suite | full `-m "not benchmark and not slow"` **505 passed**, no regression |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — subtree walk correct + cycle-safe, fail-closed,
  CPM whole-network, relationships both-endpoint, applied after access, per-project, RED-first + unweakened.
  Two NITs (cycle-test, non-list claim guard).
- **verifier (falsification):** **GATE HOLDS** — 27 probes, no out-of-branch leak, fail-closed confirmed,
  CPM float proven whole-network, no cross-project/cycle issue. Flagged `/flowline` (per-activity) + the
  aggregate project-level endpoints as an information surface.
- **Findings addressed (test-first):** **`/flowline` now WBS-filtered** (the real per-activity leak the
  verifier surfaced); the cycle-termination guarantee and the non-list claim guard are now covered.
- **Documented boundary (accepted):** project-level **aggregate** endpoints (`/metrics` EVM, `/health`
  DCMA, `/export`, `/baselines`, `/compare`) are NOT WBS-filtered — they return whole-project artifacts, not
  per-branch-activity detail. A4c is an activity-read scope, not a full project-capability gate. Noted as a
  conscious decision (a future tightening if WBS scope must be a strict confidentiality control).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced
- The hardening pass now has **tenant fail-closed (S2) ✓, report download ✓, WBS-branch RBAC (A4c) ✓**.
  Remaining: **durable persistence** of the progress/scenario/forecast/period subsystem into
  `SqlAlchemyStore` — the deep API↔store boundary refactor, sequenced as its own focused pass (testcontainers
  Postgres verified). Then Phase V → D → E.

**Gate: A4c WBS-branch RBAC — PASS.** BLOCKERS A4c resolved.
