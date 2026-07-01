# ADR 0008: Test-Driven Development is the build discipline

Status: Accepted

## Context
Correctness and auditability dominate this domain. The build must be provably correct, not
just plausibly working.

## Decision
**No component is implemented before its test suite exists and is committed.** Six test layers
apply: golden/oracle, property-based (Hypothesis), public-benchmark regression (PSPLIB),
statistical calibration (Brier/CRPS on public projects), CV/geometry gates, and contract/audit
(provenance, baseline-immutability). Tests are committed RED first, then implementation makes
them green; tests are never weakened to pass. CI gates merges on any red layer, and benchmark
gaps + calibration scores are recorded so regressions are visible. Mutation testing on the CPM
kernel and DCMA validator proves the tests bite.

## Rationale
Tests-first is the only way to make "done" objective in a claims-grade system, and the safety
net (tests committed separately) catches an agent that tries to edit a test to pass.

## Consequences
- Every spec in `/docs/specs/` names its test cases and the public dataset that validates it.
- Coverage on core modules (schema, CPM kernel, risk engine, mapping layer) must be >= 90%.

## Revisit trigger
None. This is the working agreement.
