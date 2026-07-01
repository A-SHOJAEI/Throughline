#!/usr/bin/env bash
# Production backup (A8): pg_dump the database (custom format) and upload to object storage.
# Run on a schedule (cron / k8s CronJob) from an image that has pg_dump (the Postgres image or a backup
# sidecar). RPO is the cron interval (default nightly → ≤24h; tighten for ≤1h). See docs/specs/backup-dr.md.
#
#   TL_DATABASE_URL=postgresql://...  TL_BACKUP_BUCKET=s3://my-bucket/throughline  ./deploy/backup.sh
set -euo pipefail

: "${TL_DATABASE_URL:?set TL_DATABASE_URL (a libpq URL: postgresql://user:pass@host:port/db)}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="/tmp/throughline-${STAMP}.dump"

echo "[backup] pg_dump → ${OUT}"
pg_dump --format=custom --no-owner --dbname="${TL_DATABASE_URL}" --file="${OUT}"

if [ -n "${TL_BACKUP_BUCKET:-}" ]; then
  echo "[backup] uploading → ${TL_BACKUP_BUCKET}/throughline-${STAMP}.dump"
  # aws s3 cp / gsutil cp / az storage blob upload — pick your object store CLI:
  aws s3 cp "${OUT}" "${TL_BACKUP_BUCKET}/throughline-${STAMP}.dump"
else
  echo "[backup] TL_BACKUP_BUCKET unset — kept locally at ${OUT}"
fi
echo "[backup] done"
