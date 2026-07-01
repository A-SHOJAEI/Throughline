# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Telemetry (A7b): Prometheus metrics + structured JSON logging + optional OTel/Sentry hooks.

Metrics are labelled by the **route template** (not the concrete id) to bound Prometheus cardinality.
OpenTelemetry tracing and the Sentry error-tracker are env-gated and have **no hard dependency** — absent
packages/env are safe no-ops, so the base install stays lean (runbook §1).
"""
from __future__ import annotations

import json
import logging
import os

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS = Counter("tl_http_requests_total", "HTTP requests",
                        ["method", "path", "status"])
HTTP_LATENCY = Histogram("tl_http_request_seconds", "HTTP request latency (s)", ["method", "path"])
JOBS = Counter("tl_jobs_total", "Jobs submitted, by kind", ["kind"])


def metrics_payload():
    """The Prometheus exposition payload + its content type (for the /metrics endpoint)."""
    return generate_latest(), CONTENT_TYPE_LATEST


def route_template(request) -> str:
    """The matched route's template (e.g. /projects/{project_id}/cpm) — bounds metric label cardinality;
    unmatched paths collapse to a single 'unmatched' label rather than leaking ids."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


class JsonFormatter(logging.Formatter):
    """Structured JSON log lines: time, level, logger, message (+ exception when present)."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {"time": self.formatTime(record), "level": record.levelname,
                   "logger": record.name, "message": record.getMessage()}
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)


def init_optional_integrations(app=None) -> None:
    """Env-gated, dependency-free hooks. Sentry if SENTRY_DSN is set + sentry_sdk installed; OTel FastAPI
    instrumentation if an OTLP endpoint is set + the instrumentation is installed. Otherwise a no-op."""
    if os.environ.get("SENTRY_DSN"):                    # pragma: no cover - exercised only in deployment
        try:
            import sentry_sdk
            sentry_sdk.init(dsn=os.environ["SENTRY_DSN"])
        except Exception:
            pass
    if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") and app is not None:  # pragma: no cover - deployment
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            FastAPIInstrumentor.instrument_app(app)
        except Exception:
            pass
