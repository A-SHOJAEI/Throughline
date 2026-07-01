# ADR 0014: Relicense to PolyForm Noncommercial 1.0.0

Status: Accepted (project-owner decision, 2026-07). Supersedes [ADR 0010](0010-license-apache-2.md).

## Context
ADR 0010 licensed the project under Apache-2.0 to maximize adoption. The project owner has since decided the
platform (and the companion research models) should be **free for research and other noncommercial use, with
commercial use reserved to a separately negotiated license**. Apache-2.0 cannot express that — it permits
unrestricted commercial use.

## Decision
Relicense the repository under the **PolyForm Noncommercial License 1.0.0** (a well-drafted, SPDX-listed
source-available license: `PolyForm-Noncommercial-1.0.0`).

- Any **noncommercial** purpose is permitted — academic research, teaching, personal study, non-profit /
  government / public-research use, and evaluation.
- **Commercial use is NOT granted** by this license. It is available by separate license — contact
  **Alireza Shojaei <shojaei@vt.edu>**.
- Apply the license via `LICENSE` (PolyForm text + a copyright/commercial-contact header + a `Required
  Notice`), a `NOTICE`, per-file SPDX headers (`SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0`), and
  `pyproject.toml` (`license = "PolyForm-Noncommercial-1.0.0"`).
- **Third-party dependencies are unaffected** and keep their own licenses. The **MPXJ (LGPL-2.1)** arm's-length
  boundary is unchanged — MPXJ is used unmodified across the JPype boundary (no static linking, no
  modification) and remains LGPL; PolyForm-NC governs only this project's own code + released weights.
- The ScanNet++ flagship model is a DITR derivative and stays **AGPL-3.0** in its own repository (unchanged).

## Rationale
PolyForm Noncommercial cleanly encodes "free for research, contact for commercial" with a standard,
legally-reviewed text, rather than a bespoke license. It keeps the work openly available and reproducible for
the research community while reserving commercial rights to the owner.

## Consequences
- The project is **source-available / noncommercial**, not OSI "open source" — docs say "source-available".
- `LICENSE`/`NOTICE`/`pyproject`/README/SPDX headers and the release-readiness test assert PolyForm-NC + the
  commercial-contact; a stray `Apache-2.0` in the licensing surface is a release-gate failure.
- Contributors and users doing commercial work must obtain a commercial license first.

## Revisit trigger
Only a deliberate relicensing decision by the owner (a new ADR). Dual-licensing for a hosted/commercial
offering is consistent with this ADR (the owner grants commercial licenses on request).
