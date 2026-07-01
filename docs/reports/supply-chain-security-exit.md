# D1 Exit Report — Supply-chain security

Phase D, component D1 (runbook §8). Automated, CI-enforced supply-chain hygiene: scan every dependency
(Python + JS) for known CVEs, emit a CycloneDX SBOM per ecosystem, and scan the container images — so a
vulnerable/tampered dependency fails the build. Strict TDD; dual self-review, with the verifier tasked to
prove the lane does not actually gate.

## What changed
- **`.github/workflows/security.yml`** — the supply-chain lane (push/PR + weekly cron):
  - **python-deps:** installs the **shipped runtime** (`.[import,optimize,api,reports,security]`) so the
    audit covers fastapi/pyjwt/mpxj/ortools/reportlab/…; runs `pip-audit --skip-editable` (fails on any CVE
    in a resolvable dep); generates + uploads a CycloneDX SBOM.
  - **js-deps:** `pnpm install --frozen-lockfile` + `pnpm audit` (fails on any UI CVE) + CycloneDX npm SBOM.
  - **containers:** builds both images (`./Dockerfile`, `./ui/Dockerfile`) and runs `trivy` image + fs
    (misconfig/secret) scans, failing on HIGH/CRITICAL. trivy-action pinned `@0.28.0`.
- **`pyproject.toml`** — a `security` extra (pip-audit, cyclonedx-bom); the `capture-ml` torch floor raised
  to **`torch>=2.7.1`** (CVE-clear line).
- **`ui/package.json` + `ui/pnpm-lock.yaml`** — `vite ^6.0.3→^6.4.2`, `vitest ^2.1.8→^4.1.0`
  (esbuild→0.25.12); **`ui/pnpm-workspace.yaml`** — explicit build-script allow-list (esbuild, msw only).
- **`docs/security/sbom-python.cdx.json`** — committed CycloneDX 1.6 SBOM (root scheduling-platform 0.0.1).
- **`Makefile`** — `make security` (pip-audit --skip-editable + SBOM regen).

## Findings actioned (real, this run)
- **Python (shipped runtime):** `pip-audit --skip-editable` → **0 known vulnerabilities** across the shipped
  runtime tree. `--skip-editable` (not `--strict`) because the editable root isn't on PyPI; the skip is
  **printed, not hidden**, and a real CVE in a resolvable dep still exits non-zero (verifier proved this:
  `jinja2==2.11.2` under the same flags → 5 CVEs → exit 1).
- **Python (GPU extra — torch):** torch 2.6.0 carries **15 known CVEs** (CVE-2025-3730 + PYSEC). pip-audit
  cannot resolve the `+cu124` local-version wheel (transparent skip), so the mitigation is a **version
  floor** `torch>=2.7.1`. torch/open3d are GPU-only research extras, **not in the shipped API/UI images**.
- **JS/UI:** 3 **dev-only** advisories (esbuild/vite/vitest) **fixed by upgrade, not suppressed** — UI audit
  now **0**, all **62 UI tests pass** under vitest 4.1.8; production-only audit clean throughout.

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** — **BLOCKER B1**: the python-deps job installed only
  `.[security]`, so pip-audit never saw the shipped runtime; **SHOULD-FIX S1**: the SBOM "assert no drift"
  step was theater (`git diff --stat || true`); NITs (SBOM not CI-reproducible; trivy-action `@master`).
  **All addressed** (runtime extras installed; SBOM step renamed to generate+upload; trivy pinned `@0.28.0`).
- **verifier (falsification):** initial **FALSIFIED** — `pip-audit --strict` exits 1 on **every** run
  (editable root not on PyPI) → the Python lane could never be green; and torch 2.6.0's 15 CVEs were silently
  skipped while the spec claimed "172 deps → 0". **Fixed** (`--skip-editable`; torch floor + honest spec) and
  **re-gated → GATE HOLDS**: pip-audit clean + transparent + non-vacuous; CI audits the runtime; torch
  pinned; SBOM honest + valid; trivy pinned; the 7 regression-lock tests bite (revert to `--strict` /
  `.[security]`-only / `torch>=2.4` each fails a test); UI clean.
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met**, after treating
  the first FALSIFIED/NEEDS-WORK as a non-pass and fixing the implementation.

## Tests / suite
7 D1 tests (SBOM validity, CI lane wiring, scanner extra, build allow-list, + 3 regression locks for the
falsification findings); full suite **exit 0**. Trivy runs on the Linux CI lane (Go binary, Windows-absent —
blocker-logged, same posture as the GPU/mutmut lanes).

## Open / sequenced
- **CI:** the security lane gates pip-audit + pnpm audit + trivy on every push + weekly.
- **GPU lane:** installs the patched `torch>=2.7.1`; a retrain re-pins the reproducibility manifest.
- **Next: D2** (app-security — input limits, rate-limit, CORS, security headers in `api.py`; authz-fuzz
  across endpoints; bandit/semgrep/CodeQL), then D3 (data-protection/tenancy), D4 (scale/load).

**Gate: D1 (supply-chain security) — PASS.** The audit found and fixed real issues (3 UI dev-CVEs upgraded;
torch CVE floor pinned) and the lane genuinely gates the shipped dependency tree.
