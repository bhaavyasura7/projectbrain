#!/usr/bin/env bash
# Verified PostgreSQL restore from a pg_dump custom archive.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

COMPOSE_FILE="${PB_COMPOSE_FILE:-compose.yaml}"
PROJECT_NAME="${PB_COMPOSE_PROJECT:-}"
DB_SERVICE="${PB_DB_SERVICE:-db}"
DB_USER="${POSTGRES_USER:-projectbrain}"
DB_NAME="${POSTGRES_DB:-projectbrain}"
BACKUP_PATH=""
CONFIRM_LIVE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -f|--compose-file) COMPOSE_FILE="$2"; shift 2 ;;
    -p|--project-name) PROJECT_NAME="$2"; shift 2 ;;
    --service) DB_SERVICE="$2"; shift 2 ;;
    --user) DB_USER="$2"; shift 2 ;;
    --db) DB_NAME="$2"; shift 2 ;;
    --file) BACKUP_PATH="$2"; shift 2 ;;
    --confirm-live) CONFIRM_LIVE=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$BACKUP_PATH" && -f "$BACKUP_PATH" ]] || { echo "Existing --file archive required." >&2; exit 2; }

if [[ "$COMPOSE_FILE" == "compose.yaml" && -z "$PROJECT_NAME" && "$CONFIRM_LIVE" -ne 1 ]]; then
  echo "Refusing to overwrite live compose.yaml database without --confirm-live." >&2
  exit 2
fi

if [[ -f "${BACKUP_PATH}.sha256" ]]; then
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 -c "${BACKUP_PATH}.sha256" >/dev/null
  elif command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "${BACKUP_PATH}.sha256" >/dev/null
  fi
fi

compose_cmd=(docker compose -f "$COMPOSE_FILE")
if [[ -n "$PROJECT_NAME" ]]; then
  compose_cmd=(docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE")
fi

"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null
"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_restore --list < "$BACKUP_PATH" >/dev/null
"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_restore \
  --clean --if-exists --no-owner --no-privileges \
  -U "$DB_USER" -d "$DB_NAME" < "$BACKUP_PATH"

table_count=$("${compose_cmd[@]}" exec -T "$DB_SERVICE" psql -X -U "$DB_USER" -d "$DB_NAME" -Atc \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
[[ "$table_count" -ge 1 ]] || { echo "Restore verification failed: no public tables found." >&2; exit 1; }

echo "Verified restore completed ($table_count public tables present)."
