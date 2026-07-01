# Component: Evidence-Cited Delay/Variance Narrative Generator  (Roadmap Phase 5 / M3, §5.4)

## Purpose
The M3 headline and the platform's explainability differentiator: auto-drafted, **method-labeled,
evidence-cited** variance/delay narratives. The LLM synthesizes prose over **deterministic facts** —
it never invents a number, date, or citation (ADR 0005). This automates the report controls engineers
dread and the first-pass delay narrative that forensic consultants bill $400–800/hr to write.

## Behavior / interface
- Inputs (all from the deterministic engines + RAG): baseline-vs-current-vs-actual diff (`cpm`),
  SRA forecast (P50/P80 + driver attribution), DCMA/GAO health, EVM + Earned Schedule, retrieved
  evidence (`rag`), and the chosen analysis method (an **AACE 29R-03 MIP** and/or an **SCL D&D method**).
- Output: a structured narrative that (a) **names the method** ("MIP 3.7 Modeled/Additive/Multiple-Base,
  per AACE RP 29R-03"); (b) cites **every factual claim** to a resolvable evidence id (schedule version,
  ProgressObservation, RFI, weather event); (c) sources **every number** from an engine output — the LLM
  may phrase but not compute; (d) requires explicit **human approval** before it is final.
- Numbers + citations are injected from the engines; a deterministic validator confirms the LLM did not
  alter, invent, or drop them.

## Locked decisions that apply
ADR 0005 (LLM is a synthesis/formatting layer, never authoritative; deterministic validation gate),
ADR 0006 (AACE/SCL methods are first-class output formats), ADR 0001 (reads versions, never mutates),
ADR 0008 (TDD).

## How we TDD an LLM component — test the CONTRACT, not the prose
The narrative wording will vary; the **facts must not**. Tests assert structural/factual invariants and
run against a **stubbed/recorded LLM** in CI for determinism; a separate nightly eval exercises the real
model. Asserting exact prose is forbidden.

## Tests to write FIRST
- **contract / faithfulness (headline, gated):** extract every number in the generated narrative and
  reconcile it to an engine-produced value — **zero numbers may be un-traceable (no invention)**; every
  citation id must resolve via the RAG layer; the named method must match the analysis actually run;
  required sections present. **Hallucination rate = claims failing number/citation reconciliation = 0.**
- **golden:** for a fixed scenario + recorded LLM output, the narrative's asserted facts + citations
  equal the expected set; a tampered fixture (an injected wrong number) is **rejected** by the validator.
- **property (Hypothesis over synthetic scenarios):** for any scenario, the validator rejects any
  narrative containing a number not traceable to the engines or a citation that doesn't resolve; an
  approved narrative always carries the method label + evidence links.
- **contract:** a narrative cannot be marked final without the human-approval step (enforced).
- **eval (nightly, non-gating):** a ~200-task gold set against the real model — report faithfulness,
  hallucination rate, and human-preference; tracked, not CI-gating.

## Public data for validation
Synthetic scenarios + a hand-authored gold set; the deterministic engine outputs are the ground truth
for every number. No external data required.

## Performance budget
A monthly-report narrative for a 10k-activity project drafts within an interactive budget (the heavy
work is the engines, already budgeted; the LLM call is bounded and cached by scenario hash).

## Definition of done
Zero invented numbers / unresolved citations on the golden + property sets; correct method labels;
human-approval enforced; nightly eval metrics recorded. Coverage ≥ 90%. **Gate = Milestone M3.**
