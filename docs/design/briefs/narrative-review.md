# Design Brief — Evidence-Cited Narrative Review

## Job to be done / primary persona
**Controls Engineer / PM** (drafting) and **PM / Owner** (approving). Review the auto-drafted,
method-labeled, evidence-cited variance/delay narrative and **approve or reject it** — this screen is the
human-in-the-loop gate (ADR 0005/0009) made visible. It is what makes the AI output defensible in a claim.

## Data it MUST surface
- The narrative prose, with the **named analysis method** ("AACE 29R-03 MIP 3.7", or the SCL method).
- **Inline citations on every factual claim and number** — click a claim → an evidence panel showing the
  backing item (schedule-version diff, ProgressObservation, RFI, weather event) **and the engine value it
  reconciles to**. (No uncited claim can appear — the validator guarantees it; the UI must make that visible.)
- Status: **awaiting approval / finalized / rejected**.
- The **audit trail** (planner → retrieval → draft → validator → human-approval → finalize) and the approver.

## States
- **awaiting_approval** — the action state: prominent **Approve / Reject**.
- **finalized** — read-only, with approver + timestamp; export enabled.
- **rejected** — show the **validator failures** (why it was rejected) so it's clear the gate fired.
- **loading** — generating; **error** — failed.

## Make the AI legible (central requirement)
Every number and claim is **click-to-evidence** — make it obvious the LLM only *phrased* the narrative and
that the numbers are engine-sourced and the citations resolve to real evidence. The method label is
explicit. The human-approval action is unmistakable and is recorded in the audit trail.

## Interactions
Click a claim/number → evidence panel; **Approve** (records the approver, calls the HITL endpoint) /
**Reject**; export to PDF once finalized; "Regenerate" re-runs the pipeline (returns to awaiting_approval).

## Out of scope
Editing the narrative prose directly (MVP is approve/reject only); NL schedule authoring; bulk/portfolio
narratives (later).
