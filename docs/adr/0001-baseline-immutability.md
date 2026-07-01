# ADR 0001: Baseline immutability & authoring/observation separation

Status: Accepted

## Context
This is a claims-grade system. Under AACE 29R-03, delay entitlement depends on comparing
an untouched as-planned baseline to as-built reality. If forecasts or field observations
silently mutate the baseline, the comparison — and any dispute defense — is destroyed.
All three foundation reports agree this is the first non-negotiable decision.

## Decision
Approved **baselines are immutable**. Forecast scenarios and field observations NEVER
overwrite an approved baseline. Re-baselining is an explicit, logged, multi-approval event.
Authoring/control entities (Activity, Relationship, Calendar, BaselineVersion,
ForecastVersion) are stored separately from observation/evidence entities
(ProgressObservation, detections). One never overwrites the other; instead we persist the
transformation explaining how an observation informed a forecast change.

## Rationale
Auditability and legal defensibility outweigh convenience. Separating authoring from
observation is the difference between an auditable system and a black box.

## Consequences
- A contract test must fail any code path that mutates an approved baseline.
- Re-baseline requires N approvals (enforced by test).
- Every forecast change is traceable to the observations that drove it.

## Revisit trigger
None. This is foundational.
