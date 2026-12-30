#!/usr/bin/env bash
# Test the current checkout against a new PostgreSQL database. Never touch live data.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if ! docker info --format '{{.ServerVersion}}' >/dev/null; then
  echo "Docker is inaccessible. Start Docker Desktop and run this script from your Mac terminal." >&2
  exit 1
fi
project="projectbrain-verify-$(date +%s)-$$"
compose=(docker compose --project-name "$project" --file compose.verify.yaml)
cleanup() {
  "${compose[@]}" down --remove-orphans >/dev/null 2>&1 ||     printf 'Could not clean up disposable verification project %s.\n' "$project" >&2
}
trap cleanup EXIT
echo "Validating migrations and backend tests using isolated PostgreSQL..."
"${compose[@]}" up --build --abort-on-container-exit --exit-code-from api-test
echo "Docker PostgreSQL verification passed."
if command -v npm >/dev/null; then
  (cd apps/web && npm run check && npm test)
else
  echo "npm unavailable; frontend checks must be run separately." >&2
  exit 1
fi
echo "ProjectBrain verification completed. Existing live containers and volumes were not modified."
