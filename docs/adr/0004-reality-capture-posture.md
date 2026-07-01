# ADR 0004: Reality-capture posture — integrate, validate on public data

Status: Accepted

## Context
Reality-capture (360/LiDAR/drone) and progress CV are commoditizing (OpenSpace, Doxel,
Reconstruct, Buildots). The defensible value is the mapping-to-schedule + reforecast +
narrative layer, not the cameras. We also currently have public data only and no live site.

## Decision
At MVP, **integrate the progress signal via partner APIs** and own the differentiator: the
element↔activity↔cost↔zone mapping, Bayesian re-forecast, and evidence-cited narrative.
**Validate the loop on public data**: public Scan-to-BIM/point-cloud datasets for
registration/detection accuracy, plus **synthetic progress streams over public IFC models**
to prove the reforecaster recovers known ground-truth finish. Build proprietary CV only in
year 2+.

## Rationale
Capture is commoditized; the controls brain is the moat. Public datasets + synthetic
progress prove the math without site access.

## Consequences
- Phase 4 needs no job site to reach its gate.
- Live vendor integration is wired but exercised against recorded/sample captures until a
  design partner or lab capture access exists.

## Revisit trigger
Build proprietary CV when (a) a customer's data volume justifies training, or (b) vendor API
throughput/cost becomes the bottleneck.
