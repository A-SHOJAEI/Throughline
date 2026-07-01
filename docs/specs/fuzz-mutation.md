# Component: V3 — Fuzzing (Hypothesis) + mutation testing (mutmut, CI lane)

## Purpose
Prove the tests **bite** and the safety-critical guardrails hold under adversarial random input (runbook §7
V3). Two halves, split by platform:
- **Hypothesis fuzzing (NOW, cross-platform):** aggressive property-based fuzzing of the safety-critical
  surfaces — the **authoring** gated-mutation guardrail (no random op batch corrupts or commits-unvalidated
  the schedule), the **LLM/copilot** faithfulness + parse robustness (no random draft surfaces an
  uncited/invented number; the vLLM JSON parser never crashes on arbitrary text), and the **parsers** (no
  hang/unsafe crash on malformed input). Hypothesis is the property-based fuzzer; it finds crashes +
  contract violations and is already a dev dep.
- **mutmut mutation testing + atheris native fuzzing (Linux CI lane, blocker-logged):** `mutmut` 3.x
  **requires WSL on Windows** (issue #397) and `atheris` **cannot build on Windows** (libFuzzer/Clang) — so,
  exactly like the GPU lane, they run on a Linux CI runner. This component **commits the `[tool.mutmut]`
  config** (paths = the correctness-critical modules; runner = the fast test subset) + an **atheris
  fuzz-target stub**, and logs the lane in `BLOCKERS.md` with the target mutation-score gate. The score is
  pinned to the **achieved** number on first CI run, never aspirational.

## Behavior / interface
- **`tests/fuzz/test_fuzz_guardrails.py`** (Hypothesis, `@settings(max_examples=...)`):
  - **authoring zero-bypass / no-corruption:** for a random batch of edit ops (valid + malformed, drawn
    from the op vocabulary over a chain project), `propose` then `approve` leaves the live project a **valid
    DAG with all durations > 0** and unchanged-unless-(validated ∧ approved); a rejected proposal never
    mutates; a direct-write attempt never commits. The invariant: **no random input corrupts the schedule
    or commits past the gate.**
  - **copilot faithfulness under fuzz:** for random `CopilotDraft`s (arbitrary claims: random fact_key /
    value / citation_id, random proposed_writes), `copilot.handle` surfaces **only** claims that reconcile
    to an engine fact AND resolve a citation; `faithful` is False whenever any claim is invented/uncited;
    nothing commits.
  - **vLLM parser robustness:** `llm._parse` on arbitrary text / arbitrary JSON never raises — it degrades
    to an empty/partial draft (the faithfulness gate is the net).
  - **parser robustness:** `rcpsp.parse_psplib` / the importer on malformed/truncated input raise a clean
    error (no hang, no unhandled crash that leaks internals).
- **`pyproject.toml` `[tool.mutmut]`** — `paths_to_mutate` = `src/scheduling_platform/{cpm,dcma,evm,sra,
  bayes,reforecast,authoring}.py` (+ as the lane scales); the runner uses the fast functional subset. A
  `mutation` extra installs `mutmut`. **`tests/fuzz/atheris_targets.py`** — an atheris fuzz-target for the
  parsers (guarded `import atheris`; only run on the Linux lane).
- **`BLOCKERS.md`** — log mutmut (WSL/Linux) + atheris (Linux libFuzzer) as the mutation/fuzz CI lane, with
  the committed config + the achieved-score-pinning rule.

## Tests to write FIRST
- The Hypothesis fuzz tests above. Each asserts an **invariant under many random examples**; if Hypothesis
  finds a counterexample (a real crash / bypass / corruption), that is a defect to FIX (the value of V3) —
  not a test to weaken.
- A meta-check that the `[tool.mutmut]` config exists and names the correctness-critical modules.

## Definition of done
Hypothesis fuzzing of the authoring guardrail, the copilot faithfulness gate, the vLLM parser, and the
engine parsers passes (or any counterexample found is fixed) — proving no random input corrupts the
schedule, commits past the gate, or surfaces a fabricated number; the existing suite stays green; coverage
not regressed. The mutmut config + atheris target are committed and the Linux mutation/fuzz lane is
blocker-logged with the achieved-score-pinning rule (run on CI, not fabricated here). V2 (broaden backtest)
+ V4 (reproducibility lane) sequence after.
