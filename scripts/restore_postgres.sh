#!/usr/bin/env bash
set -euo pipefail

# SmartAttend AI — PostgreSQL restore script
# Usage: ./scripts/restore_postgres.sh <backup_file.sql.gz>

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <backup_file.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

PG_CONTAINER="${PG_CONTAINER:-smartattend-postgres}"
POSTGRES_USER="${POSTGRES_USER:-smartattend}"
POSTGRES_DB="${POSTGRES_DB:-smartattend_db}"

echo "Restoring '${BACKUP_FILE}' into container '${PG_CONTAINER}' database '${POSTGRES_DB}'..."
gunzip -c "${BACKUP_FILE}" | docker exec -i "${PG_CONTAINER}" psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}"
echo "Restore complete."
