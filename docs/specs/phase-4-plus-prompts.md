# Phase 4 + controls-deepening — prompt pack (reality-capture loop ∥ richer controls/UI)

Two tracks chosen together: **Phase 4** (the reality-capture closed loop, gate **M5**) and **controls
deepening** (real EVM/ES, portfolio, flowline, compare). They share one foundation — **progress** — so it
goes first. **Prerequisite:** MVP-usable verified. Same discipline throughout: tests first, committed RED
and separately; never weaken a test; plan mode for multi-file work; `code-reviewer` before done.

> Sequence: **Foundation → quick EVM win → Phase 4 (mapping → loop, M5) → controls UI (portfolio/flowline/
> compare)**. New dependency extra `capture` (open3d + CV) is added when Step 2 starts; the engine stays
> the only domain authority.

### Step 0 — Commit the Cowork docs (standing convention)
> `git add docs/ && git commit -m "docs: add progress + Phase-4 + controls-deepening specs + MVP sign-off"`. Confirm `git diff -w -- src/ tests/ ui/` is EOL-only.

### Step 1 — Progress ingestion (foundation), RED → GREEN
> Read `/docs/specs/progress-ingestion.md` and ADR 0001/0007/0005. Write ONLY `/tests/progress/` (+ `/tests/api/` for the endpoints) — contract (provenance + confidence on every observation; below-threshold → review queue, no schedule update until approved; approval emits a traceable `ActualEvent`; authoring never overwritten), property (%C∈[0,1]; timeline non-regression; valid review-state transitions), golden (manual actuals → expected PV/EV/AC), api/auth. Confirm RED, commit `test(progress): add failing tests`. Then plan-mode implement the progress service + endpoints over the existing `ProgressObservation`/`ActualEvent` entities until green. Commit `feat(progress): manual + capture progress ingestion with HITL review`. Run `code-reviewer`.

### Step 2 — EVM + Earned Schedule endpoint + real dashboard tile, RED → GREEN  (quick controls win)
> Read `/docs/specs/evm-earned-schedule-endpoint.md`. Tests first in `/tests/api/` + `/ui/tests/` — metrics endpoint equals the `evm.py` engine outputs over a progress timeline; physical-progress EV path; the dashboard's 4th tile binds the **real SPI(t)** and shows the late-finish ES advantage. Confirm RED, commit. Implement `GET /metrics` + swap the dashboard stand-in for the real tile. Commit `feat(evm): metrics endpoint + real SPI(t) dashboard tile`. Run `code-reviewer`.

### Step 3 — Reality-capture mapping (Phase 4 part 1), RED → GREEN
> Add the `capture` extra (open3d + the CV stack) to `pyproject.toml`. Read `/docs/specs/reality-capture-mapping.md` and ADR 0004/0007/0001. Download a small public Scan-to-BIM fixture (SLABIM / the as-built benchmark / an S3DIS·ScanNet subset) into `tests/fixtures/scan/` (+ SOURCES.md). Tests first in `/tests/capture/` — registration gates (fitness>0.6, rmse<3cm), per-class detection F1 + %C RMSE<5%, mapping aggregation (defective reduces credit), contract (confidence+provenance; below-threshold→review; never writes baseline). Confirm RED, commit. Plan-mode implement the Open3D registration + coverage/semantic detection + `element_activity_map`→zone→activity %C → `ProgressObservation`. Commit `feat(capture): scan→element→zone→activity mapping`. Run `code-reviewer`.

### Step 4 — Continuous re-forecast loop (Phase 4 part 2), RED → GREEN  → Milestone M5
> Read `/docs/specs/continuous-reforecast.md` and ADR 0001/0005. Tests first in `/tests/reforecast/` — the **loop test** (synthetic ground-truth project over public IFC: the reforecaster's P50 converges to the known as-built finish; baseline provably untouched), property (incremental MC == full recompute within tolerance; resample-only correctness), contract (forecast-only; re-baseline needs N approvals; provenance to the moving observations; auto-narrative through the M3 gate). Confirm RED, commit. Plan-mode implement the orchestrator wiring bayes→cpm→incremental sra→publish + alert + auto-narrative; HITL review queue; BCF emission. Commit `feat(reforecast): continuous forecast-only re-forecast loop`. Run `code-reviewer`. **This is the M5 gate.**

### Step 5 — Portfolio + flowline + compare (controls UI)
> **5a (Cowork):** I write Claude Design briefs for the 3 new screens (portfolio, flowline, baseline-vs-current compare) into `docs/design/briefs/`. **5b (Claude Design):** prototype + persona-test each from its brief; export bundles to `docs/design/<screen>/`. **5c (Claude Code, TDD):** read `/docs/specs/portfolio-and-views.md`; tests first (portfolio reconciles to per-project truth; flowline slope == production rate; compare lists exactly the diffs, baseline untouched — **build the deferred CPM `diff()` test-first here**; UI binds the typed client). RED → GREEN per view. Commits `feat(portfolio|flowline|compare): …`. Run `code-reviewer`.

### Step 6 — Gate + exit report
> Run the full suite (+ the `capture` extra). Draft `/docs/reports/phase-4-plus-exit.md`: components + commit hashes, test results, coverage, and the gates — **M5** (loop recovers synthetic ground-truth finish; baseline untouched; auto-narrative gated) **and** the controls-deepening (real EVM/ES tile; portfolio reconciles; flowline; compare). List open gaps (proprietary CV → year 2; field/mobile app; 3D BIM overlay; production hardening).

### Then — back to Cowork
Paste the exit report into Cowork to verify **M5 + the controls deepening**. After this, the main remaining
arc is **production hardening → a design-partner pilot** and the **field/mobile app + 3D BIM overlay**.

---
**Notes**
- Reality capture is validated entirely on **public datasets + synthetic progress over public IFC** — no
  job site needed (ADR 0004). Live vendor capture wires in when a design partner or lab access exists.
- The loop is **forecast-only**: it never auto-rebaselines (ADR 0001); the auto-narrative always passes the
  M3 faithfulness validator + human approval (ADR 0005).
- Step 5a is a Cowork hand-off (design briefs) → Claude Design (Track B) → Claude Code integration, exactly
  as in the MVP phase.
