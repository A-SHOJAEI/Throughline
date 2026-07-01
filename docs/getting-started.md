# Getting started

## Local dev
```bash
pip install -e ".[dev]"                 # engine + API + test deps (Docker needed for the Postgres testcontainer)
pytest -m "not benchmark" -q            # the functional suite
python scripts/build_evidence.py        # regenerate docs/reports/EVIDENCE.md (the validated numbers)
ruff check src tests scripts
```
UI:
```bash
cd ui && pnpm install && pnpm test      # React/TS workspace (Vitest)
```

## One-command demo
```bash
docker compose up
```
Brings up Postgres + the API + the UI with a seeded sample project, so you can walk the core loop:
**import → forecast → narrate → approve** in the workspace. (See `deploy/` for the entrypoint, helm chart,
and backup/restore scripts; `docker compose` mirrors that wiring for local use.) The demo seed is created by
`scripts/seed_demo.py`.

## Configuration (served app)
Set via environment (fail-closed by default — an unconfigured app authenticates no one):

| Var | Purpose |
|---|---|
| `TL_OIDC_JWKS_URL` / `TL_OIDC_ISSUER` / `TL_OIDC_AUDIENCE` | OIDC bearer auth (production) |
| `TL_JWT_SECRET` | HS256 dev auth (offline) |
| `TL_STRICT_TENANT=1` | fail-closed multi-tenant isolation |
| `TL_CORS_ORIGINS` | comma-separated CORS allow-list (default: closed) |
| `TL_REQUIRE_HTTPS=1` / `TL_HSTS=1` | refuse plaintext / advertise TLS (behind a TLS-terminating ingress) |
| `TL_RATE_LIMIT_PER_MIN` / `TL_MAX_BODY_BYTES` | per-principal rate limit / request body cap |
| `TL_LLM_BASE_URL` / `TL_LLM_MODEL` | the copilot's vLLM endpoint (no weights bundled) |

## Extras
`.[import]` (MPXJ/IFC import), `.[capture]` (Open3D), `.[capture-ml]` (torch — GPU lane), `.[security]`
(scanners), `.[reports]`. GPU model training is a separate lane — see `GPU_TRAINING.md`.
