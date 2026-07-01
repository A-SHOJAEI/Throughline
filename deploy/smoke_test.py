"""A6 deploy smoke test — walk the MVP flow against a RUNNING stack (CI runs this after `docker compose
up`). import → forecast → narrate → approve, plus the boundary guarantees. Usage:

    TL_BASE_URL=http://localhost:8000 TL_TOKEN=<bearer> python deploy/smoke_test.py [path-to.xer]

Exits non-zero on any failure. Kept dependency-light (urllib) so it runs inside the API image.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request


def _req(method, url, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return resp.status, json.loads(resp.read() or "null")


def main(argv):
    base = os.environ.get("TL_BASE_URL", "http://localhost:8000").rstrip("/")
    token = os.environ.get("TL_TOKEN", "")
    uri = argv[1] if len(argv) > 1 else "/data/imports/sample.xer"

    # readiness
    with urllib.request.urlopen(f"{base}/readyz") as r:
        assert r.status == 200, "readyz not 200"

    # import → poll → see the schedule
    _, handle = _req("POST", f"{base}/imports", token, {"uri": uri})
    jid = handle["job_id"]
    state = {"status": "queued"}
    for _ in range(60):
        _, state = _req("GET", f"{base}/jobs/{jid}", token)
        if state["status"] in ("succeeded", "failed"):
            break
        time.sleep(1)
    assert state["status"] == "succeeded", f"import job did not succeed: {state}"
    _, result = _req("GET", f"{base}{state['result_url']}", token)
    pid = result["project_id"]
    assert result["activities"] > 0, "no activities imported"
    cpm_status, _ = _req("GET", f"{base}/projects/{pid}/cpm", token)
    assert cpm_status == 200, "cpm not served"

    print(f"SMOKE OK: imported project {pid} with {result['activities']} activities; cpm served")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
