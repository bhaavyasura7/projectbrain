#!/usr/bin/env bash
# Explicit opt-in for the existing local PostgreSQL 17 Compose stack.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
if [[ -n "${COMPOSE_FILE:-}" || -e compose.override.yml || -e docker-compose.override.yml ]]; then
  echo "Custom Compose configuration detected. Review the vector override manually." >&2
  exit 1
fi
if [[ -e compose.override.yaml ]] && ! cmp -s compose.override.yaml compose.vector.yaml; then
  echo "Preserving existing compose.override.yaml. Merge the vector image setting manually." >&2
  exit 1
fi
docker compose config --quiet
docker compose -f compose.yaml -f compose.vector.yaml config --quiet
db() { docker compose exec -T db "$@"; }
version=$(db psql -X -U projectbrain -d projectbrain -Atc 'SHOW server_version_num')
[[ "$version" =~ ^17[0-9]{4}$ ]] || { echo "Existing PostgreSQL 17 database required." >&2; exit 1; }
bash scripts/verify-docker.sh
mkdir -p .local-backups
backup=$(mktemp .local-backups/pre-vector.XXXXXXXX)
db pg_dump -U projectbrain -Fc projectbrain > "$backup"
db pg_restore --list < "$backup" >/dev/null
echo "Private database backup at $backup"
if [[ ! -e compose.override.yaml ]]; then
  (set -C; cat compose.vector.yaml > compose.override.yaml)
fi
docker compose config --images | grep -Fxq 'pgvector/pgvector:1.0.0-pg17-bookworm' || { echo "Vector override not loaded." >&2; exit 1; }
bash scripts/activate-analysis.sh
db psql -X -v ON_ERROR_STOP=1 -U projectbrain -d projectbrain < scripts/vector.sql
db psql -X -v ON_ERROR_STOP=1 -U projectbrain -d projectbrain -c "SELECT extversion FROM pg_extension WHERE extname='vector'" -c "SELECT count(*) FROM pb_search.embedding"
echo "Vector store ready. Refresh Project brief and run a topic search."
