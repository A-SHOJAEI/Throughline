# Phase 0 — Claude Code prompt pack (run in order)

Paste each prompt into Claude Code, in sequence. Wait for the tool to commit (and for tests to
go green) before moving on. Tests are always committed **separately and first**. If anything is
ambiguous, stop and bring it back to Cowork rather than letting Claude Code improvise.

### Step 0 — Bootstrap the environment & confirm the rules (no application code)
> You're in the project repo. Do these setup tasks in order, then confirm the rules. Do NOT write any application code or tests yet — only environment setup.
>
> 1. **Git:** If this folder isn't already a git repo, run `git init`. Stage everything and make the first commit: `chore: phase-0 scaffolding`.
> 2. **Python env:** Create and activate a virtual environment (`python -m venv .venv`, then activate it), then run `pip install -e ".[dev]"`. Confirm that `pytest`, `hypothesis`, and `mpxj` import successfully; report versions.
> 3. **Java check (MPXJ needs it):** Run `java -version`. If Java 11+ is present, note the version. If it's missing or older, STOP and give me the exact install command for my OS (e.g., Temurin/OpenJDK 17) — do NOT attempt a system-wide install yourself.
> 4. **Fixtures:** Create `tests/fixtures/` if absent and download the public sample schedules from `/docs/specs/import-mpxj.md`:
>    - Clone or download the **MPXJ sample files** from https://github.com/joniles/mpxj into `tests/fixtures/mpxj-samples/` — its test resources contain XER, MPP, P6 XML and more, and are the richest, most reliable fixture source.
>    - Download the **buildingSMART IFC samples** from https://github.com/buildingSMART/Sample-Test-Files into `tests/fixtures/ifc/`.
>    - For the PlanAcademy, NAVFAC (cpm-ss), and Engineering-Community XER links, try to fetch them; if a link returns an HTML page or needs a form/button rather than serving a file, do NOT guess — list exactly which ones I must download manually and the folder to drop them in.
>    - Print a manifest of everything that landed in `tests/fixtures/`.
> 5. **Confirm the rules:** Read `CLAUDE.md`, `.claude/rules/tdd-workflow.md`, and every file in `/docs/adr/`. Summarize the non-negotiable rules back to me in five bullets so I can confirm you've internalized them.
>
> Give a short pass/fail status for each of the five tasks. Do not proceed to Step 1 until I confirm.

### Step 1 — Schema tests, RED
> Read `/docs/specs/canonical-schema.md` and the ADRs. Write ONLY the tests for the canonical data model in `/tests/schema/` — golden, property-based (Hypothesis), contract/audit (baseline immutability, provenance NOT NULL, one-query provenance, authoring/observation separation), and the Alembic reversibility test. Do NOT write any models or implementation. Run `pytest` and confirm they fail for the right reason. Then commit the tests alone: `test(schema): add failing tests per spec`.

### Step 2 — Schema implementation, GREEN
> Enter plan mode (Shift+Tab) and propose the SQLAlchemy 2.0 models + initial Alembic migration that will satisfy `/tests/schema/` and `/docs/specs/canonical-schema.md`. Wait for my approval. Then implement in `/src/`. Do NOT modify the tests. Iterate until `pytest` is green and the bulk-insert benchmark holds. Commit: `feat(schema): implement canonical model to pass spec`.

### Step 3 — Review the schema
> Use the `code-reviewer` subagent to verify coverage ≥ 90% on the schema module and that no committed test was weakened. Report the checklist.

### Step 4 — Import tests, RED
> Read `/docs/specs/import-mpxj.md`. Check `/tests/fixtures/` and tell me which public fixtures are missing (don't fetch them yourself now). Then write ONLY the importer tests in `/tests/import/` — golden, round-trip fidelity, property, calendar fidelity, and edge cases. Do NOT implement. Confirm RED, then commit: `test(import): add failing tests per spec`.

### Step 5 — Import implementation, GREEN
> Enter plan mode and propose the MPXJ-backed importer/exporter (via the `mpxj` Python package; assume a JRE 11+ is installed). After I approve, implement in `/src/` until `/tests/import/` is green, including lossless round-trip on every fixture. Do NOT modify the tests. Commit: `feat(import): implement MPXJ import/export to pass spec`.

### Step 6 — Phase-0 gate
> Run the full suite and the benchmarks. Then draft `/docs/reports/phase-0-exit.md` using the Phase Exit / QA Report template from the playbook: components delivered (with commit hashes), test results, coverage, and the gate check (lossless import of all fixtures; Alembic reversible; baseline immutability contract test passing). List any open gaps.

### Then — back to Cowork
Paste the exit report (and the test/benchmark/coverage numbers) into Cowork and ask me to verify against the gate and write Phase 1's component specs (CPM kernel + DCMA-14 validator). That starts the next cycle.

---

**Notes**
- Step 0 now handles environment setup (git, deps, Java check, fixtures). If you'd rather do it by hand: `python -m pip install -e ".[dev]"` and ensure a JRE 11+ is on PATH for MPXJ.
- The `PostToolUse` hook runs `pytest` after each edit — expect quick feedback in-loop.
- If Claude Code ever proposes editing a test to make code pass, decline and re-prompt: "Fix the implementation; do not modify the committed tests."
