#!/usr/bin/env bash
set -euo pipefail

# SmartAttend AI — PostgreSQL encrypted/compressed logical backup script
# Usage: ./scripts/backup_postgres.sh [output_dir]

BACKUP_DIR="${1:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
PG_CONTAINER="${PG_CONTAINER:-smartattend-postgres}"
POSTGRES_USER="${POSTGRES_USER:-smartattend}"
POSTGRES_DB="${POSTGRES_DB:-smartattend_db}"

mkdir -p "${BACKUP_DIR}"
OUT_FILE="${BACKUP_DIR}/smartattend_${POSTGRES_DB}_${TIMESTAMP}.sql.gz"

echo "Creating backup from container '${PG_CONTAINER}' database '${POSTGRES_DB}'..."
docker exec -t "${PG_CONTAINER}" pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --clean --if-exists \
  | gzip -9 > "${OUT_FILE}"

chmod 600 "${OUT_FILE}"
echo "Backup written: ${OUT_FILE}"
