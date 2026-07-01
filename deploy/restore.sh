#!/usr/bin/env bash
# Production restore (A8): pull a pg_dump artifact from object storage and pg_restore it. RTO target ≤1h.
# Run from an image that has pg_restore. See docs/specs/backup-dr.md.
#
#   TL_DATABASE_URL=postgresql://...  ./deploy/restore.sh s3://my-bucket/throughline/throughline-<stamp>.dump
set -euo pipefail

: "${TL_DATABASE_URL:?set TL_DATABASE_URL}"
SRC="${1:?usage: restore.sh <object-store-uri-or-local-path>}"
LOCAL="/tmp/restore.dump"

case "${SRC}" in
  s3://*) aws s3 cp "${SRC}" "${LOCAL}" ;;
  *)      cp "${SRC}" "${LOCAL}" ;;
esac

echo "[restore] pg_restore ← ${SRC} (clean, single transaction)"
pg_restore --clean --if-exists --no-owner --single-transaction --dbname="${TL_DATABASE_URL}" "${LOCAL}"
echo "[restore] done"
