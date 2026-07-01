# Phase E Exit Report — OSS release prep

Phase E (runbook §9): prepare the project for a public, claims-grade Apache-2.0 release. Delivered as a
release-hygiene batch with a presence/honesty/behavior gate (`tests/release/`) + a release-review +
adversarial-honesty pass. **E2 (irreversible repo hygiene) is intentionally NOT executed — it is the
go-ahead-gated STOP point** (`docs/reports/RELEASE-READINESS.md`).

## What changed
- **E1 — license:** Apache-2.0 `LICENSE` (full, verified text) + `NOTICE` (third-party attributions incl.
  the MPXJ LGPL-2.1 dynamic/arm's-length boundary, IfcOpenShell/psycopg LGPL-3.0, the synthetic-weights
  posture, committed-test-fixture attribution) + per-file **SPDX headers (59 files)** + `pyproject` license
  metadata.
- **E3 — CI/CD:** `release.yml` (semver tag → gated test job → PyPI **trusted publishing** + GHCR images +
  GitHub Release + SBOM; SBOM/site built to `out/` so the PyPI upload sees only wheels/sdist) alongside the
  existing `ci`/`security`/`reproducibility`/`codeql` lanes.
- **E4 — docs:** `mkdocs.yml` + `docs/index.md` + getting-started + `docs/honesty.md` + ADRs/EVIDENCE in nav;
  a model card per trained model.
- **E5 — demo:** `docker compose up` brings up Postgres/Redis/Keycloak/API/worker/UI and a one-shot `seed`
  service runs `scripts/seed_demo.py` (store-agnostic, idempotent) to create a sample project for the
  import→forecast→narrate→approve loop.
- **E6 — community:** `README` (honesty rules front-and-center), `CONTRIBUTING`, `CODE_OF_CONDUCT`,
  `SECURITY`, `ROADMAP`, `CHANGELOG`, issue/PR templates.
- **`docs/reports/RELEASE-READINESS.md`** — the honest gate summary + validated numbers + the deferrals +
  the remaining E2 step; opens with the **STOP / explicit-go-ahead** requirement.

## Self-gating result
- **release-review + adversarial honesty pass:** **RELEASE-PREP SOUND (pending E2 + go-ahead).** Verified:
  every stated number cross-checks against EVIDENCE/metrics.json; the **mIoU 0.2459 is consistently labeled a
  synthetic-only baseline to beat** (never a real-world result); **no vendor-style "up to X%" claim** (only
  the rule forbidding it); "AI is decision-support a human signs off" stated; real-site validation deferred
  to post-launch everywhere; LICENSE is the complete Apache-2.0 text; NOTICE's LGPL boundaries are correct;
  SPDX on all source; the demo seed creates the project + is idempotent; `release.yml` is structurally sound
  (least-privilege perms, gate-before-publish, OIDC publish, no leaked secret); RELEASE-READINESS honestly
  STOPs for go-ahead and names E2.
- **3 SHOULD-FIX addressed:** the `release.yml` `dist/` pollution (SBOM/site → `out/`); the E2 plan corrected
  (mpxj-samples already gitignored/untracked; the 4 committed LGPL MPXJ fixtures redistributable with the
  attribution SOURCES.md provides; the unspecified-license XER is the one real swap); NOTICE fixture
  attribution + a seed-governance comment.
- **Self-gating rule:** artifacts present + honest (no overclaim), license correct, demo works, no weakened
  test — **met** for the gated first release, with E2 explicitly outstanding.

## Tests
7 release-readiness meta-checks (license/SPDX/README-honesty/community docs/CI+release/demo-seed-works-+-
idempotent/readiness-report-STOPs). Full suite green; the SPDX headers (comments) did not affect runtime.

## REMAINING before a public push (the STOP)
- **E2 — irreversible repo hygiene (needs go-ahead):** replace the unspecified-license XER fixture with a
  synthetic generator; keep the LGPL MPXJ-fixture attribution; scrub git history for secrets + rotate; clean
  `.gitignore`/`.gitattributes`; verify a fresh clone contains no secret + nothing un-redistributable.
- **Deferred, not blocking:** GPU-lane trained-model EVIDENCE rows + G5/F3 (need the 4090-box results);
  deploy-lane 50–100k HTTP load + trivy image scans; forecast backtest V2 (data-gated); Postgres RLS +
  multi-replica concurrency (defense-in-depth); D5 pen-test + real-site validation (post-launch).

**Gate: Phase E (OSS release prep) — PASS (pending E2 + your go-ahead).** The repo is honest, license-clean,
demoable, and CI/release-wired; the only release-blocking work left is the irreversible E2 step, which awaits
your sign-off.
