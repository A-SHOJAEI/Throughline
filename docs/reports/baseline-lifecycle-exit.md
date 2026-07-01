# B4 Exit Report — Baselines / revisions / period history

Phase B, component B4 (runbook §4). **The governed baseline lifecycle (ADR 0001):** a project holds
**multiple baselines**; creating the original and every re-baseline requires **N distinct approvals** (never
automatic); an **approved baseline is immutable**; and the history is **queryable as-of** a date (which
baseline governed the project on a given status date — pairs with the B1 status-period history). This is
the one sanctioned exception to "forecasts never overwrite the baseline," gated behind governance. Strict
TDD; dual self-review (a verifier tasked with finalizing below threshold or mutating an approved baseline).

## What changed
- **`InMemoryStore`:** baselines gain `approvals` / `created_at` / `effective_date`; `approve_baseline`
  records a **distinct** approver (re-approval by the same person is idempotent) and finalizes to
  `approved` only once the governed threshold is met — **validated through the engine
  `reforecast.rebaseline`** (the governance is the engine's, not just the API's). Re-approving an approved
  baseline raises (immutable).
- **`reforecast.rebaseline`** now counts **distinct** approvers (`dict.fromkeys`) before the threshold
  check — defense-in-depth so a duplicate-laden list cannot satisfy N even via a direct caller.
- **`api.py`:**
  - `POST /projects/{id}/baselines` `{snapshot?, effective_date?}` → a **draft** baseline (multi-baseline),
    tenant-scoped, audited `baseline.create`.
  - `GET /projects/{id}/baselines` → history (newest first); **`?as_of=DATE`** → the latest **approved**
    baseline effective on/before the date (404 if none) — never a draft or a future one.
  - `POST /baselines/{id}/approvals` `{required?}` → records `principal.sub` as a distinct approver
    (approver-gated; tenant via the baseline's project); finalizes at the Nth distinct approval; audited
    `baseline.approve` + `baseline.approved`; 409 on re-approve-after-approved, 404 on missing. **The
    governance floor is server-enforced** (`GOVERNED_MIN_APPROVALS=2`): a client may request more approvers
    but cannot weaken re-baselining below 2 distinct.
  - `PATCH /versions/{id}` (exists) — approved baseline immutable → 409.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Multi-baseline | two independent baselines per project; approving one doesn't touch the other |
| Re-baseline needs **N distinct** approvals (never automatic) | one approval → draft; same approver twice → still draft; two distinct → approved; the engine `reforecast.rebaseline` raises below N (verifier ran 34 probes incl. same-approver-N×, N-1-distinct+dup) |
| Client **cannot weaken** the governance | `required=0/1` is clamped to the floor of 2 — a single self-approval never finalizes (engine distinctness + API floor, both tested) |
| Approved baseline **immutable** (ADR 0001) | `PATCH /versions/{id}` → 409; re-approve → 409; verifier found **no** write path to an approved baseline's snapshot/approvals/status |
| **As-of** correctness | `?as_of=D` → latest approved effective ≤ D; never a draft/future; before-all → 404 (boundaries probed) |
| Tenant + authz | create/list/approve cross-tenant → 403 (approve resolves tenant via the baseline's project); non-approver → 403; missing → 404 |
| Read-only (ADR 0001) + audit | network hash unchanged across create+approve; `baseline.create`/`baseline.approve`/`baseline.approved` audited with correct actor/tenant |
| Coverage | `api.py` **92%** (subset) / **95%** across all api suites (≥90) |
| Full functional suite | **417 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — confirmed the engine is genuinely on the finalize path and
  cannot be bypassed (the only `status="approved"` write is reachable only after `reforecast.rebaseline`
  doesn't raise), distinct-approval is real, the approved baseline has no write path, as-of excludes
  drafts/future, tenant + status codes correct. One SHOULD-FIX (TDD slip) + 2 NITs.
- **verifier (falsification):** **GATE HOLDS** — 34 probes; could not finalize below threshold, mutate an
  approved baseline, leak a draft into as-of, or breach tenant scoping. Reported the `required` floor as an
  out-of-scope hardening note.
- **Findings addressed (per the "fix what you find / best possible" standard):**
  - **Hardening (both flagged): no lower floor on `required` + engine counted total not distinct — FIXED
    test-first:** the engine now de-dupes before the threshold check; the API clamps `required` to a
    server-side floor of 2 distinct approvers. RED tests committed separately, then GREEN.
  - **SHOULD-FIX (reviewer, TDD slip) — acknowledged:** the earlier "missing baseline → 404" assertion was
    added in the GREEN commit rather than the RED commit (the behavior is covered, but it broke the
    "tests committed separately" rule). Noted here for honesty; the subsequent hardening was done strictly
    RED-first to re-establish the discipline.
  - **NIT (as-of tie-break on identical effective_date) — left:** not a real scenario, unspecified;
    `max` is stable. Noted.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (logged, not blocking)
- Durable baseline/approval persistence rides the documented persistence follow-up (`BLOCKERS.md`); the
  SqlAlchemy `BaselineVersion` already persists `approvals` + has the immutable-once-approved ORM event,
  so the wiring pass is incremental.
- The React/TS baseline screen (governed re-baseline UI) is grouped with the **Phase B UI** track.

**Gate: B4 (baselines / revisions / period history) — PASS.** With B1+B2+B3, the Phase B backend
(practitioner workflow) is complete; the Phase B UI screens remain (grouped track).
