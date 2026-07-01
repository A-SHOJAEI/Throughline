# Component: F2 — Generative scheduling from BIM + sequencing ontology (Phase F)

## Purpose
Turn a **BIM model + a curated construction-sequencing ontology** into a **validated, feasible draft
schedule** — BIM-in → valid/feasible network out. A curated knowledge graph encodes construction order
(gravity/support: footings→columns/walls→beams/slabs; trade order: structure→MEP-rough→envelope/finishes);
the generator extracts elements from an IFC model, groups them into work-package activities by class, links
them per the ontology, and the deterministic engine **proves** the result is a valid DAG, passes the DCMA-14
structural checks, and is RCPSP-feasible. The output is a **draft / forecast artifact, never a baseline**
(ADR 0001) — a planner reviews and adjusts it (the AI proposes; the engine + a human decide). Strict TDD;
dual self-review.

## Reuse (don't reinvent)
Builds on the gated engine: `recipes.Network` (project + resource demands/capacities + provenance),
`recipes.validate(network)` → DAG + DCMA structural checks (`recipes._STRUCTURAL_CHECKS`),
`recipes.solve(network)` → RCPSP feasibility (`schedule.feasible`), and `synthdata`/`ifcopenshell` for IFC
element extraction (the same tessellation `synthdata` already uses). `dcma.assess` / `cpm.compute` /
`rcpsp.solve_rcpsp` underneath.

## Behavior / interface (`src/scheduling_platform/sequencing.py`)
- **`DEFAULT_ONTOLOGY`** — an ordered tuple of construction **phases**, each a named set of IFC classes,
  encoding the sequence (substructure → vertical structure → horizontal structure → MEP rough →
  envelope/finishes → other). Plus the rationale per phase boundary (gravity/support, trade order). The
  ontology is data, individually testable.
- **`Element`** (frozen): `guid`, `ifc_class`, `quantity` (element count / size proxy).
- **`extract_elements(ifc_path) -> list[Element]`** — tessellate every IFC product (ifcopenshell, world
  coords) and emit its class + a size/quantity proxy. (IFC read-only.)
- **`build_network(elements, *, ontology=DEFAULT_ONTOLOGY, crew=1, capacity=2, base_days=2,
  per_element_days=0.5, name="bim-draft") -> recipes.Network`** — one **work-package activity per present
  IFC class** (duration = `base_days + ceil(count·per_element_days)`, bounded under the DCMA high-duration
  threshold), bracketed by **START / FINISH milestones** (so every real activity has a predecessor and
  successor — DCMA `logic` + `critical_path_test`). Relationships are **FS, lag 0** (DCMA
  `relationship_types`/`leads`/`lags`), linking each non-empty phase to the next (full bipartite forward →
  a guaranteed DAG, sensible precedence). Resource demands = `(crew,)` per activity; `capacities = (capacity,)`.
  `provenance.artifact == "draft-schedule"` (origin `bim-generative`) — **never** `baseline`.
- **`generate_schedule(ifc_path, **kw) -> recipes.Network`** = `build_network(extract_elements(ifc_path), **kw)`.

## Tests to write FIRST
- **BIM-in → valid, feasible draft out:** `generate_schedule(<committed IFC>)` → `recipes.validate(net).ok`
  (valid **DAG** + DCMA structural checks all pass) and `recipes.solve(net).feasible` is True; the network
  has one activity per present class (+ START/FINISH milestones).
- **ontology rules, individually** (on a controlled element list, so the assertion is precise): footing
  **precedes** column (reachable in the precedence DAG); column/wall precede slab/beam; structure precedes
  MEP (pipe/duct after slab); MEP precedes envelope/finishes. Each rule tested on an element set containing
  exactly the relevant classes.
- **valid DAG across all phases:** an element set spanning every phase → `recipes.validate(net).dag` True,
  no cycle; full DCMA structural pass.
- **RCPSP-feasible + capacity respected:** `recipes.solve(net).feasible`; the solved schedule honors
  `capacity` (peak concurrent crews ≤ capacity).
- **never a baseline (ADR 0001):** `net.provenance["artifact"] == "draft-schedule"` (not `baseline`); the
  generator produces a draft a human must review — there is no path that writes a baseline.
- **degenerate inputs:** a single-class element set → one work package bracketed by milestones, still valid;
  an empty model → an empty/trivial valid network (no crash).
- **`extract_elements` real IFC:** runs on a committed buildingSMART IFC and returns elements with their
  classes (multi-class).

## Definition of done
`generate_schedule` turns a committed IFC model into a network that **passes `recipes.validate` (DAG +
DCMA-14 structural) and is RCPSP-feasible**; the ontology rules are individually verified; the artifact is a
draft (never a baseline); degenerate inputs are handled. The existing suite stays green; coverage ≥90% on
`sequencing.py`. (IFC element extraction needs `ifcopenshell` — `importorskip` on a lean lane.)
