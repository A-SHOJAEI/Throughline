# Component: Generative Scheduling — Recipe DSL + Scenario Enumeration  (Roadmap Phase 3, §5.5)

## Purpose
ALICE-style "optioneering": generate candidate schedules from parametric **recipes** instead of
hand-drawing Gantt logic. A recipe maps an element subset + parameters → activities, logic, and
resource demands; the engine enumerates crew/equipment/zone-order/shift permutations, instantiates a
network per scenario, validates it, solves it (warm-started), and ranks options on the Pareto frontier.
**Clarify in product copy:** "millions of scenarios" = permutations over a small recipe DSL, **not**
millions of independent solves.

## Behavior / interface
- **Recipe DSL** (typed YAML/Python): inputs (element subset / quantities, parameters), outputs
  (activities, typed relationships, resource demands), with `duration = f(quantity, crew, productivity)`.
- `enumerate_scenarios(recipes, params) -> [ScenarioSpec]`: the cartesian/sampled product of crew
  counts, equipment, zone order, and shift patterns.
- `instantiate(scenario) -> Network`: build the activity network from the recipe outputs.
- Each scenario is **validated (structural + DCMA-14)** before solving, solved via `solve_rcpsp`
  (warm-started from a neighboring scenario), scored, and ranked via the Pareto layer.

## Locked decisions that apply
ADR 0006 (generated schedules MUST pass DCMA-14 + structural validation before use), ADR 0003,
ADR 0008, ADR 0001 (generated schedules are forecast/scenario artifacts, never the authoritative
baseline; LLM may *draft* recipes but a deterministic validator/solver decides feasibility — ADR 0005).

## Tests to write FIRST
- **golden:** a recipe applied to a known element set produces the expected activities, logic, and
  resource demands deterministically; `duration` scales correctly with quantity and crew.
- **property (Hypothesis):** every generated network is a valid DAG, passes the DCMA-14 structural
  checks, and is RCPSP-feasible; the scenario count equals the product of parameter cardinalities
  (proving enumeration, not brute-force solving); warm-started solves match cold solves' objective.
- **contract:** each generated activity carries provenance (recipe id + parameter set); a generated
  schedule can never be committed as a baseline (ADR 0001).
- **benchmark:** enumerate + solve N scenarios within a bounded time using warm starts.

## Public dataset for validation
Synthetic element sets + authored recipes (test-data factory); the RCPSP solves underneath are
validated against PSPLIB (`rcpsp-cpsat.md`).

## Definition of done
Recipe instantiation deterministic and correct; all generated schedules valid (DAG + DCMA) and
RCPSP-feasible; enumeration is permutation-based with warm-started solves; provenance present;
coverage ≥ 90%. Contributes to **M4**.
