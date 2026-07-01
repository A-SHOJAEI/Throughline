# ADR 0013: Defect → quality → human-gated rework (never auto-applied)

Status: Accepted

## Context
The reality-capture loop now carries a *quality* signal: a defect-segmentation model
(`capture2d-defect-*`, ADR 0004) can flag a per-element defect (crack, spalling, corrosion, …) with a
severity, and `capture.detect` downgrades such an element to `INSTALLED_DEFECTIVE` with an earned-credit
multiplier `quality ∈ [0,1)`. A defect on installed work usually means **rework** — some of the completed
work must be redone — which moves cost and the finish date. Letting a perception model silently reduce a
schedule's progress, or silently inject rework effort, would be exactly the unauditable, claims-fragile
behaviour ADR 0001/0005 exist to prevent.

## Decision
A detected defect produces a **ReworkProposal** — a structured, provenance-bearing *evidence/proposal*
entity — and **nothing else happens automatically**.

1. **Always human-gated.** A rework proposal is NEVER auto-applied, regardless of model confidence. Unlike a
   high-confidence progress observation (which `progress.ingest` may auto-accept), rework is a scope/quality
   judgement with contractual and cost consequences, so it *always* requires explicit human approval
   (`proposed → approved | rejected`). There is no confidence threshold that bypasses the gate.
2. **Forecast-only effect.** An *approved* rework proposal affects the **re-forecast only**: it discounts the
   affected activity's *forecast* %C to `pct × quality` (the lost earned-credit fraction `1 − quality` is the
   work to redo), so the existing remaining-work machinery (`reforecast`) re-times the finish. It does **not**
   mutate the approved baseline (ADR 0001 — re-baselining stays a separate governed multi-approval event) and
   does **not** overwrite the observed progress %C (the "what was built" evidence is preserved; the discount
   is applied in a read-only adjusted view).
3. **Deterministic mapping.** `rework_fraction = 1 − quality` is computed deterministically from the
   detection. The LLM may draft the human-readable rationale/narrative but never authors the proposal's
   numeric schedule impact (ADR 0005).
4. **Full provenance (ADR 0007).** Every proposal carries `(bim_guid, activity_code, defect_class, severity,
   quality, rework_fraction, confidence, model_version, provenance_uri)`, so "why is there rework here?" is
   answerable from the single row. Proposals are append-only evidence and reference activities by value.

## Rationale
Rework is where a perception error is most expensive and least forgivable — so it gets the strictest gate,
not the loosest. Routing it through the same human-approval discipline as the LLM authoring path keeps the
authoritative schedule deterministic and defensible, while still automating the *detection* and the
*proposal* that save the planner time. The forecast-only effect means a wrong proposal is fully reversible
(reject it) and never corrupts the contractual baseline.

## Consequences
- A new `rework` module owns the proposal lifecycle + the read-only forecast adjustment; `reforecast`
  consumes a rework-adjusted actuals map and is otherwise unchanged.
- Approved rework is surfaced in the variance narrative as an explicit, attributed driver of the slip.
- "Rework auto-applied without approval" must fail a contract test; an approved proposal must never alter
  the baseline or the stored observed %C.

## Revisit trigger
None for the gate (always-human-approved is a hard rule). The severity→rework_fraction mapping may be
refined per defect class / trade once field-calibrated, but only as a deterministic, documented function.
