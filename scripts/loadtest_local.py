# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D4 local load harness — drive the REAL ASGI app under concurrency (httpx ASGITransport + asyncio) against
a seeded large project, and report per-endpoint p50/p95/p99 + throughput + error rate. This measures the
app's request-path cost under concurrent load on local hardware (sync endpoints run in Starlette's
threadpool); the production-capacity run uses the committed locust/k6 harness against the deployed stack.
Run: `python scripts/loadtest_local.py [n_activities] [concurrency] [reqs_per_endpoint]`."""
from __future__ import annotations

import asyncio
import sys
import time
import uuid

import httpx
import jwt

from scheduling_platform import api
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

SECRET = "loadtest-secret-key-at-least-32-bytes-long"


def _seed_app(n: int):
    p = M.Project(id=uuid.uuid4(), name="Load", data_date=__import__("datetime").date(2026, 6, 1),
                  status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    prev = None
    for i in range(n):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=f"A{i}", name=f"act{i}", duration_days=1,
                       calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    store = api.InMemoryStore()
    store.add_project(p)
    return api.create_app(store=store, jwt_secret=SECRET), str(p.id)


async def _bench(client, method, path, headers, n_req, concurrency):
    sem = asyncio.Semaphore(concurrency)
    lat, errors = [], 0

    async def one():
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            r = await client.request(method, path, headers=headers)
            lat.append((time.perf_counter() - t0) * 1000)
            if r.status_code >= 400:
                errors += 1

    t0 = time.perf_counter()
    await asyncio.gather(*[one() for _ in range(n_req)])
    wall = time.perf_counter() - t0
    lat.sort()

    def pct(q):
        return lat[min(len(lat) - 1, int(q * len(lat)))]
    return {"p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99), "rps": n_req / wall, "errors": errors}


async def main(n=5000, concurrency=20, n_req=200):
    app, pid = _seed_app(n)
    h = {"Authorization": "Bearer " + jwt.encode(
        {"sub": "u", "role": "owner", "projects": []}, SECRET, algorithm="HS256")}
    endpoints = [("GET", "/healthz"), ("GET", "/projects"),
                 ("GET", f"/projects/{pid}/metrics"), ("GET", f"/projects/{pid}/activities"),
                 ("GET", f"/projects/{pid}/cpm")]
    transport = httpx.ASGITransport(app=app)
    print(f"# load: {n} activities, concurrency {concurrency}, {n_req} reqs/endpoint (in-process ASGI)")
    print(f"{'endpoint':<32}{'p50(ms)':>9}{'p95(ms)':>9}{'p99(ms)':>9}{'req/s':>9}{'err':>5}")
    async with httpx.AsyncClient(transport=transport, base_url="http://t", timeout=120) as client:
        for method, path in endpoints:
            s = await _bench(client, method, path, h, n_req, concurrency)
            name = path if len(path) < 32 else "/projects/[id]" + path.split(pid)[-1]
            print(f"{name:<32}{s['p50']:>9.0f}{s['p95']:>9.0f}{s['p99']:>9.0f}{s['rps']:>9.0f}{s['errors']:>5}")
    return 0


if __name__ == "__main__":
    args = [int(x) for x in sys.argv[1:4]]
    raise SystemExit(asyncio.run(main(*args)))
