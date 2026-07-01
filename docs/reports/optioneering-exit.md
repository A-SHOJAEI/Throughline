# B3 Exit Report — Optioneering / what-if

Phase B, component B3 (runbook §4). **A PM runs a what-if and compares options:** define a scenario
(compress activities, add crew/shift capacity) → run it as a job → get the **non-dominated** time / cost /
peak-resource frontier where **every option is RCPSP-feasible** and tagged `artifact="scenario"` →
**promote** a chosen option to a **forecast — never a baseline** (ADR 0001). The gated RCPSP/Pareto engine
(M4) decides feasibility + dominance; the scenario layer builds the instance, tags, and gates promotion.
Strict TDD; dual self-review (a verifier tasked with finding a dominated/infeasible option or a path from a
scenario to a baseline).

## What changed
- **`scheduling_platform.scenarios`:**
  - `ScenarioSpec` — `objectives` (subset of time/cost/peak_resource), `compress` (crash fraction lever),
    `extra_capacity` (crew/shift headroom), `seed`.
  - `build_instance(project, spec)` — each activity → a *normal* mode (baseline duration/cost, 1 crew) and,
    when `compress>0`, a *crashed* mode (shorter, **strictly costlier** — monotonic — 2 crew); successors
    from the relationships; **`capacity = max(base+extra, max_demand)`** so no single mode is ever
    individually RCPSP-infeasible (the engine would otherwise throw).
  - `optioneer(project, spec)` — runs `pareto.pareto_frontier` (objective alias `peak_resource`→`peak`),
    returns the frontier with every option tagged `artifact="scenario"`. Feasibility + non-domination are
    guaranteed by the M4 engine.
  - `promote_to_forecast(result, idx, *, project_id)` — a **forecast** artifact (origin `scenario`,
    `status="draft"`); rejects out-of-range **and negative** indices; **no input path yields a baseline**.
  - `scenario_executor(store)` — the `kind=="scenario"` job executor (mirrors `import_executor`).
- **`api.py`:** `ScenarioIn` gains `objectives`/`compress`/`extra_capacity`/`seed`; `InMemoryStore.add_forecast`;
  **`POST /projects/{id}/scenarios/{job_id}/promote`** — tenant-scoped (project + job tenant), audited
  `scenario.promote`, 422 bad/negative index, 409 non-scenario job, 404 missing/cross-tenant job. The
  approved-baseline store is never touched on promote.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Frontier **non-dominated** + **RCPSP-feasible** + tagged `scenario` | verifier independently recomputed (time,cost,peak) via `rcpsp.solve_rcpsp` across **72 specs** (chain + branch × compress {0,.2,.6,.8} × extra_capacity {0,1,3} × objective subsets): 0 dominated, 0 infeasible, 0 crashes; every option `peak ≤ capacity`, all tagged `scenario` |
| Compress lever offers a faster option | a `compress>0` option has `time < baseline makespan` (real time-cost trade-off) |
| **Promote → forecast, NEVER a baseline** (ADR 0001) | `artifact=="forecast"` for every index — verifier tampered the input to claim `artifact="baseline"` and the output stayed `forecast` (hardcoded, not echoed); approved-baseline store byte-for-byte unchanged after promote |
| Determinism | identical frontier across 3 runs on **both** the exhaustive (4-act) and NSGA (15-act, 2¹⁵ combos) paths |
| Tenant/authz | cross-tenant result → 404, cross-tenant promote → 403, guessed job id → 404; non-scenario job → 409; bad/negative index → 422 |
| Coverage | `scenarios.py` **97%** (0 statements missed), `api.py` **94%** (≥90) |
| Full functional suite | **410 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — confirmed no structural path to a baseline,
  monotonic crash modes, the `peak_resource`→`peak` alias is required + correct, the capacity floor is
  load-bearing (prevents engine infeasibility throw), tenant scoping + status codes correct, RED-first, the
  only test change was a strengthening (+422 assertion). Three NITs.
- **verifier (falsification):** **GATE HOLDS** — could not surface a dominated/infeasible option, crash the
  engine, defeat the "never a baseline" contract (even with tampered input), or breach tenant scoping;
  determinism holds on both search paths.
- **Findings addressed (per the "fix what you find / best possible" standard):**
  - **NIT (negative index silently wraps) — FIXED:** `promote_to_forecast` now rejects `option_index < 0`
    (Python would wrap `-1` to the last option) → 422; tested.
  - **NIT (executor error branches uncovered) — addressed:** added tests for unknown-project + wrong-kind
    (scenarios.py 91%→**97%**, 0 missed).
  - **NIT (dead `ScenarioIn.objective` legacy alias) — kept** as intentional back-compat; nothing reads it,
    harmless.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (logged, not blocking)
- Durable scenario/forecast persistence rides the documented progress/scenario-persistence follow-up
  (`BLOCKERS.md`); the promote artifact currently lives in the in-memory store and shares the chosen
  option by reference (fine for the MVP; the persistence pass should snapshot it).
- The React/TS compare screen (visual Pareto frontier) is grouped with the **Phase B UI** track.

**Gate: B3 (optioneering / what-if) — PASS.**
