"""A7b — telemetry. Prometheus /metrics (request + job counters, bounded cardinality) + structured JSON
logging + safe optional integrations. RED until scheduling_platform.telemetry + wiring exist.
"""
from __future__ import annotations

import json
import logging
import uuid

import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, telemetry

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def test_metrics_endpoint_is_open_and_prometheus_formatted():
    client = TestClient(api.create_app(jwt_secret=SECRET))
    r = client.get("/metrics")                                   # unauthenticated (scrapers)
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert "tl_http_requests_total" in r.text


def test_requests_are_counted_by_route_template_not_concrete_id():
    client = TestClient(api.create_app(jwt_secret=SECRET))
    pid = uuid.uuid4()
    client.get(f"/projects/{pid}")                               # 401 (no auth) — still counted
    body = client.get("/metrics").text
    assert "tl_http_requests_total" in body
    # cardinality bound: the concrete project id must NOT appear as a label (the route template does)
    assert str(pid) not in body


def test_unhandled_server_errors_are_counted():
    # A metrics layer must NOT be blind to 5xx — an unhandled exception is still counted as status 500.
    app = api.create_app(jwt_secret=SECRET)

    @app.get("/_boom")
    def _boom():
        raise RuntimeError("boom")

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/_boom").status_code == 500
    body = client.get("/metrics").text
    assert 'status="500"' in body


def test_json_log_formatter_renders_valid_json():
    rec = logging.LogRecord("tl.test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    line = telemetry.JsonFormatter().format(rec)
    obj = json.loads(line)
    assert obj["level"] == "INFO" and obj["message"] == "hello world" and obj["logger"] == "tl.test"


def test_configure_logging_installs_json_formatter():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        telemetry.configure_logging("DEBUG")
        assert isinstance(root.handlers[0].formatter, telemetry.JsonFormatter)
        assert root.level == logging.DEBUG
    finally:
        root.handlers, root.level = saved_handlers, saved_level


def test_json_formatter_includes_exception():
    import sys
    try:
        raise ValueError("boom")
    except ValueError:
        rec = logging.LogRecord("tl", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    obj = json.loads(telemetry.JsonFormatter().format(rec))
    assert "exc" in obj and "boom" in obj["exc"]


def test_optional_integrations_are_safe_noops(monkeypatch):
    # No SENTRY_DSN / OTLP endpoint, optional packages absent → must not raise.
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    telemetry.init_optional_integrations(api.create_app(jwt_secret=SECRET))   # no crash
