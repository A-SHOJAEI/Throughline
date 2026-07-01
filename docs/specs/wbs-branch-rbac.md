# Component: Hardening — A4c WBS-branch RBAC

## Purpose
Close the deferred A4c authz item (`BLOCKERS.md`): a principal **scoped to a WBS branch** sees only that
branch's activities (and its descendants) — a subcontractor/trade lead scoped to "Structure" reads the
structural work packages but not MEP or the rest of the project. Tenant isolation (A4b) is the outer ring;
WBS-branch scoping is finer-grained, applied **after** tenant + project access, to the project read surface
(activities / cpm / relationships). Empty scope = no WBS restriction (the existing role/tenant rules stand,
no regression). Strict TDD; dual self-review (the verifier tasked with a scoped principal seeing an
out-of-branch activity).

## Behavior / interface (`api.py`)
- **`Principal.wbs_scope`** — a `frozenset` of WBS codes from the JWT claim `wbs_scope` (list). Empty → no
  WBS restriction.
- **`_wbs_visible_codes(project, principal) -> set[str] | None`** — `None` when the principal has no
  `wbs_scope` (no filtering). Otherwise: resolve each scoped code to its `WBSNode`, walk the
  `parent_id` tree to collect the **subtree** node ids (the scoped node + all descendants), and return the
  set of `source_code`s of activities whose `wbs` is in that subtree. An activity with **no** WBS is not in
  any branch → not visible to a branch-scoped principal.
- **Filtered reads** (after `_check_project_access`):
  - `GET /projects/{id}/activities` → only in-scope activities.
  - `GET /projects/{id}/cpm` → CPM is computed on the **full** network (correct float/critical math), but
    only in-scope activity rows are returned (`_serialize_cpm(project, visible=…)`); critical-path id lists
    are unchanged (they reference the true network).
  - `GET /projects/{id}/relationships` → only relationships whose **both** endpoints are in scope.
- Other endpoints (health, metrics, exports, baselines, narratives) are project-level and unchanged by WBS
  scope (a documented boundary — WBS scoping is an activity-read filter, not a project-capability gate).

## Tests to write FIRST
- **branch scope sees only its subtree:** a project with WBS `1` (root) → `1.1`, `1.2`, `1.1.1`; activities
  A→1.1, B→1.1.1, C→1.2, D→(no WBS). A principal `wbs_scope=["1.1"]` → `/activities` returns **A + B**
  (1.1 and its descendant 1.1.1), not C (sibling 1.2) nor D (unassigned).
- **descendants included:** scoping the root `1` returns A, B, C (everything assigned); not D.
- **no scope = no restriction (no regression):** a principal with empty `wbs_scope` sees all activities
  (incl. D); the full existing suite stays green.
- **cpm filtered, math intact:** `/cpm` for `wbs_scope=["1.1"]` returns only A+B rows, but their float/
  critical values equal the full-network CPM (the branch doesn't recompute in isolation).
- **relationships filtered to in-scope endpoints:** a relationship A→B (both in 1.1 subtree) is returned;
  A→C (crosses out of scope) is not.
- **unknown scoped code:** `wbs_scope=["9.9"]` (no such node) → empty visible set → no activities (a scope
  that matches nothing shows nothing, not everything — fail-closed).

## Definition of done
A WBS-branch-scoped principal reads only its branch's activities/cpm/relationships (subtree-inclusive,
unassigned excluded, unknown-scope fail-closed); CPM math stays whole-network-correct; empty scope is
unrestricted (no regression); the existing suite stays green; coverage ≥90% on the new helper + the changed
reads. Closes BLOCKERS A4c.
