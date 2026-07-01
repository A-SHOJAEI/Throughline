# Component: G1 — Datasets + synthetic-from-BIM data factory (Phase G)

## Purpose
The labeled-data **backbone** for the reality-capture CV models (Phase G): a generator that renders
**labeled point clouds from public IFC models** — sampling each IFC element's mesh into points tagged with
its **semantic class** (IfcWall/Slab/Column/Beam/Footing/Pipe/Duct…) and a **construction-state** label
(formwork→rebar→concrete→framing→MEP-rough→drywall→finish), with realistic **sensor noise, occlusion, and
partial coverage** injected. Synthetic-from-BIM gives unlimited, label-perfect data tied to our exact
ontology (the `element_activity_map`), so models can pretrain here before fine-tuning on real scans.
ADR 0004 (own the mapping). Strict TDD; dual self-review.

## Scope / posture (what is in this gate vs blocker-logged)
- **IN (buildable + testable here):** the **synthetic-from-BIM factory** — `ifcopenshell` tessellates the
  committed buildingSMART IFC samples (no signed data, no GPU, no torch) into labeled clouds + train/val/test
  splits with no leakage. This is the gate.
- **BLOCKER-LOGGED (gated by signed data agreements / GPU stacks):** loaders for **S3DIS / ScanNet /
  Semantic3D / SLABIM** (require accepting terms + multi-GB downloads) and the model **training** itself
  (G2 PTv3, G3 Mask2Former/YOLO — need `torch` + `pointcept`/`MinkowskiEngine`/`mmseg`, GPU). Recorded in
  `BLOCKERS.md` with the fetch/runner plan; the synthetic factory is the runnable, redistributable backbone
  the CI lane uses, and the real loaders share its output schema so a fine-tune swaps the source only.

## Behavior / interface (`scheduling_platform.synthdata`)
- **`CONSTRUCTION_STATES`** — the ordered tuple `("formwork","rebar","concrete","framing","mep_rough",
  "drywall","finish")`; `STATE_INDEX` maps each to its ordinal.
- **`sample_surface(verts, faces, n, *, seed)` → (n,3) array** — area-weighted uniform sampling of `n`
  points on the triangle mesh surface (each point lies on some face).
- **`LabeledCloud`** (dataclass): `points (N,3) float`, `classes (N,) str`, `states (N,) str`,
  `element_ids (N,) str` (the source IFC GUID per point), `provenance` (ifc path, seed, knobs).
- **`synthesize(ifc_path, *, points_per_element=512, state="concrete"|callable, noise_sigma=0.0,
  occlusion=0.0, coverage=1.0, seed=0) → LabeledCloud`** — tessellate every IFC product with geometry,
  sample labeled points per element, then inject: Gaussian **sensor noise** (σ in model units), random
  **occlusion** (drop a fraction of points), **partial coverage** (keep only a fraction of elements/points),
  and an optional rigid **registration error**. `state` may be a constant or a `callable(ifc_class)->state`
  so class/state distributions are controllable.
- **`split(clouds, *, ratios=(0.7,0.15,0.15), seed=0) → {"train","val","test"}`** — partition by
  **element id** (or by source model) so no element leaks across splits.

## Tests to write FIRST
- **point-cloud invariants:** sampled points lie ON the mesh surface (distance to the nearest triangle ≈ 0
  within tolerance) before noise; the count is controllable; no NaN/inf; a noise_sigma>0 perturbs points by
  ~σ (mean displacement within an expected band).
- **class/state controllable + correct:** every point's `class` equals its source element's IFC class; a
  constant `state` labels all points with it; a `callable` state assigns per-class states; the class/state
  histograms match what was requested.
- **label round-trip:** grouping a cloud's points by `element_id` recovers, per element, a single class +
  state equal to the source — labels are not scrambled by sampling/noise.
- **occlusion / coverage:** `occlusion=f` drops ≈ f of the points; `coverage=c` keeps ≈ c of the elements;
  both are bounded and never invent points.
- **split has no leakage:** the train/val/test element-id sets are pairwise disjoint and cover the input;
  ratios are approximately honored; deterministic per seed.
- **determinism:** same `ifc_path` + knobs + seed → identical cloud (points + labels).
- **real IFC:** the generator runs on a committed buildingSMART sample (`Building-Structural.ifc`) and
  produces a non-empty multi-class labeled cloud (IfcBeam/IfcWall/IfcFooting present).

## Definition of done
The synthetic-from-BIM factory produces deterministic, label-perfect, multi-class labeled point clouds from
the committed IFC samples with controllable state/noise/occlusion/coverage and leakage-free splits; points
lie on the surface; labels round-trip; the existing suite stays green; coverage ≥90% on `synthdata.py`.
`SOURCES.md` records the IFC provenance + licenses; bulk/real datasets are git-ignored with a tiny
committed slice for CI (the IFC samples are already committed). The real-dataset loaders + model training
are blocker-logged (signed agreements + GPU), with the factory as the redistributable CI backbone.
