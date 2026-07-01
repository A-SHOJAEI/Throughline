# ADR 0011: Product posture — complement P6/MSP *and* author natively

Status: Accepted (autonomous build, §1 of the Throughline Autonomous Build Runbook)

## Context
Two viable postures: (a) a *complement* to Primavera P6 / MS Project — round-trip import/export/sync,
riding alongside the incumbent (the low-friction adoption wedge); or (b) a native authoring tool that
*replaces* the incumbent. The earlier phases proved the engine (CPM/SRA/EVM/RCPSP) and a usable UI;
resources for this build are unconstrained.

## Decision
**Do both.** Ship robust round-trip **import/export/sync with P6 and MS Project** (XER / MPP / P6-XML
via MPXJ) as the adoption wedge — a planner can keep their system of record and gain Throughline's
forecast/narrative/controls layer — **and** full in-app + **natural-language authoring/generation**
(create/modify activities, logic, calendars, resources; generate a draft schedule from BIM/scope). Both
paths funnel through the same deterministic core: every authored or imported or NL-proposed change passes
the structural + DCMA-14 validator and (for NL/AI proposals) the HITL gate before commit (ADR 0005/0006).

## Rationale
The complement path minimizes switching cost and is the realistic enterprise entry point; native
authoring is where the generative/AI moat (ADR-bounded) and the long-term product live. The deterministic
engine being the single domain authority (ADR 0005) means both front doors are safe by construction.

## Consequences
- Round-trip **fidelity** is a tested gate (XER/P6-XML export re-imports isomorphically — Phase B2).
- Native + NL authoring must never bypass the validator/HITL (Phase F1 contract tests).
- The product is not locked to either posture; customers can run it purely as a P6 sidecar or as the
  authoring tool of record.

## Revisit trigger
None expected; a future decision to drop one posture would be a new ADR.
