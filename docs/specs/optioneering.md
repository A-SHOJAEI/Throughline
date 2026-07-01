# Component: Optioneering / what-if (Phase B3)

## Purpose
Surface the already-gated RCPSP/Pareto/recipe engine (M4) as a **what-if workflow**: define a scenario
(compress activities, add crew/shift capacity, resequence), **run it as a job**, get back the **non-dominated
options on the time / cost / peak-resource frontier**, and **promote a chosen option to a forecast — never a
baseline** (ADR 0001). The deterministic engine decides feasibility and dominance; the scenario layer just
builds the instance from the project, tags the artifact, and gates promotion. Strict TDD; dual self-review
(a verifier tasked with finding a dominated/infeasible option or a path from a scenario to a baseline).

## Scope / posture
The optioneering engine (`pareto.pareto_frontier` over an `OptioneeringInstance`, `rcpsp.solve_rcpsp`) is
gated PASS (M4). B3 adds the **scenario surface**: a `scenarios.py` that maps a project + a what-if spec to
an `OptioneeringInstance`, runs the frontier, tags every option `artifact="scenario"`, and a **promote**
step that produces a `forecast` artifact (origin `scenario`) with **no structural path to a baseline**. The
React/TS compare screen is grouped with the Phase B UI track; this gate is the API + engine half ("a PM
runs a what-if and compares options").

## Behavior / interface (`scenarios.py`)
- **`ScenarioSpec`** (dataclass): `objectives` (subset of `("time","cost","peak_resource")`),
  `compress` (max crash fraction per activity, 0..0.8 — the time-cost lever), `extra_capacity` (renewable
  resource headroom from "add crew / work Saturdays"), `seed`.
- **`build_instance(project, spec)` → `pareto.OptioneeringInstance`** — each activity gets a *normal* mode
  (baseline duration, baseline cost, 1 crew) and, when `compress>0`, a *crashed* mode (shorter duration,
  **higher** cost — crashing never gets cheaper, monotonic — more crew); successors from the relationships;
  capacity = base + `extra_capacity`. Deterministic.
- **`optioneer(project, spec)` → dict** — `{artifact:"scenario", objectives:[...], options:[...],
  provenance:{...}}`, where `options` is `pareto.pareto_frontier(...)` serialized — each option
  `{time, cost, peak_resource, modes, artifact:"scenario", provenance}`. The engine guarantees every option
  is **RCPSP-feasible** and the set is **mutually non-dominated**.
- **`promote_to_forecast(scenario_result, option_index, *, project_id)` → dict** — `{artifact:"forecast",
  origin:"scenario", project_id, status:"draft", option:{...}, provenance}`. Raises `IndexError` on a bad
  index. There is **no parameter or path that yields a baseline** — promotion can only ever produce a
  forecast (ADR 0001: re-baselining is a separate governed action, B4).

## Behavior / interface (`api.py` + `executors.py`)
- `ScenarioIn` gains `objectives: list[str]`, `compress: float`, `extra_capacity: int`.
- **`scenarios.scenario_executor(store)`** (in `executors.py`, mirroring `import_executor`) handles
  `kind=="scenario"`: loads the project from the store, runs `optioneer`, returns the tagged result. Wired
  via `create_app(executor=...)` / the inline queue, so `GET /jobs/{id}/result` returns the frontier.
- `POST /projects/{id}/scenarios` (exists) enqueues the scenario job (tenant-carried, audited
  `scenario.submit`).
- **`POST /projects/{id}/scenarios/{job_id}/promote`** `{option_index}` → reads the scenario job result
  (tenant-checked), promotes the chosen option to a **forecast** artifact via `promote_to_forecast`, stores
  it (`store.add_forecast`), audits `scenario.promote`; returns the forecast (`artifact:"forecast"`). The
  baseline store is **never** touched.

## Tests to write FIRST
- **frontier is non-dominated + feasible + tagged:** `optioneer` (with `compress>0`, 3 objectives) returns
  ≥2 options; the `(time,cost,peak_resource)` set is mutually non-dominated (`is_nondominated_set`); every
  option's `peak_resource ≤ capacity` (RCPSP-feasible); every option `artifact=="scenario"`; same spec+seed
  → identical frontier (determinism).
- **the lever does something:** `compress>0` yields an option whose `time` is strictly less than the
  all-normal makespan (a real time-cost trade-off the PM can choose).
- **promote → forecast, NEVER a baseline (ADR 0001 contract):** `promote_to_forecast` returns
  `artifact=="forecast"` with `origin=="scenario"`; no value of any input makes it a baseline; a bad index
  raises.
- **API:** `POST /scenarios` → job; `GET /jobs/{id}/result` → options all `artifact=="scenario"`,
  tenant-scoped (cross-tenant 403); `POST .../promote` → a forecast artifact, the **baseline store
  unchanged** (count + contents), `scenario.promote` audited, cross-tenant promote → 403.

## Definition of done
A PM can run a what-if (scenario job) and get non-dominated, feasible, `artifact="scenario"`-tagged options
on the time/cost/peak-resource frontier, then promote one to a forecast that is structurally never a
baseline; tenant-scoped + audited; the existing suite stays green; coverage ≥90% on `scenarios.py` (and
api.py stays ≥90%). Scenario/forecast durable persistence rides the documented persistence follow-up.
