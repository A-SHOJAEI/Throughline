# Component: Baselines / revisions / period history (Phase B4)

## Purpose
The **governed baseline lifecycle** (ADR 0001): a project carries **multiple baselines** over its life;
creating the original and every re-baseline is an **explicit, logged, multi-approval** action (N distinct
approvers); an **approved baseline is immutable**; and the history is **queryable as-of** a date (which
baseline governed the project on a given status date — pairs with the B1 status-period history). This is
the one sanctioned exception to "forecasts never overwrite the baseline" — and it is gated behind
governance, never an automatic side effect. Strict TDD; dual self-review (a verifier tasked with mutating
an approved baseline or finalizing a re-baseline below the approval threshold).

## Scope / posture
The engine governance exists: `reforecast.rebaseline(project, *, approvals, required)` raises
`ReBaselineRequiresApproval` below N approvals; `BaselineVersion` is immutable-once-approved (ORM event +
the `PATCH /versions/{id}` 409). B4 adds the **API lifecycle**: create draft baselines, accumulate
**distinct** approvals, finalize to `approved` only at N (wired through `reforecast.rebaseline`), keep
approved baselines immutable, and answer **as-of** queries. It lives in the in-memory store like its B1/B3
siblings (durable persistence rides the documented follow-up; the SqlAlchemy `BaselineVersion` already
persists approvals). The React/TS baseline screen is grouped with the Phase B UI track.

## Behavior / interface (`api.py` + `InMemoryStore`)
- **`InMemoryStore`** baselines gain `approvals: list`, `created_at`, `effective_date`; new
  `approve_baseline(bid, *, approver, required)` adds a **distinct** approver (re-approval by the same
  person is idempotent, never double-counts) and flips `status` to `approved` once
  `len(distinct approvals) >= required` — validated through `reforecast.rebaseline` (the engine governance).
- **`POST /projects/{id}/baselines`** `{snapshot?, effective_date?}` → a **draft** baseline (multi-baseline:
  a project may hold many). Tenant-scoped, audited `baseline.create`. Returns id + status `draft`.
- **`GET /projects/{id}/baselines`** → the project's baselines (history), newest first; with
  **`?as_of=YYYY-MM-DD`** returns the single **effective approved** baseline as-of that date (the latest
  approved with `effective_date <= as_of`), or 404 if none — the as-of snapshot query.
- **`POST /baselines/{id}/approvals`** `{required?}` → records `principal.sub` as a distinct approver
  (approver-gated; tenant via the baseline's project); finalizes to `approved` at the Nth distinct approval.
  Audited `baseline.approve` (and `baseline.approved` when it finalizes). Approving an already-approved
  baseline → 409 (immutable).
- **`PATCH /versions/{id}`** (exists) — an approved baseline is immutable → 409 (ADR 0001).

## Tests to write FIRST
- **multi-baseline:** create two baselines for a project; both appear in the history, independent
  (approving one does not touch the other).
- **governed re-baseline needs N DISTINCT approvals:** a baseline with `required=2` stays `draft` after one
  approval; the **same** approver approving twice does **not** finalize it (distinct required); two distinct
  approvers → `approved`. Below threshold, the engine `reforecast.rebaseline` raises
  `ReBaselineRequiresApproval` (the governance is the engine's, not just the API's).
- **approved baseline is immutable (ADR 0001):** once approved, `PATCH /versions/{id}` → 409, and a further
  `POST /baselines/{id}/approvals` → 409 (cannot re-open/re-approve).
- **as-of history:** baselines approved with different `effective_date`s → `GET ?as_of=D` returns the
  latest approved baseline effective on/before `D` (and a date before any approved baseline → 404); the
  unfiltered list returns the full history.
- **read-only / ADR 0001 contract:** creating + approving baselines never mutates the project network
  (hash unchanged).
- **tenant + authz:** create/list/approve are tenant-scoped (cross-tenant → 403); a non-approver cannot
  approve; the baseline-id approval endpoint resolves tenant via the baseline's project.

## Definition of done
The governed multi-baseline lifecycle works end to end through the API: create → N-distinct-approval
finalize (wired through the engine governance) → immutable approved baseline → as-of history queries;
nothing auto-baselines; tenant-scoped + audited; the existing suite stays green; coverage ≥90% on the new
lifecycle code (api.py stays ≥90%). Durable persistence rides the documented persistence follow-up.
