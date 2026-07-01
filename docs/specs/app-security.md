# Component: D2 — Application security

## Purpose
Harden the HTTP surface and add static analysis (runbook §8 D2): security response headers, a closed-by-
default CORS policy, a request body-size limit, per-principal rate limiting, an **authorization fuzz sweep**
over every route (no token → 401; wrong-tenant / unscoped → 403/404; never a 200 data leak), and SAST
(bandit + semgrep + CodeQL) with the real bandit findings fixed. The deterministic engine + HITL contracts
(ADR 0005) are unchanged; this is defense-in-depth around the API.

## Behavior / interface (`api.py` — `create_app` gains keyword-only knobs, env-wired in `_app_from_env`)
- **Security headers** (always on, additive — every response): `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (the API serves JSON, not HTML),
  `Cross-Origin-Opener-Policy: same-origin`, and `Strict-Transport-Security` when `TL_HSTS=1` (behind TLS).
- **CORS** — `cors_origins` (env `TL_CORS_ORIGINS`, comma-separated). **Default: no CORS middleware** (same-
  origin only — never `*`). When set, an explicit allow-list with credentials, methods, headers.
- **Body-size limit** — `max_body_bytes` (env `TL_MAX_BODY_BYTES`, default 10 MiB). A request whose
  `Content-Length` exceeds the limit → **413** (the in-app fast guard). A streamed/chunked body with no
  `Content-Length` is bounded by the ASGI server / ingress (uvicorn `--limit-concurrency` + the reverse
  proxy `client_max_body_size`) — not re-read in the BaseHTTPMiddleware (which cannot safely consume the
  body stream). Probes/`/metrics` exempt.
- **Job-result authorization (IDOR fix)** — `/jobs/{id}`, `/jobs/{id}/result`, and the scenario promote read
  a result only for a principal who can reach the job's **project** (org-wide role or explicit membership);
  a non-project job (import) → org-wide or the original submitter. `/audit` shows a non-org-wide principal
  only the events it is the actor of. Tenant alone is never sufficient.
- **500s** — an unhandled error becomes a generic `500 {"detail":"internal server error"}` (no stack trace /
  internals) that still carries the security headers.
- **Rate limiting** — `rate_limit_per_min` (env `TL_RATE_LIMIT_PER_MIN`, default `None` = disabled offline;
  set in production). A fixed-window in-process counter keyed by principal `sub` (else client host); over the
  limit → **429** with `Retry-After`. Unauthenticated probes (`/healthz`,`/readyz`,`/metrics`) exempt.
- The existing telemetry middleware and all auth/tenant/WBS checks are unchanged.

## SAST
- **bandit** — fix the genuine findings: `rag._embed` MD5 → `usedforsecurity=False` (it is a deterministic
  hashing embedding, not security); `llm._default_transport` → validate the URL scheme is http(s) before
  `urlopen` (+ justified `# nosec B310`); `backup.restore` pickle → documented operator-trusted-artifact
  boundary (+ justified `# nosec B301/B403`); the `"change-me"` jwt sentinel → `# nosec B105` (it is a
  fail-closed sentinel that is rejected, not a credential). A `[tool.bandit]` config + a CI step gate on
  **MEDIUM severity / MEDIUM confidence and above** (LOW idioms like intentional try/except-pass remain
  advisory).
- **semgrep** (`p/python`, `p/security-audit`) and **CodeQL** (python + javascript) run in CI.

## Tests to write FIRST (`tests/security/`)
- **headers:** every response (a sample GET + a 401) carries the security headers with the documented values.
- **CORS:** with no `cors_origins`, no `Access-Control-Allow-Origin` is emitted for a cross-origin request;
  with an allow-list, the listed origin is reflected and an unlisted origin is not.
- **body limit:** a POST exceeding `max_body_bytes` → 413; a normal request is unaffected.
- **rate limit:** with `rate_limit_per_min=N`, the (N+1)-th request from one principal → 429 + `Retry-After`;
  a different principal is independent; disabled (default) never 429s.
- **authz-fuzz (centerpiece):** enumerate every authenticated route; for each, assert (a) no Authorization
  header → 401; (b) a valid token for a *different* tenant / without the project scope → 403 or 404 (never
  200 with another tenant's data). Parameterized over the live route table so new routes are covered
  automatically.
- **bandit clean:** running bandit over `src/` yields **0 findings at MEDIUM+ severity/confidence**
  (skipped if bandit absent).
- **CI wired:** `security.yml` invokes bandit + semgrep; `.github/workflows/codeql.yml` exists for python+js.

## Definition of done
The five HTTP defenses are implemented, env-wired, and tested; the authz-fuzz sweep passes over the whole
live route table with zero cross-tenant/unauthenticated leak; the real bandit findings are fixed and
`bandit -ll -ii` is clean; bandit/semgrep/CodeQL are in CI; the full existing suite stays green (headers
additive, body limit generous, rate-limit + CORS off by default offline). No weakened test; no suppressed
real vuln (LOW idioms documented, MEDIUM+ fixed). Dual-gate + exit report. Sequences before D3
(data-protection/tenancy) and D4 (scale/load).
