# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Queue worker entrypoint (A6): drain the durable Redis job queue, running real executors.

Configured from env: TL_REDIS_URL (the broker) + TL_DATABASE_URL (the store to persist into) +
TL_IMPORT_ROOT (the allowed import directory). Wires the real import executor (A3); forecast/scenario/
narrative executors are added in their phases. Run as `python -m scheduling_platform.worker`.
"""
from __future__ import annotations

import os

from . import executors, jobqueue, persistence


def _executor(store):
    import_exec = executors.import_executor(store, import_root=os.environ.get("TL_IMPORT_ROOT", "/data/imports"))

    def dispatch(kind, payload):
        if kind == "import":
            return import_exec(kind, payload)
        # forecast/scenario/narrative real executors are wired in their phases (F/G); fail loudly.
        raise NotImplementedError(f"no executor wired for job kind {kind!r}")

    return dispatch


def main() -> None:  # pragma: no cover - process entrypoint, exercised in deployment/CI, not unit tests
    redis_url = os.environ["TL_REDIS_URL"]
    store = persistence.SqlAlchemyStore(persistence.make_engine(os.environ["TL_DATABASE_URL"]))
    queue = jobqueue.RedisJobQueue(redis_url, executor=_executor(store))
    consumer = os.environ.get("TL_WORKER_NAME", "worker-1")
    print("[worker] draining queue (forever)", flush=True)
    try:
        while True:                          # a service worker blocks forever; run_worker returns on an
            queue.run_worker(consumer=consumer, block_ms=2000)   # idle poll, so re-enter to keep serving
    except KeyboardInterrupt:
        print("[worker] shutting down", flush=True)


if __name__ == "__main__":  # pragma: no cover
    main()
