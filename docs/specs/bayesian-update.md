# Component: Bayesian Duration Updating (Normal-Inverse-Gamma)  (Roadmap Phase 2, §7.3)

## Purpose
Continuously update activity-class duration priors from observed productivity using the
Normal-Inverse-Gamma conjugate update in log-space (closed form, no MCMC at runtime), then feed the
posterior-predictive into Monte Carlo. This is what makes the forecast *learn* from the field
(and, in Phase 4, from reality capture).

## Behavior / interface
- Prior on log-duration: NIG `(μ0, κ0, α0, β0)`. On observing `n` log-observations `x_i`
  (mean `x̄`), closed-form posterior (Roadmap §7.3):
  - `μ' = (κ0·μ0 + n·x̄)/(κ0+n)`; `κ' = κ0 + n`; `α' = α0 + n/2`;
  - `β' = β0 + ½·Σ(x_i − x̄)² + (κ0·n·(x̄−μ0)²)/(2(κ0+n))`.
- Posterior-predictive is Student-t; expose it as a sampler/quantile fn that the Monte Carlo
  component consumes per activity class.
- `update(prior, observations) -> posterior`; `predictive(posterior) -> Distribution`.

## Locked decisions that apply
ADR 0006, ADR 0008; integrates with `monte-carlo-sra.md`. Provenance per ADR 0001.

## Tests to write FIRST
- **golden / oracle:** closed-form posterior equals a slow numerical integrator (or a long PyMC/MCMC
  run) within tolerance on a worked example — assert `μ', κ', α', β'`.
- **property (Hypothesis):** posterior variance ≤ prior variance after observing data; more data ⇒
  tighter posterior; **conjugacy/sequentiality** — updating with batch `D` equals updating with
  `D` split into sub-batches sequentially; posterior-predictive integrates to 1.
- **contract:** updated parameters carry provenance (which observations, when, source); deterministic.

## Public dataset for validation
Synthetic productivity streams from the test-data factory (Roadmap §4.3); optionally real
productivity logs if/when a partner supplies them (federated later — out of scope for public-data MVP).

## Definition of done
Closed-form == numerical within tolerance; invariants hold (variance shrinkage, sequential==batch);
predictive feeds the Monte Carlo sampler; coverage ≥ 90%. Contributes to **M2**.
