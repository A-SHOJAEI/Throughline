# ADR 0010: License — Apache-2.0

Status: **SUPERSEDED by [ADR 0014](0014-relicense-polyform-noncommercial.md)** — the project owner
relicensed to the PolyForm Noncommercial License 1.0.0 (2026-07). The Apache-2.0 decision below is
retained as the historical record of the original choice.

## Context
The build is heading to a top-notch open-source release. The license choice governs adoption,
contribution, and patent posture, and must be compatible with the dependency stack — notably
**MPXJ (LGPL-2.1)**, Open3D (MIT), OR-Tools (Apache-2.0), NumPy/SciPy (BSD), FastAPI/Starlette
(MIT), PyTorch (BSD-style) — and with any trained-model-weight terms derived from public datasets.

## Decision
License the project under **Apache-2.0**. Apply `LICENSE`, a `NOTICE` file, and per-file SPDX
headers (`SPDX-License-Identifier: Apache-2.0`). The **MPXJ LGPL boundary** is respected by *dynamic*
use of an unmodified library across the JPype boundary (no static linking, no modification) — documented
in the dependency report and `NOTICE`. Trained weights are released under terms that respect their
training datasets' licenses; the **redistributable default weights prefer synthetic-from-BIM training**
so they carry no upstream dataset restriction. Each model ships a model card stating its data + license.

## Rationale
Apache-2.0 maximizes adoption, grants an explicit patent license (valuable for a claims-grade product),
and is compatible with the whole dependency tree. LGPL dependencies remain LGPL and are used at arm's
length; that does not impose copyleft on this codebase.

## Consequences
- `E1` (release) generates a license/dependency/data report that must show **zero unresolved conflicts**.
- Weights derived from restrictively-licensed datasets (e.g. ScanNet) are documented per model and may be
  excluded from the redistributable default; synthetic-trained weights are the key-free default.

## Revisit trigger
Only a deliberate relicensing decision (a new ADR). Dual-licensing for a hosted offering, if ever, is a
separate future ADR and does not change the OSS license.
