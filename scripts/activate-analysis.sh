#!/usr/bin/env bash
# Deploy the API update on the existing local stack. No provider requests.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
docker compose config --quiet
docker compose up -d --build --wait api worker
docker compose exec -T api python - <<'PY'
import json
from urllib.request import urlopen
from projectbrain.candidate_reviews import CandidateCommand
from projectbrain.delegation import DelegateCommand
from projectbrain.routes import DeliverySettings
from projectbrain.sarvam import configured
from projectbrain.standup_ai import VERSION

def read(path):
    with urlopen("http://127.0.0.1:8000" + path, timeout=5) as response:
        return json.load(response)

if read("/health/ready").get("status") != "ready":
    raise SystemExit("API not ready")
spec = read("/openapi.json")
if any(path.endswith("/githubFixture") for path in spec["paths"]):
    raise SystemExit("Retired evidence replay route still active")
route = "/projects/{project_id}/standups/{source_ref}/analysis"
if "post" not in spec["paths"].get(route, {}):
    raise SystemExit("Standup analysis route is missing")
if "proposeAssignment" not in CandidateCommand.model_fields or "commitment" not in DelegateCommand.model_fields:
    raise SystemExit("Standup assignment support is missing")
if "draft" not in CandidateCommand.model_fields:
    raise SystemExit("Standup task creation is missing")
for path in ("deliveryAgent", "brief/answer", "brief/vectors", "triage", "candidates/{candidate_id}/review", "delegations", "meeting-sessions"):
    if "post" not in spec["paths"].get("/projects/{project_id}/" + path, {}):
        raise SystemExit("Missing endpoint " + path)
check = spec["components"]["schemas"]["ModelCheck"]
provider = check["properties"]["provider"]
if "provider" not in check["required"] or not (provider.get("const") == "sarvam" or provider.get("enum") == ["sarvam"]):
    raise SystemExit("Expected an explicit Sarvam provider")
if not {"assignments", "digestHour"} <= DeliverySettings.model_fields.keys():
    raise SystemExit("Delivery automation settings missing")
if not configured():
    raise SystemExit("API key missing. Check the private root .env and restart the API.")
print(f"API ready. {VERSION} registered. Brief, vector and triage routes registered. Evidence replay disabled. Sarvam key present. No model calls made.")
PY
