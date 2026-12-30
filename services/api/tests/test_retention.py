"""B23 source retention inspection and dry-run vs apply cleanup tests."""
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from projectbrain.retention import apply_retention
from test_extraction import ingest, source
from test_identity import app, command, create, login


def test_retention_dry_run_and_apply_respects_policy_and_project_scope(app):
    with TestClient(app) as client:
        headers = login(client, "alice")
        p1 = create(client, headers, name="Alpha", key="ret-p1")
        p2 = create(client, headers, name="Beta", key="ret-p2")

        assert ingest(client, headers, p1, 1, source("Two week old standup details.", id="SU-OLD", date="2026-12-10")).status_code == 200
        assert ingest(client, headers, p1, 2, source("Recent standup details.", id="SU-NEW", date="2026-12-20")).status_code == 200
        assert ingest(client, headers, p2, 1, source("Other project standup.", id="SU-OLD", date="2026-12-10")).status_code == 200

        snap = client.get(f"/projects/{p1}").json()
        policy = {**snap["policy"], "retention": 7}
        saved = command(client, headers, p1, "budget", snap["version"], {"type": "budget", "policy": policy})
        assert saved.status_code == 200, saved.text

        ref_now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)

        async def inspect():
            async with app.state.sessions.begin() as db:
                return await apply_retention(db, p1, reference_time=ref_now, dry_run=True)

        dry = client.portal.call(inspect)
        assert dry["dry_run"] is True
        assert dry["cutoff"] == "2026-12-19"
        assert [c["source_key"] for c in dry["candidates"]] == ["SU-OLD"]
        assert dry["purged"] == []
        assert len(client.get(f"/projects/{p1}").json()["sources"]) == 2

        async def enforce():
            async with app.state.sessions.begin() as db:
                return await apply_retention(db, p1, reference_time=ref_now, dry_run=False)

        applied = client.portal.call(enforce)
        assert applied["dry_run"] is False
        assert applied["purged"] == ["SU-OLD"]

        after_p1 = client.get(f"/projects/{p1}").json()
        assert [s["id"] for s in after_p1["sources"]] == ["SU-NEW"]
        assert any("Retention purge: 1 expired sources" in entry["action"] for entry in after_p1["audit"])
        # Replay of purged source key stays blocked.
        assert ingest(client, headers, p1, after_p1["version"], source("Replay", id="SU-OLD", date="2026-12-26")).status_code == 409
        # Unrelated project p2 remains completely untouched.
        after_p2 = client.get(f"/projects/{p2}").json()
        assert [s["id"] for s in after_p2["sources"]] == ["SU-OLD"]

        # Live retention HTTP endpoints enforce preview & owner-only purge cleanly
        preview_res = client.post(f"/projects/{p2}/retention/preview", headers=headers)
        assert preview_res.status_code == 200 and preview_res.json()["dry_run"] is True
        assert preview_res.json()["expired_count"] >= 0
        purge_res = client.post(
            f"/projects/{p2}/retention/purge",
            json={"expected_version": after_p2["version"]},
            headers=headers,
        )
        assert purge_res.status_code == 200 and "project" in purge_res.json()
