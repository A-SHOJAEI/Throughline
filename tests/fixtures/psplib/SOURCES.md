# PSPLIB J30 fixtures — provenance & license

A tiny committed subset of PSPLIB **single-mode J30** instances for the deterministic RCPSP
regression test (the full j30 / j60 / j120 clones are git-ignored like the other large fixtures).

| Files | Source | License | Notes |
|------|--------|---------|-------|
| `j301_1.sm` … `j303_1.sm` (8 instances) | **PSPLIB** (Kolisch & Sprecher, TU München); instances retrieved via the `royceda/RCPSP` GitHub mirror — https://github.com/royceda/RCPSP | PSPLIB is freely available for academic/research use | Standard single-mode `.sm` format: 32 jobs incl. dummy source/sink, 4 renewable resources. |

**Optimal makespans** (pinned in `tests/rcpsp/_rcpsp.py::OPTIMA`) are taken from the PSPLIB J30
branch-and-bound results table (P. Stuckey, U. Melbourne —
https://people.eng.unimelb.edu.au/pstuckey/rcpsp/) and were **independently re-verified to proven
optimality with OR-Tools CP-SAT** during curation:

```
j301_1=43  j301_2=47  j301_3=47  j301_4=62  j301_5=39  j302_1=38  j302_2=51  j303_1=72
```

These published optima are the regression oracle: a wrong precedence/resource model would prove a
different makespan and fail the test. The official PSPLIB site is https://www.om-db.wi.tum.de/psplib/.
