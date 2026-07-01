# Security policy

## Reporting a vulnerability
Please report suspected vulnerabilities privately — open a GitHub **Security Advisory** (Security →
Report a vulnerability) rather than a public issue. Include affected version/commit, reproduction, and
impact. We aim to acknowledge within a few business days and to coordinate a fix + disclosure.

## What's automated (pre-launch baseline, runs in CI)
- **Supply chain (D1):** `pip-audit` + `pnpm audit` (fail on known CVEs), CycloneDX SBOMs, `trivy` image/fs
  scans. See `.github/workflows/security.yml`.
- **Application security (D2):** security response headers, closed-by-default CORS, request body-size limit,
  per-principal rate limiting, an authorization-fuzz sweep over the live route table; `bandit` + `semgrep` +
  CodeQL static analysis. See `docs/specs/app-security.md`.
- **Data protection (D3):** fail-closed tenant isolation (proven by a cross-tenant sweep), tenant data export
  + right-to-erasure, transport/at-rest posture. See `docs/security/data-protection.md`.
- **Scale (D4):** the engine is benchmarked to 100k activities; an HTTP load harness (locust/k6) runs on the
  deploy lane. See `docs/reports/scale-load.md`.

## Post-launch (non-blocking, tracked)
A third-party penetration test and a SOC 2 / ISO 27001 program are planned post-launch. Postgres row-level
security (defense-in-depth beneath the already-enforced + tested app-level tenant gate) is a tracked
follow-up (`BLOCKERS.md`).

## Supported versions
Pre-release: the `main` branch + the latest tagged release receive security fixes.
