#!/usr/bin/env bash
# Nightly backup of the TerraLink Postgres database and Storage folder (BACKEND_PLAN.md §1b, Phase 8).
#
# Usage:
#   DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:54322/postgres" \
#   STORAGE_DIR="./storage" \
#   BACKUP_DIR="/var/backups/terralink" \
#   BACKUP_REMOTE="gdrive:terralink-backups" \
#   ./scripts/backup.sh
#
# Cron example (02:30 every night):
#   30 2 * * * cd /path/to/TerraLink/server && ./scripts/backup.sh >> /var/log/terralink-backup.log 2>&1

set -euo pipefail

DATABASE_URL="${DATABASE_URL:-postgresql://postgres:postgres@127.0.0.1:54322/postgres}"
STORAGE_DIR="${STORAGE_DIR:-./storage}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
BACKUP_REMOTE="${BACKUP_REMOTE:-}"

STAMP="$(date -u +%Y-%m-%dT%H%M%SZ)"
OUT_DIR="${BACKUP_DIR}/${STAMP}"
mkdir -p "${OUT_DIR}"

echo "[${STAMP}] Dumping Postgres database..."
pg_dump --format=custom --no-owner --no-acl "${DATABASE_URL}" --file "${OUT_DIR}/terralink.dump"

if [ -d "${STORAGE_DIR}" ]; then
  echo "[${STAMP}] Archiving storage directory (${STORAGE_DIR})..."
  tar -czf "${OUT_DIR}/storage.tar.gz" -C "${STORAGE_DIR}" .
else
  echo "[${STAMP}] Storage directory ${STORAGE_DIR} not found; skipping storage archive."
fi

if [ -n "${BACKUP_REMOTE}" ]; then
  if command -v rclone >/dev/null 2>&1; then
    echo "[${STAMP}] Syncing ${OUT_DIR} to ${BACKUP_REMOTE}/${STAMP}..."
    rclone copy "${OUT_DIR}" "${BACKUP_REMOTE}/${STAMP}"
  else
    echo "[${STAMP}] WARNING: BACKUP_REMOTE is set but rclone is not installed." >&2
  fi
fi

echo "[${STAMP}] Pruning local backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -mindepth 1 -maxdepth 1 -type d -mtime "+${RETENTION_DAYS}" -exec rm -rf {} +

echo "[${STAMP}] Backup complete: ${OUT_DIR}"
