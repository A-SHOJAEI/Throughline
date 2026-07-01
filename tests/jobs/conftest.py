"""A live Redis URL for the A2 job-queue tests (skips when Docker/Redis is unavailable). Each test
uses a unique queue namespace, so the module-scoped container is safely shared without cross-talk."""
from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def redis_url():
    pytest.importorskip("redis", reason="redis-py not installed")
    try:
        from testcontainers.redis import RedisContainer
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"testcontainers redis unavailable: {exc}")
    try:
        rc = RedisContainer("redis:7-alpine")
        rc.start()
    except Exception as exc:
        pytest.skip(f"Redis testcontainer could not start (Docker?): {exc}")
    try:
        url = f"redis://{rc.get_container_host_ip()}:{rc.get_exposed_port(6379)}/0"
        yield url
    finally:
        rc.stop()
