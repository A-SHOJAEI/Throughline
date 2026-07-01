# Component: Telemetry (Phase A7b)

## Purpose
Operational observability for the deployed stack: **Prometheus metrics** + **structured JSON logging**,
with **optional, env-gated** OpenTelemetry tracing + an error-tracker (Sentry) hook (no hard dependency).
Completes A7's "auditability + telemetry" alongside A7a (the persisted audit log).

## Behavior / interface (`scheduling_platform.telemetry`)
- **Prometheus `/metrics`** (unauthenticated, for scrapers): exposition text with
  `tl_http_requests_total{method,path,status}` + `tl_http_request_seconds` (latency histogram) +
  `tl_jobs_total{kind}`. A FastAPI middleware records each request keyed by the **route template**
  (`/projects/{project_id}/cpm`, not the concrete id) to bound label cardinality.
- **`configure_logging(level)`** installs a JSON log formatter (`time, level, logger, message` + `exc`),
  so logs are machine-parseable in the deployed stack.
- **`init_optional_integrations(app)`** — if `SENTRY_DSN` is set, init Sentry; if an OTLP endpoint is set
  and the OTel FastAPI instrumentation is installed, instrument the app. Both are **no-ops when the
  optional packages/env are absent** (kept out of the required dependency set).

## Tests to write FIRST
- **`GET /metrics`** returns 200 with the Prometheus content-type and includes `tl_http_requests_total`;
  it is unauthenticated.
- **request counting:** hitting an endpoint then `/metrics` shows the request counter for that route
  template (cardinality-bounded — the concrete project id does NOT appear as a label).
- **JSON logging:** the formatter renders a record as valid JSON carrying `level`/`message`/`logger`.
- **optional integrations are no-ops** when env/packages are absent (no crash on import/init).

## Definition of done
A Prometheus `/metrics` endpoint with request + job metrics (bounded cardinality), JSON logging, and
safe optional OTel/Sentry hooks; the existing suite stays green; coverage ≥90% on `telemetry.py`. Full
trace export / Sentry delivery are deployment-exercised (like the IdP + LLM server).
