# ADR 0006: Compliance & quality are first-class

Status: Accepted

## Context
Construction controls is conservative and litigious. Trust is earned through recognized
standards, not novel AI.

## Decision
Wire compliance in from day one: **DCMA-14 validator on every schedule save** (fixed canonical
thresholds), **GAO 10 best practices** as the "schedule health" frame, **AACE 29R-03 MIPs**
and **SCL Delay-&-Disruption methods** as first-class output formats, and **Earned Schedule
(Lipke)** alongside EVM.

## Rationale
These are how the product earns credibility with schedulers, controls engineers, owners, and
in disputes. They are table stakes, not polish.

## Consequences
- DCMA-14 thresholds are tested against published values.
- EVM/ES math is validated against Lipke's public worked examples.
- DCMA-14 is treated as a hygiene baseline, not proof of quality (its thresholds lack
  statistical justification — pair with GAO practices).

## Revisit trigger
Add contract-specific frameworks (FAR/NEC4/FIDIC) as configurable templates when customers
require them.
