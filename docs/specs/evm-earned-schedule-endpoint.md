# Component: EVM + Earned Schedule — API endpoint + real dashboard tile  (controls deepening)

## Purpose
Expose the **already-built, Lipke-oracle-validated** `evm.py` engine (M2) through the API and make the
forecast dashboard's 4th tile a **real SPI(t) / Earned-Schedule** value (today it uses mean-finish as a
stand-in). Consumes the progress-ingestion foundation; uses **physical-progress EV** where capture-derived
%C exists, else rules-of-credit.

## Behavior / interface
- `GET /projects/{id}/metrics` → EVM (PV, EV, AC, SV, CV, SPI, CPI) **+** Earned Schedule (ES, SV(t),
  SPI(t), IEAC(t)) from `evm.py`, computed over the progress timeline (`ProgressObservation`/`ActualEvent`
  → PV/EV/AC curves).
- **Physical-progress EV:** `EV_a = %C_a · BAC_a` using capture-derived %C when present (the Phase-4 path),
  rules-of-credit otherwise.
- Frontend: the dashboard's 4th tile binds the real **SPI(t)**; a late-finish scenario shows the ES
  advantage (cost `SV→0`/`SPI→1` while `SV(t) < 0`).

## Locked decisions that apply
ADR 0006 (EVM + ES first-class), ADR 0001 (read-only on baseline), ADR 0008. Depends on
`progress-ingestion.md` and `evm.py`.

## Tests to write FIRST
- **api contract:** endpoint schema; the returned metrics equal the `evm.py` engine outputs (already
  Lipke-validated) for a given progress timeline; provenance present.
- **contract:** the physical-progress EV path uses capture %C when present and rules-of-credit otherwise;
  switching source is explicit + traceable.
- **UI:** the dashboard's 4th tile binds the real SPI(t) (replacing the stand-in); a late-finish fixture
  renders `SV(t) < 0` while cost SV is ~0 (the ES advantage shown honestly).

## Public data for validation
Synthetic progress timelines; the Lipke worked-example oracle already lives in the `evm.py` tests.

## Definition of done
Real EVM/ES metrics endpoint; the dashboard SPI(t) tile is real (no stand-in); physical-progress EV wired
to capture %C; coverage ≥ 90%.
