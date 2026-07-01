<!-- Thanks for contributing! See CONTRIBUTING.md (strict TDD + the honesty rules). -->

## What & why

## Checklist
- [ ] Tests written FIRST and committed RED, then implemented to green (no test weakened to pass).
- [ ] `pytest -m "not benchmark"` green; coverage on touched core modules ≥ 90%.
- [ ] `ruff check` clean; UI changes have `pnpm test` green.
- [ ] Honors the domain rules (baseline immutability, LLM-never-writes-the-schedule, provenance) and the
      honesty rules (no overclaiming; numbers stated with the data they're on).
- [ ] If it changes a recorded decision, a new ADR is included (didn't re-decide an existing one).
- [ ] Docs / model card / EVIDENCE updated if behavior or a validated number changed.

## Validation
What does this prove, and on what data?
