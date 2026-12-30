#!/usr/bin/env bash
# Start the live local API. Existing config, accounts and database are preserved.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if ! docker info --format '{{.ServerVersion}}' >/dev/null; then
  echo "Docker is inaccessible. Start Docker Desktop and run this script from your Mac terminal." >&2
  exit 1
fi
if [[ ! -e .env ]]; then
  umask 077
  password="$(openssl rand -hex 32)"
  printf 'POSTGRES_PASSWORD=%s\nPB_INSECURE_LOCAL_COOKIE=1\nPB_PUBLIC_ORIGIN=http://localhost:3000\n' "$password" > .env
  unset password
  echo "Created private local .env."
fi
if [[ ! -e apps/web/.env.local ]]; then
  (
    umask 077
    printf 'NEXT_PUBLIC_API_BASE=/api\nPROJECTBRAIN_API_ORIGIN=http://localhost:8000\n' > apps/web/.env.local
  )
  echo "Configured frontend for live local API."
else
  echo "Existing apps/web/.env.local preserved. Confirm live API settings match docs/BACKEND.md."
fi
docker compose up -d --build
for i in {1..60}; do
  if curl --fail --silent http://localhost:8000/health/ready >/dev/null; then
    schema=$(curl --fail --silent --show-error http://localhost:8000/openapi.json)
    if [[ "$schema" == *"/githubFixture"* || "$schema" != *"/evidence"* ]]; then
      echo "The API on port 8000 is missing the current evidence changes. Check which process is serving the port." >&2
      exit 1
    fi
    echo "API ready. Repository replay disabled."
    if grep -q '^NEXT_PUBLIC_PB_LOCAL=1$' apps/web/.env.local; then
      echo "Local profile enabled. Choose Open workspace without entering credentials."
    else
      echo "For a new local account, run: docker compose exec api python -m projectbrain.accounts"
    fi
    echo "Start or restart the frontend: cd apps/web && npm run dev"
    echo "Open http://localhost:3000 (or the origin configured in your .env)."
    exit 0
  fi
  sleep 2
done
echo "API did not become ready. Inspect: docker compose logs --tail=100 api db" >&2
exit 1
