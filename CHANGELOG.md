# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and the project aims to follow Semantic Versioning.

## [Unreleased]
### Added
- Deterministic engine: CPM + working calendars/constraints, DCMA-14, EVM/Earned-Schedule, RCPSP/MRCPSP +
  Pareto optioneering.
- Risk/forecast: SRA Monte-Carlo + Bayesian priors (NYC held-out P80 coverage 0.798).
- Reality-capture loop (M5): progress ingestion + element↔activity↔zone mapping + human review + re-forecast;
  scan→BIM registration; synthetic-trained 3D-seg baseline (mIoU 0.2459) + the real-data loaders.
- Perception models (real data, integrated + pinned + reproducible): real S3DIS 3D-seg 0.7384, Rohbau3D
  18-class 0.5840 (first published Rohbau3D segmentation), SLABIM scan↔BIM door 0.708 / column 0.897 (vs
  FM-Fusion), HBD 2D 0.5198, S2DS defect-seg 0.8436 (beats the 16-method field by +0.18), dacl10k bridge
  defect 0.4758 (breadth; beats baseline 0.414, short of the 0.51 closed-challenge SOTA). Extended the IFC
  class vocabulary (+8 construction classes, original ids frozen). Trained weights live on the GPU box /
  registry (git-ignored); only cards + metrics + checksums are committed.
- Defect → quality → human-gated rework (ADR 0013): a detected defect downgrades earned credit and becomes a
  ReworkProposal that is NEVER auto-applied (no confidence bypasses the gate); an approved proposal adjusts
  the forecast only, never the baseline. CV stays out of the engine via the `detect_bridge`/`defect_bridge`
  seams (ADR 0004). End-to-end showcase: `scripts/demo_capture_loop.py` + committed snapshots.
- Generative/AI (all gated): NL schedule authoring, BIM→schedule generation, copilot, cited delay narratives.
- Product: FastAPI surface + React/TS workspace.
- Durable persistence: authoring/baselines/progress/forecasts survive a restart on Postgres, with per-tenant
  export + right-to-erasure.
- Validation (Phase V): reproducible EVIDENCE report + `make validate`, Hypothesis fuzzing of the safety
  guardrails, the reproducibility lane.
- Security (Phase D): supply-chain (pip-audit/pnpm-audit/SBOM/trivy), app-security (headers/CORS/limits +
  authorization-fuzz + bandit/semgrep/CodeQL), data-protection (tenant isolation + erasure), scale to 100k.
- PolyForm Noncommercial 1.0.0 license (research-free; commercial by contact shojaei@vt.edu), NOTICE, per-file SPDX headers; CONTRIBUTING / SECURITY / CODE_OF_CONDUCT / ROADMAP.

### Notes
- Pre-release. Real-site field validation of the CV/forecast models is post-launch. The 3D-seg mIoU 0.2459 is
  a synthetic-only baseline that real-data training must beat (achieved numbers pinned, never aspirational).
