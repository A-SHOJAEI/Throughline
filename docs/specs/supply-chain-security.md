# Component: D1 — Supply-chain security

## Purpose
Automated, CI-enforced supply-chain hygiene (runbook §8 D1): scan every dependency (Python + JS) for known
CVEs, produce a CycloneDX SBOM for each ecosystem, and scan the container images — so a vulnerable or
tampered dependency fails the build rather than shipping. The gate is current (advisory DBs are queried at
scan time), so the committed artifacts are the SBOM snapshot + the CI lane; the live pass/fail is enforced
on every push.

## Findings already actioned (real, this run)
- **Python (shipped runtime):** `pip-audit --skip-editable` over the shipped-runtime install (base + import
  + optimize + api + reports — fastapi, pyjwt, mpxj, sqlalchemy, ortools, reportlab, …) → **0 known
  vulnerabilities.** `--skip-editable` (not `--strict`) is used because the editable root
  `scheduling-platform` is not on PyPI and `--strict` would fail on it on every run regardless of vulns; the
  skip is **printed, not hidden**, and a real CVE in any resolvable dep still exits non-zero.
- **Python (GPU extra — torch):** `torch 2.6.0` (the version of the committed GPU baseline) carries **15
  known CVEs** (CVE-2025-3730 + PYSEC). pip-audit cannot resolve the installed `+cu124` local-version wheel
  against PyPI (it is reported as a transparent skip, not a clean pass), so the mitigation is a **version
  floor**: the `capture-ml` extra now pins `torch>=2.7.1` (fixed line). torch/open3d are **GPU-only research
  extras, not in the shipped API/UI images**; they are audited on the GPU lane.
- **JS/UI:** `pnpm audit` initially flagged **3 dev-only** advisories (esbuild ≤0.24.2, vite ≤6.4.1,
  vitest <4.1.0 — none in the shipped bundle, which is react/react-dom/lucide-react). **Fixed** by bumping
  `vite ^6.0.3→^6.4.2` and `vitest ^2.1.8→^4.1.0` (pulls esbuild ≥0.25); UI audit now **0**, and all 62 UI
  tests pass under vitest 4. Production-only audit (`--prod`) was clean throughout.

## Behavior / interface
- **`pyproject.toml`** — a `security` optional-dependency group (`pip-audit`, `cyclonedx-bom`) so CI installs
  the scanners deterministically.
- **`ui/pnpm-workspace.yaml`** — `allowBuilds` allow-list (esbuild, msw only) — pnpm 10+ blocks dependency
  install-scripts by default; this records the two trusted exceptions (a supply-chain guardrail in itself).
- **`docs/security/sbom-python.cdx.json`** — a committed CycloneDX 1.x SBOM of the Python runtime deps,
  regenerated in CI (`cyclonedx-py environment`). The JS SBOM is generated in CI (`@cyclonedx/cyclonedx-npm`)
  and uploaded as an artifact.
- **`.github/workflows/security.yml`** — the supply-chain lane on push/PR:
  - `pip-audit` (fails on any known vuln);
  - `pnpm audit` (fails on any known vuln in the UI);
  - generate the CycloneDX SBOMs (python + npm) and upload them as build artifacts;
  - `trivy fs`/`trivy image` over the repo + the two Dockerfiles (`./Dockerfile`, `./ui/Dockerfile`),
    failing on HIGH/CRITICAL OS/library findings. Trivy is a Go binary (Linux CI; not installed on the
    Windows dev host — like the GPU/mutmut lanes).
- **`Makefile`** — a `security` target running pip-audit + the SBOM generation locally.

## Tests to write FIRST (`tests/security/`)
- **SBOM validity:** the committed `docs/security/sbom-python.cdx.json` parses as CycloneDX
  (`bomFormat == "CycloneDX"`, a `specVersion`, a non-empty `components` list), and it includes the project's
  own first-party packages (e.g. `fastapi`, `sqlalchemy`, `pydantic`).
- **CI lane wired:** `.github/workflows/security.yml` exists and invokes `pip-audit`, `pnpm audit`,
  `cyclonedx`, and `trivy`, and references both Dockerfiles.
- **Scanner declared:** `pyproject.toml` declares the `security` extra with `pip-audit` + `cyclonedx-bom`.
- **Build allow-list honest:** `ui/pnpm-workspace.yaml` allow-lists only esbuild + msw (no blanket
  allow-all), proving install-scripts are gated.

(The live "0 vulns" result is enforced by the CI scanners on every push — not asserted as a frozen number in
a unit test, since advisory DBs move; the SBOM-validity + lane-wiring tests are the committed gate.)

## Definition of done
pip-audit + pnpm audit are clean (the dev-only advisories fixed, not suppressed); the Python SBOM is
committed + valid CycloneDX; the security CI lane is authored (pip-audit + pnpm audit + CycloneDX SBOMs +
trivy, referencing both Dockerfiles); the pnpm build allow-list is explicit; `make security` runs locally.
Trivy runs on the Linux CI lane (Windows-absent, blocker-logged). No fabricated number; no suppressed vuln.
Dual-gate + exit report. Sequences before D2 (app-security: input limits/rate-limit/CORS/headers + authz-fuzz
+ bandit/semgrep/CodeQL).
