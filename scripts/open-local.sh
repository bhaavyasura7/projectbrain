#!/usr/bin/env bash
# Start the existing local stack and bind the development UI to loopback only.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
bash scripts/start-local.sh
cd apps/web
exec npm run dev -- --hostname 127.0.0.1 --port 3000
