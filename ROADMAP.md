# Roadmap

Honest status — what's done, what's deferred, and what needs external inputs.

## Done (validated, dual-gated)
- **Deterministic core:** CPM kernel + working calendars/constraints, DCMA-14, EVM/Earned-Schedule,
  RCPSP/MRCPSP + Pareto optioneering. Public-benchmark + oracle validated (PSPLIB gap 0; Lipke ES exact).
- **Risk/forecast:** SRA Monte-Carlo + Bayesian priors; NYC held-out P80 coverage 0.798.
- **Reality-capture loop (M5):** ingest → map → human-review → re-forecast; scan→BIM registration; a
  synthetic-trained 3D-seg baseline (mIoU 0.2459).
- **Generative/AI:** NL authoring, BIM→schedule generation, copilot — all gated through the deterministic
  validator + HITL; cited delay narratives.
- **Product:** FastAPI + React/TS workspace.
- **Hardening:** durable persistence (authoring/baselines/progress/forecasts survive restart on Postgres);
  Phase V validation (reproducible EVIDENCE, fuzzing, reproducibility lane); Phase D security (supply-chain,
  app-security incl. authz-fuzz, data-protection + erasure, scale to 100k).

## In progress / needs external inputs
- **GPU lane (event-driven on datasets/results):** train the 2D/3D CV models on real data (S3DIS/ScanNet/
  HBD/SLABIM) to **beat the 0.2459 synthetic baseline**; scan-vs-BIM %C-RMSE on SLABIM; wire the trained
  classifier into the M5 loop (G5); GNN duration priors (F3). See `GPU_TRAINING.md`.
- **Deploy lane:** the 50–100k concurrent-HTTP load run; container/trivy scans on the runner.
- **Forecast backtest V2:** broaden calibration to ≥2 independent public sources (data-gated).

## Post-launch (non-blocking)
- Real-site field validation of the CV models + forecast calibration.
- Third-party pen-test + SOC 2/ISO; Postgres row-level-security (defense-in-depth).
- Multi-replica progress concurrency (per-request DB reads); live capture + 3D overlay + field app (G6).

Issues labeled **good first issue** are a fine place to start. See `CONTRIBUTING.md`.
