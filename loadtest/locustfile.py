"""D4 HTTP load harness (deploy lane). Drives the read-heavy API mix + an occasional forecast submit against
the DEPLOYED stack seeded with a large (50k-100k activity) project — not the in-process test app.

Run (locust is a deploy-lane dependency, not in the base install):
    pip install locust
    TL_LOAD_TOKEN=<bearer> TL_LOAD_PROJECT=<uuid> \
      locust -f loadtest/locustfile.py --headless -u 200 -r 20 -t 5m --host https://<deployed-host>

Seed a large project first via the import endpoint or a DB fixture (see docs/reports/scale-load.md). The
token must carry a role/scope that can read the project (owner, or controls scoped to it).
"""
from __future__ import annotations

import os

from locust import HttpUser, between, task


class ControlsUser(HttpUser):
    """A practitioner browsing a large schedule: mostly reads, with an occasional async forecast submit."""
    wait_time = between(1, 4)

    def on_start(self):
        self.token = os.environ.get("TL_LOAD_TOKEN", "")
        self.project = os.environ.get("TL_LOAD_PROJECT", "")
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def _get(self, path, name=None):
        self.client.get(path, headers=self.headers, name=name or path)

    @task(8)
    def list_projects(self):
        self._get("/projects")

    @task(6)
    def project_cpm(self):
        self._get(f"/projects/{self.project}/cpm", name="/projects/[id]/cpm")

    @task(5)
    def project_activities(self):
        self._get(f"/projects/{self.project}/activities", name="/projects/[id]/activities")

    @task(4)
    def project_metrics(self):
        self._get(f"/projects/{self.project}/metrics", name="/projects/[id]/metrics")

    @task(3)
    def project_export(self):
        self._get(f"/projects/{self.project}/export?format=xer", name="/projects/[id]/export")

    @task(1)
    def submit_forecast(self):
        # the heavy async path: 202 + a job handle (the worker does the compute off the request thread)
        self.client.post(f"/projects/{self.project}/forecasts", json={}, headers=self.headers,
                         name="/projects/[id]/forecasts")
