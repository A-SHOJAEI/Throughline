# Component: EVM + Earned Schedule  (Roadmap Phase 2, §7.3)

## Purpose
Cost/schedule performance analytics: classic Earned Value Management plus Walt Lipke's Earned
Schedule, which fixes EVM's fatal flaw (schedule variance collapses to zero in cost terms at
completion). Self-contained and validated against Lipke's published worked examples — a good first
Phase-2 build that earns trust before the probabilistic engine.

## Behavior / interface
- `evm(pv_curve, ev, ac, status_date) -> EvmResult`: PV, EV, AC, SV=EV−PV, CV=EV−AC, SPI=EV/PV,
  CPI=EV/AC, TCPI, EAC, ETC.
- `earned_schedule(pv_curve, ev_now, at) -> EsResult`: **ES = t\*** where cumulative `PV(t*) = EV_now`
  (linear interpolation between the two PV periods that bracket EV_now); `SV(t)=ES−AT`;
  `SPI(t)=ES/AT`; `IEAC(t)=PD/SPI(t)` (and the long-form IEAC(t) variants).
- Physical-progress EV from installed quantities where available (Phase 4); rules-of-credit otherwise.

## Locked decisions that apply
ADR 0006 (compliance first-class; ES alongside EVM), ADR 0008 (TDD), ADR 0001 (read-only).

## Tests to write FIRST
- **golden / oracle (headline):** reproduce **Lipke's published worked examples** from
  earnedschedule.com (the free ES calculators) — assert ES, SV(t), SPI(t), and IEAC(t) to the
  published values within tolerance. This is the trust anchor for the whole metric set.
- **property (Hypothesis):** at/near completion, cost-based `SV→0` and `SPI→1` while `SV(t)`/`SPI(t)`
  remain informative (the ES advantage); `SPI(t)=ES/AT`; cumulative PV and EV are monotonic
  non-decreasing; `ES ≤ AT ⇔ SPI(t) ≤ 1`.
- **contract:** deterministic; provenance on every metric (source curve, status date, formula id).
- **benchmark:** compute the full metric set for a 10k-activity, 200-period project within budget.

## Public dataset for validation
Walt Lipke's Earned Schedule calculators + papers — https://www.earnedschedule.com/ and
https://www.earnedschedule.com/Calculator.shtml (the spreadsheets supply the oracle values).

## Definition of done
ES/SV(t)/SPI(t)/IEAC(t) match the Lipke oracle within tolerance; invariants hold; provenance present;
coverage ≥ 90%.
