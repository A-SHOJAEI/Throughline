# A7b Exit Report — Telemetry

Phase A, component A7b (the telemetry half of A7; runbook §3). Prometheus `/metrics` + structured JSON
logging + safe optional OTel/Sentry hooks. With A7a (the persisted audit log), **A7 — observability +
audit — is complete.** Strict TDD; dual self-review (a verifier tasked with a cardinality-explosion /
label-leak attack).

## What changed
- `scheduling_platform.telemetry`: Prometheus counters `tl_http_requests_total{method,path,status}`,
  histogram `tl_http_request_seconds`, `tl_jobs_total{kind}`; `metrics_payload()`; `route_template()`
  (labels by **route template**, not the concrete id — bounded cardinality); `JsonFormatter` +
  `configure_logging`; `init_optional_integrations` (Sentry/OTel env-gated, **no hard dependency**).
- `api.py`: an http middleware records every request (try/finally so an **unhandled 5xx is still counted**,
  then re-raises; `/metrics` scrapes excluded); `GET /metrics` (unauthenticated, for scrapers);
  `_submit_job` increments the job counter.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| `/metrics` open, Prometheus content-type, exposes `tl_http_requests_total` | ✓ |
| **Bounded cardinality** | 5 distinct `/projects/{uuid}` collapse to one `path="/projects/{project_id}"` series; unmatched → `path="unmatched"`; the concrete uuid / query string / a token value never appear in labels (verifier-probed) |
| Requests counted for errors too (401/404 **and unhandled 500**) | ✓ (B1 fix + `test_unhandled_server_errors_are_counted`) |
| JSON logging incl. exceptions; `configure_logging` doesn't break pytest | ✓ |
| Optional Sentry/OTel are safe no-ops when env/packages absent | ✓ (verifier confirmed no import-time failure) |
| Coverage | `telemetry.py` **100%** |
| Full functional suite | **385 passed, 1 skipped** |

## Self-gating result
- **code-reviewer:** **NEEDS-WORK → fixed → PASS.** B1 (the middleware re-raised on an unhandled
  exception, so 500s were never counted — the metrics layer was blind to the most important failure
  class). Fixed with try/finally (record-then-reraise) + the missing 500-path test; re-review **PASS**
  ("B1 CLEARED; the test would fail under the old code").
- **verifier (falsification):** **GATE HOLDS** — could not explode cardinality or leak a sensitive label;
  proved bounded label sets, no-op integrations, 100% coverage, no weakened test. Independently flagged the
  same unhandled-500 limitation (now fixed).
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced
- Full OTel trace export + Sentry delivery are deployment-exercised (env-gated hooks in place; the heavy
  packages stay out of the base install). `JsonFormatter` carries `time/level/logger/message/exc` —
  `extra={}` structured fields are a later enhancement.

**Gate: A7b (telemetry) — PASS. A7 (auditability + telemetry) — COMPLETE.** Next: A8 (backup/restore) →
the Phase A gate (live e2e bring-up in CI).
