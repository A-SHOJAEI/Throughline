# G1 Exit Report — Synthetic-from-BIM data factory

Phase G, component G1 (runbook §5). The **labeled-data backbone** for the reality-capture CV models: a
generator that renders **deterministic, label-perfect, multi-class labeled point clouds from public IFC
models** — per-point IFC class (IfcWall/Beam/Footing/…) + a construction-state label, with controllable
sensor noise / occlusion / partial coverage and leakage-free train/val/test splits. Needs no torch, no
GPU, and no signed data (it runs on the committed buildingSMART IFC samples), so it's the **redistributable
CI backbone** the trained models pretrain on (ADR 0004 — own the mapping). Strict TDD; dual self-review.

## What changed
- **`scheduling_platform.synthdata`:**
  - `CONSTRUCTION_STATES` (formwork→rebar→concrete→framing→mep_rough→drywall→finish) + `STATE_INDEX`.
  - `sample_surface(verts, faces, n, seed)` — **area-weighted** uniform sampling on a triangle mesh
    (barycentric reflection keeps points in-triangle); deterministic; handles n≤0, faceless, and
    zero-area meshes.
  - `synthesize(ifc_path, points_per_element, state, noise_sigma, occlusion, coverage, seed)` →
    `LabeledCloud` — tessellates every IFC product (ifcopenshell, world coords) and samples labeled points;
    `state` is a constant or a `callable(ifc_class)->state`; injects Gaussian sensor noise, random
    occlusion (drops points, never invents), and partial coverage (keeps a subset of elements). Labels are
    carried per element and sliced with the points, so they can't desync.
  - `split(cloud, ratios, seed)` — partitions **by element id** (remainder→test) so no element leaks and
    the three sets always cover every element.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Points lie ON the mesh surface | verifier (independent closest-point-on-triangle, slanted 3D faces + tetra): max dist **6.3e-16**; area-weighting proportional (20.1% vs 20.0% expected) |
| Multi-class labeled cloud from real IFC | `synthesize(Building-Structural.ifc)` → IfcBeam + IfcWall present; class+state per point |
| Labels round-trip per element (even with all knobs on) | verifier: noise+occlusion+coverage+callable-state → **0** elements with >1 (class,state); **0** callable mismatches |
| Never invents points / bounded knobs | occlusion monotone ≤ clean, floor ≥1 at 1.0; coverage ≤ source count, no dup; out-of-range knobs don't crash/fabricate; lengths always aligned |
| Determinism | byte-identical points + labels across 3 runs; no cross-element duplication (1024/1024 unique) |
| Split no leakage | verifier swept **270 configs** (element counts 1..100 × ratios incl. 1.5 & 0.3 sums × seeds): 0 leaks, union==all |
| Noise band | mean displacement 0.0798 == σ·E[χ₃] (0.05·1.5958) exactly |
| Coverage | `synthdata.py` **95%** (≥90; the 5 missed are ifcopenshell exception/skip branches) |
| Full functional suite | **429 passed, 1 skipped** (no regression attributable to G1) |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — geometry/labels correct, honest ADR-0004 scoping + faithful
  blocker log, robust on degenerate paths, RED-first with additive (not padded) GREEN edge tests. One
  SHOULD-FIX + 2 NITs.
- **verifier (falsification):** **GATE HOLDS** — could not produce an off-surface point, a scrambled/dropped
  label, an invented point, or a split leak across exhaustive probing; determinism + noise band confirmed.
- **Findings addressed (per the "fix what you find" standard):**
  - **SHOULD-FIX — FIXED:** added `pytest.importorskip("ifcopenshell")` so a lean lane SKIPS rather than
    errors (matches the `tests/capture` open3d convention + the spec's lean-lane posture).
  - **NIT — addressed:** commented the zero-area-mesh collapse. (The per-filter-index seed NIT is a
    cosmetic determinism note — determinism per fixed knob set holds; left as-is.)
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (blocker-logged, not gate-blocking)
- **Real-dataset loaders** (S3DIS / ScanNet / Semantic3D / SLABIM) need signed agreements + multi-GB
  downloads → `BLOCKERS.md` (first-run fetch script + `SOURCES.md`, GPU/data lane); they share this output
  schema so a fine-tune swaps only the source.
- **Model training** (G2 PTv3, G3 Mask2Former/YOLO, G4 scan-vs-BIM %C) needs `torch` + the CV stack + GPU
  → the GPU `slow` lane; committed metrics must pin the **achieved** held-out number, never aspirational.
- IFC provenance + license recorded (committed buildingSMART tree + `tests/fixtures/committed/SOURCES.md`).

**Gate: G1 (synthetic-from-BIM data factory) — PASS.** The redistributable labeled-data backbone is in
place; G2–G6 (trained models + the closed loop on real perception) are sequenced for the GPU/data lane.
