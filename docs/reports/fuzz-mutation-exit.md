# V3 Exit Report — Fuzzing (Hypothesis) + mutation testing (mutmut/atheris, Linux CI lane)

Phase V, component V3 (runbook §7). Prove the tests **bite** and the safety-critical guardrails hold under
adversarial random input. Split by platform: the cross-platform Hypothesis fuzzing is delivered + green now;
mutmut mutation testing and atheris native fuzzing are committed as config + targets and run on the Linux CI
lane (both are Windows-incompatible — verified, see below). Strict TDD; dual self-review, with the verifier
tasked to BREAK the central guardrail claim.

## What changed
- **`tests/fuzz/test_fuzz_guardrails.py`** (25 tests) — Hypothesis property/fuzz over the safety-critical
  surfaces, each asserting an invariant under many random examples:
  - **authoring zero-bypass / no-corruption** (200 examples): a random batch of valid+malformed edit ops
    over a chain project, `propose`→`approve`, leaves the live project a valid DAG with all durations > 0,
    unchanged-unless-(validated ∧ approved ∧ no proposed_writes); rejected/propose paths never mutate
    (duration-inclusive snapshot).
  - **copilot faithfulness** (200 examples): random `CopilotDraft`s — only claims that reconcile to an engine
    fact AND resolve a citation are surfaced; `faithful` flips False on any invented/uncited claim; nothing
    commits.
  - **vLLM parser robustness**: `_parse` on arbitrary text + arbitrary JSON (keyed at the real schema fields)
    + a parametrized battery of hostile payloads — must degrade, never raise.
  - a **`[tool.mutmut]` config meta-check** asserting the correctness-critical modules are targeted.
- **`src/scheduling_platform/llm.py`** — TWO real crash defects found by the fuzzing and fixed (impl only,
  no test weakened): `_parse` coerces the three list fields via `_aslist` and guards `(ValueError, TypeError,
  RecursionError)`; `_parse_edit` looks up `op` only when it is a `str`. See "Findings" below.
- **`pyproject.toml`** — a `mutation` extra (mutmut) + `[tool.mutmut]` (paths = cpm/dcma/evm/sra/bayes/
  reforecast/authoring; runner = their fast golden/contract subset). **`tests/fuzz/atheris_targets.py`** — a
  libFuzzer raw-byte target for the parsers (guarded import; Linux-lane only).
- **`BLOCKERS.md`** — the mutmut+atheris Linux/CI lane logged with the achieved-score-pinning rule.

## Findings — the fuzzing bit (the point of V3)
The verifier, attacking the claim "no input can crash the vLLM output parser," found **two genuine defects**,
both reachable by a hostile (or malfunctioning) served model and the first reachable by the committed fuzz
strategy itself:
1. **`_parse` raised `TypeError` on a non-list field** — `obj.get("claims") or []` keeps a truthy non-list
   (e.g. `{"claims": 1}`), then iterates it. Same for `proposed_edits` / `proposed_writes`. Also a too-large
   int literal raised `ValueError` and deep nesting raised `RecursionError`, both uncaught.
2. **`_parse_edit` raised `TypeError` on an unhashable `op`** — `table.get(d.get("op"))` with
   `{"proposed_edits":[{"op":["a"]}]}` makes `dict.get` fail on the unhashable list key.
Both were fixed at the implementation, and the committed tests now catch every variant **deterministically**
(proven RED against each pre-fix implementation via `git stash`, then GREEN). A clean third falsification
pass (static analysis + 8016 zero-raise fuzz iterations) confirmed no remaining raise: the six edit
dataclasses are plain frozen dataclasses with no `__post_init__`/validators, so `cls(**kwargs)` can only
raise `TypeError`, which is caught — `_parse` is now total over arbitrary `str`.

## Mutation/atheris — honest Linux-lane deferral (verified, not fabricated)
- **mutmut 3.5** installs but prints *"To run mutmut on Windows, please use the WSL"* (native Windows
  unsupported, boxed/mutmut#397) — confirmed on this host.
- **atheris** fails to build a wheel on Windows (libFuzzer/Clang) — confirmed absent.
- Both are committed as config + a target and run on the GPU/CI **Linux lane** (the same lane as the GPU
  model evals). The **mutation-score gate is pinned to the ACHIEVED number on the first Linux-lane run, then
  non-regression** — never an aspirational number. No fabricated mutation score appears anywhere. The
  cross-platform Hypothesis half (above) is the substantive V3 deliverable today.

## Acceptance / results
- **Hypothesis guardrail fuzzing:** ~700 examples across authoring/copilot/parser invariants — **no
  counterexample** for (a) schedule-corruption / gate-bypass and (b) copilot faithfulness; (c) parser-crash
  was falsified, **fixed**, and re-confirmed clean.
- **Non-vacuousness (verifier-measured):** authoring `committed` branch fired ~2% (79/80 with non-empty op
  batches; a 200k brute force gave 39,871 commits, **0 corrupt**); copilot surfaced ≥1 faithful claim in 12
  examples and the unfaithful-flip branch fired 5,421× — both meaningful branches genuinely exercised.
- **Suite:** **540 tests collected (not benchmark), full suite exit 0** (all passing; fuzz file 25/25).
  No committed test weakened.

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — the four Hypothesis invariants are meaningful and
  non-vacuous; the `[tool.mutmut]` config is valid and targets the right modules with real runner dirs; the
  atheris target is correct + guarded; the BLOCKERS deferral is honest with the score-pinning rule. Two NITs,
  **both addressed**: NIT1 (no-mutation snapshot now includes durations); NIT2 (JSON fuzz now keys at the
  real schema fields + hostile-payload cases, reaching the non-list/drop branches).
- **verifier (falsification):** pass 1 **FALSIFIED** (parser TypeError) → fixed; pass 2 **FALSIFIED** (deeper
  unhashable-op) → fixed; pass 3 **GATE HOLDS** (8016 zero-raise inputs + static proof). Attacks on authoring
  zero-bypass, no-corruption, and copilot faithfulness all **SURVIVED** every pass (including a forged
  `ValidationReport(ok=True)` wrapping a cycle — rejected by `approve`'s TOCTOU-safe re-validation).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.** Treated each
  FALSIFIED as a non-pass and re-gated after fixing the implementation.

## Open / sequenced (remaining Phase V)
- **V2** broaden the forecast backtest to ≥2 independent public sources (partly data-gated).
- **V4** reproducibility lane (CI runs `make validate` from scratch; weight checksums + model cards).
- **Linux lane (CI):** run mutmut to pin the achieved mutation score (non-regression) + the atheris targets.

**Gate: V3 (fuzzing + mutation-testing setup) — PASS.** The fuzzing earned its keep — it found and fixed two
real parser-crash defects before release.
