#!/usr/bin/env bash
# Verified PostgreSQL backup (pg_dump -Fc + pg_restore --list + SHA-256).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077

COMPOSE_FILE="${PB_COMPOSE_FILE:-compose.yaml}"
PROJECT_NAME="${PB_COMPOSE_PROJECT:-}"
DB_SERVICE="${PB_DB_SERVICE:-db}"
DB_USER="${POSTGRES_USER:-projectbrain}"
DB_NAME="${POSTGRES_DB:-projectbrain}"
OUT_PATH=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -f|--compose-file) COMPOSE_FILE="$2"; shift 2 ;;
    -p|--project-name) PROJECT_NAME="$2"; shift 2 ;;
    --service) DB_SERVICE="$2"; shift 2 ;;
    --user) DB_USER="$2"; shift 2 ;;
    --db) DB_NAME="$2"; shift 2 ;;
    --out) OUT_PATH="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

compose_cmd=(docker compose -f "$COMPOSE_FILE")
if [[ -n "$PROJECT_NAME" ]]; then
  compose_cmd=(docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE")
fi

if [[ -z "$OUT_PATH" ]]; then
  mkdir -p .local-backups
  stamp=$(date -u +"%Y%m%dT%H%M%SZ")
  OUT_PATH=".local-backups/projectbrain-${stamp}.dump"
else
  mkdir -p "$(dirname "$OUT_PATH")"
fi

"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null
"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_dump -U "$DB_USER" -Fc "$DB_NAME" > "$OUT_PATH"
[[ -s "$OUT_PATH" ]] || { echo "Backup archive is empty: $OUT_PATH" >&2; exit 1; }
"${compose_cmd[@]}" exec -T "$DB_SERVICE" pg_restore --list < "$OUT_PATH" >/dev/null

if command -v shasum >/dev/null 2>&1; then
  shasum -a 256 "$OUT_PATH" > "${OUT_PATH}.sha256"
elif command -v sha256sum >/dev/null 2>&1; then
  sha256sum "$OUT_PATH" > "${OUT_PATH}.sha256"
fi

echo "Verified backup created at $OUT_PATH"
