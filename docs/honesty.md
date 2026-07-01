# Honesty rules

The claims discipline for this project. These are non-negotiable and apply to the README, model cards, docs,
the UI, and any external communication.

1. **State exactly what is validated, on what data, with the achieved number.** No vendor-style "up to X%
   faster / Y% savings" claims. If a metric is on synthetic data, say so; if it's a held-out public-data
   number, name the dataset and the split.
2. **Pin achieved numbers, never aspirational ones.** A model's gate is the number it actually scored on its
   held-out set (recorded in `metrics.json` + `docs/models/REPRODUCIBILITY.json`), enforced non-regression.
   The synthetic 3D-seg baseline (mIoU 0.2459) is explicitly a floor that real-data training must beat.
3. **AI is decision-support a human signs off — never an autonomous expert.** Nothing the LLM/agent proposes
   is applied to the authoritative schedule without passing the deterministic validator AND a human approval
   gate (ADR 0005). The LLM has no write path to the schedule.
4. **Delay narratives name their forensic method and cite evidence.** A narrative states its method (e.g.
   AACE RP 29R-03 MIP) and every number must reconcile to an engine fact with a resolving citation, or the
   narrative is rejected (faithfulness gate).
5. **Ship a model card for every trained model** — datasets, achieved metrics, intended use, limitations,
   license. Real-site field generalization is future work and is labeled as such.
6. **Report outcomes faithfully.** If a gate isn't met, say so with the real number; if a step is deferred
   (deploy lane / GPU lane), log it in `BLOCKERS.md` — never fabricate a number or silently weaken a gate.
