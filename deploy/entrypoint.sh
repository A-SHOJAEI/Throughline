#!/usr/bin/env bash
# Migrations-on-deploy, then start the requested process. `api` (default) runs alembic upgrade head
# then uvicorn; `worker` drains the durable job queue. The DB URL comes from TL_DATABASE_URL.
set -euo pipefail

ROLE="${1:-api}"

run_migrations() {
  if [ -n "${TL_DATABASE_URL:-}" ]; then
    echo "[entrypoint] running migrations (alembic upgrade head)"
    python -c "import os; from scheduling_platform import persistence; persistence.run_migrations(os.environ['TL_DATABASE_URL'])"
  else
    echo "[entrypoint] TL_DATABASE_URL unset — skipping migrations (dev)"
  fi
}

case "${ROLE}" in
  api)
    run_migrations
    exec uvicorn scheduling_platform.api:app --host 0.0.0.0 --port 8000
    ;;
  worker)
    # The worker drains the Redis queue (a thin runner module reads TL_* env and loops run_worker).
    exec python -m scheduling_platform.worker
    ;;
  *)
    echo "[entrypoint] unknown role: ${ROLE} (expected: api | worker)" >&2
    exit 64
    ;;
esac
