# Contributing

Thanks for considering a contribution. This is a **claims-grade** project — correctness, auditability, and
test discipline matter more than speed.

## How we build (strict TDD)
1. Read the component spec in `docs/specs/` and the relevant ADRs in `docs/adr/`. **Don't re-decide what an
   ADR already settled** — propose a new ADR instead.
2. Write the tests FIRST (golden / property / benchmark / contract, as the spec names), commit them while
   they fail (RED), then implement to green. **Never weaken a test to make it pass** — fix the implementation.
3. A component is done only when: the functional suite is green (`pytest -m "not benchmark"`), perf budgets
   hold, coverage on core modules ≥ 90%, and the spec's definition-of-done is met. Larger work is reviewed by
   an independent reviewer + an adversarial falsification pass before it's declared done; the result is
   written up in `docs/reports/<component>-exit.md` with real numbers.
4. Honor the **honesty rules** (`docs/honesty.md`) and the non-negotiable domain rules in `CLAUDE.md`
   (baseline immutability, the LLM-never-writes-the-schedule rule, provenance).

## Setup
```bash
pip install -e ".[dev]"          # engine + API + test deps (Docker needed for the Postgres testcontainer)
pytest -m "not benchmark" -q
ruff check src tests scripts
cd ui && pnpm install && pnpm test    # the React/TS workspace
```
Optional extras: `.[import]` (MPXJ/IFC), `.[capture]` (Open3D), `.[capture-ml]` (torch — GPU lane),
`.[security]` (scanners), `.[mutation]` (mutmut, Linux). GPU model training: see `GPU_TRAINING.md`.

## Commits & PRs
- Small, reviewable commits; tests committed separately from implementation.
- All commits are signed-off under the DCO; PRs run the CI lanes (tests, security, reproducibility, CodeQL).
- Be explicit about what your change validates and on what data (no overclaiming).

## License
By contributing you agree your contribution is licensed under the PolyForm Noncommercial License 1.0.0 (the project license; commercial use is by separate license — contact Alireza Shojaei <shojaei@vt.edu>). See `LICENSE`.
