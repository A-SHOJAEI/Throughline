# B2 Exit Report — Report suite (DCMA / EVM-ES / SRA / look-ahead / narrative → PDF + DOCX + XLSX)

Phase B, component B2 (runbook §4 — the report-generation half; the schedule **export** half is gated
separately in `schedule-export-exit.md`). **The monthly report package is produced in-app as files**, every
printed figure reconciling to the deterministic engine that produced it (ADR 0001/0006 provenance; the LLM
never authors a number, ADR 0005). Strict TDD; dual self-review (a verifier tasked, XER-style, with
finding a figure the report drops or fabricates behind a weak oracle).

## What changed
- **`scheduling_platform.reports`** — five builders, each producing one structured `ReportModel`
  (title + meta + ordered sections of tables/paragraphs/figures), rendered to **PDF** (reportlab),
  **DOCX** (python-docx), and — for the tabular look-ahead — **XLSX** (openpyxl) from that single model:
  - `build_dcma_report` ← `dcma.assess` (14 checks: value/threshold/PASS-FAIL/offenders + GAO rollup)
  - `build_evm_report` ← `evm.evm` + `evm.earned_schedule` (PV/EV/AC/BAC/SV/CV/SPI/CPI/TCPI/EAC/ETC +
    ES/AT/SV(t)/SPI(t)/IEAC(t)/PD) **+ an embedded S-curve** (matplotlib Agg → PNG)
  - `build_sra_report` ← `sra.simulate` (P10/50/90/80 finish dates + criticality + drivers, **+ tornado**)
  - `build_lookahead_report` ← `cpm.compute` (activities whose window intersects `[status, status+N·7d]`)
  - `build_narrative_report` ← `narrative.NarrativeResult` (AACE/SCL **method label verbatim** + prose +
    a cited-figures table built only from `narrative.claims`)
  - `build_monthly_package` writes the whole deliverable set (DCMA + EVM + SRA + 1/3/6-wk look-aheads +
    narrative) as PDF + DOCX (+ look-ahead XLSX) files and returns the paths.
- Building is strictly **read-only**: results are passed in (EVM/SRA/narrative) or computed via pure reads
  (`dcma.assess`/`cpm.compute`/`sra.simulate`); no recompute, no date written back, network hash unchanged.
- New deps in a **`reports`** extra (`reportlab`, `python-docx`, `openpyxl`, `matplotlib`) + `dev`
  (+`pypdf` for the parse-back tests).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Every printed figure **reconciles** to the engine (golden) | verified per report — model cells hold the **raw** engine values; tests read raw cells and compare to `dcma`/`evm`/`sra`/`cpm`/`narrative` fields (EVM SPI/CPI/EAC/SPI(t); all 14 DCMA values + verdict; SRA driver order + P50/P80; look-ahead = exactly the in-window activities; every narrative claim) |
| Figures are **present in the rendered files** (parse-back) | PDF re-read with `pypdf`, DOCX re-opened with `python-docx`, XLSX with `openpyxl`; EVM/SRA parse back actual **numbers**; DCMA parse-back reads each check's **value cell** out of the rendered DOCX table and equals the engine display (strengthened from label-only after review); S-curve/tornado are real PNGs embedded as DOCX image parts (verifier confirmed magic bytes + `media/image1.png`) |
| Look-ahead **1wk ⊆ 3wk ⊆ 6wk**, no leak/drop | verifier: nesting is **structurally guaranteed** by the predicate (`ef≥status` is N-independent, `es≤status+7N` only widens); the straddler (starts before status, finishes in-window) is correctly kept; boundary `es==horizon` included |
| **Read-only** (ADR 0001) | network hash identical before/after building the full package; no activity date mutated (verifier-probed) |
| Monthly **package** written as files | all five reports across `.pdf`/`.docx`/`.xlsx`, each non-empty + re-openable |
| Coverage on `reports.py` | **98%** (200 stmts, 0 missed; 4 trivial partial branches) (≥90) |
| Full functional suite | **398 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER) — confirmed reconciliation binds to real engine numbers (not
  display strings), parse-back genuinely reads rendered files, RED-first (test commit precedes impl),
  read-only, look-ahead nesting guaranteed by code. One SHOULD-FIX (matplotlib) + 2 NITs.
- **verifier (falsification):** **GATE HOLDS** — independently re-derived EVM/SRA/DCMA values and could not
  find a dropped, wrong, or leaked figure; confirmed PNGs embedded; nesting structural; read-only.
- **Findings addressed (per the "fix what you find" standard):**
  - **SHOULD-FIX (real runtime bug) — FIXED:** matplotlib was only a transitive (pymoo) dep, so
    `pip install .[reports]` would `ImportError` at EVM/SRA figure render → added `matplotlib>=3.7` to the
    `reports` extra.
  - **Out-of-scope test weakness (both flagged) — FIXED by strengthening:** the DCMA parse-back asserted
    only the label + PASS/FAIL (the value-cell vs engine-object check was tautological). Now reads each
    check's value back from the rendered DOCX table and asserts it equals the engine display — symmetric
    with EVM/SRA, catches a wrong rendered number.
  - **Reviewer NIT #3 (EVM provenance has no `engine` key) — non-issue:** `evm.py` *does* set
    `provenance["engine"]` (asserted in `test_evm_contract`), so the report's value is engine-sourced; the
    `.get` fallback never fires. NIT #2 (xlsx sheet-title truncation) is immaterial for a single sheet.
  - **Disclosed test-oracle fix (in the GREEN commit):** DCMA reconciliation coerces both sides to float
    because one check (`critical_path_test`) is boolean-valued — exact reconciliation preserved, a faithful
    correction, not a weakening (both subagents concurred).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test — RED-first, strengthened
  in review) — **met.**

**Gate: B2 report suite (DCMA / EVM-ES / SRA / look-ahead / narrative → PDF + DOCX + XLSX) — PASS.**
Together with `schedule-export-exit.md` (XER + P6-XML round-trip), the full **B2 (report / export suite)**
gate is satisfied: the monthly report package is produced in-app as files, and the schedule exports
round-trip-isomorphically.
