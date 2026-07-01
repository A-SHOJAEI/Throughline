# F2 Exit Report — Generative scheduling from BIM + sequencing ontology

Phase F, component F2 (runbook §6). **BIM-in → a validated, feasible draft schedule out.** A curated
construction-sequencing ontology (gravity/support + trade order) turns an IFC model into work-package
activities linked into a valid DAG that **passes the DCMA-14 structural checks and is RCPSP-feasible**; the
output is a **draft / forecast artifact, never a baseline** (ADR 0001) — the AI proposes, the deterministic
engine proves feasibility, and a planner reviews. Strict TDD; dual self-review (the verifier tasked with
generating an invalid/infeasible draft or a baseline path).

## What changed
- **`scheduling_platform.sequencing`:**
  - `DEFAULT_ONTOLOGY` — ordered construction phases over IFC classes (substructure → vertical structure →
    horizontal structure → MEP rough → envelope/finishes), with the rationale per boundary; data, individually
    testable.
  - `Element` (guid, ifc_class, quantity); `extract_elements(ifc_path)` — tessellate every IFC product
    (ifcopenshell, read-only) → class + size proxy.
  - `build_network(elements, *, ontology, crew, capacity, base_days, per_element_days)` — one work-package
    activity per present class (duration ∝ Σ quantities, capped under the DCMA high-duration threshold),
    bracketed by **START/FINISH milestones**, with consecutive non-empty phases fully FS-linked → a
    **guaranteed DAG**; per-crew demands + capacity. `provenance.artifact == "draft-schedule"`.
  - `generate_schedule(ifc_path, **kw)` = build over extracted elements.
  - Reuses `recipes.Network` / `recipes.validate` (DAG + DCMA structural) / `recipes.solve` (RCPSP).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| BIM-in → valid + feasible draft | verifier ran **all 23 committed IFCs** (IFC4 + IFC4X3 PCERT + ISO samples): every one → `validate.ok` (valid DAG + DCMA structural) + `solve.feasible`; multi-class extraction confirmed |
| Adversarial inputs | single-class, all-one-phase, only-`other`-phase, 24-class, 30 unknown classes, 500–5000 elements/class → all valid + feasible |
| `logic` >5% never trips | START/FINISH bracketing → exactly one open start + one open end (DCMA allows); offenders 0 even with 50 classes in a phase |
| `high_duration` never trips | `min(40, …)` cap is unconditional — verified durations stay <44 for 5000-element classes |
| Ontology precedence correct | footing→column, vertical→horizontal (column/wall→slab), structure→MEP→finishes — reachable forward, no back-edges; same-phase classes parallel; `other` strictly trailing |
| **Never a baseline** (ADR 0001) | `provenance.artifact=="draft-schedule"` for all inputs + params (incl. `name="baseline"`); no path writes/mutates a baseline; IFC read-only |
| Capacity + determinism | solved schedule peak ≤ capacity (cap 1/2/3); same elements+params → byte-identical network |
| Coverage | `sequencing.py` **100%** |
| Suite | 11 tests; full `-m "not benchmark and not slow"` **462 passed** |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — construction-sensible ontology, DAG-guaranteed linking, milestone
  bracketing satisfies DCMA `logic`/`critical_path_test`, duration cap valid, clean reuse, read-only,
  draft-not-baseline. One SHOULD-FIX + 2 NITs.
- **verifier (falsification):** **GATE HOLDS** — could not generate an invalid/infeasible draft across all
  committed IFCs + adversarial sets, the precedences are correct, and there is no baseline path.
- **Findings addressed (test-first):**
  - **SHOULD-FIX — FIXED:** `_phase_index` now returns `len(ontology)` (not the default's length) so a
    **custom** ontology of ≥6 phases still buckets unknown classes into a trailing `other` phase (was
    colliding with a real phase).
  - **NIT — FIXED:** `Element.quantity` is now live — the per-class work proxy (Σ quantities) drives the
    duration (defaults to element count when quantity=1, preserving prior behavior + the achieved numbers).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced
- Richer ontology (zone/access flow, finer trade dependencies, lag where appropriate) and per-element
  quantities from IFC quantity-takeoff (currently count-based via `quantity=1`) are natural enhancements.
- The vLLM-backed NL front-end ("generate a schedule for this model") composes F2 (deterministic generation)
  behind the F1/F4 gate; the deterministic generator here is the substance.

**Gate: F2 (generative scheduling from BIM + sequencing ontology) — PASS.**
