# ADR 0007: Progress identity model — explicit many-to-many

Status: Accepted

## Context
Physical evidence must map to the schedule graph. One activity spans many BIM elements across
zones; one element rolls into different activities over time (fabricate → install → inspect →
rework); cost codes do not align 1:1 to activity IDs. A single foreign key cannot model this.

## Decision
Persist a **first-class many-to-many mapping table** as the durable identity chain:
`element_activity_map(bim_guid, activity_id, cost_code, zone_id, weight, confidence,
effective_date, created_by)`. Element-level detections roll up to **zone/work-package** status
first (LBMS-aligned), then to activity %-complete — never raw element counts straight to the
schedule.

## Rationale
This table is the 4D/5D moat and the only sane way to support auditability and continuity.
Identity keys (IFC GUID, BCF) make it feasible and standards-bound.

## Consequences
- %-complete aggregation = Σ(weight · detected · quality) / Σ(weight), with quality
  discounting tolerance violations (defective work reduces earned credit).
- Mapping is auditable and effective-dated.

## Revisit trigger
None. Foundational for the reality loop.
