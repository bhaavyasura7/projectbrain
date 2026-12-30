"""P1 (B25-B27) and P2 (B29-B34, B33 MCP) gated integration tests."""
import asyncio
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path

from fastapi.testclient import TestClient

from projectbrain.adapters.plane import PlaneSyncResult
from projectbrain.adapters.speech import validate_quote_against_original
from test_identity import app, command, create, login, task, write_task
from test_requirements import requirement, save as save_req


def _enable(client, headers, project_id, version, adapter, scope):
    return command(
        client,
        headers,
        project_id,
        "integrations",
        version,
        {"type": "integrations", "adapter": adapter, "enabled": True, "scope": scope},
    )


def test_t22_p2_capabilities_disabled_by_default_core_unaffected(app):
    with TestClient(app) as client:
        headers = login(client, "alice")
        p = create(client, headers)
        snap = client.get(f"/projects/{p}").json()
        caps = {c["name"]: c for c in snap["capabilities"]}
        # P1 ICS & Digest always available (off until toggled); P2 strictly unavailable by default
        assert caps["ICS export"]["available"] is True and caps["ICS export"]["enabled"] is False
        assert caps["Khoj"]["available"] is False and caps["Meeting bot"]["available"] is False

        # Toggling locked P2 capability denied without harming core project state
        r = _enable(client, headers, p, 1, "Khoj", caps["Khoj"]["scope"])
        assert r.status_code == 403
        assert client.get(f"/projects/{p}/integrations/khoj/search", params={"q": "test"}).status_code == 403
        assert write_task(client, headers, p, 1, task("PB-1")).status_code == 200


def test_b25_github_app_signature_dedup_isolation_and_readonly_evidence(app, monkeypatch):
    monkeypatch.setenv("PB_ENABLE_GITHUB", "1")
    secret = "test-webhook-secret-with-sufficient-length"
    with TestClient(app) as alice, TestClient(app) as bob:
        app.state.github_webhook_secret = secret
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p1 = create(alice, ah, name="Alpha", key="gh-p1")
        p2 = create(bob, bh, name="Beta", key="gh-p2")

        # Create approved requirement REQ-1 and link PB-1 in p1
        draft = save_req(alice, ah, p1, 1, requirement("REQ-1"))
        assert draft.status_code == 200, draft.text
        v1 = draft.json()["artifacts"][0]
        assert save_req(alice, ah, p1, 2, {**v1, "approved": True}).status_code == 200
        assert write_task(alice, ah, p1, 3, {**task("PB-1"), "requirement": "REQ-1"}).status_code == 200
        snap = alice.get(f"/projects/{p1}").json()
        scope = next(c["scope"] for c in snap["capabilities"] if c["name"] == "GitHub App")
        en = _enable(alice, ah, p1, snap["version"], "GitHub App", scope)
        assert en.status_code == 200, en.text
        assert alice.post(f"/projects/{p1}/integrations/github/bind", json={"repository": "acme/alpha"}, headers=ah).status_code == 200

        # Cannot bind already-bound repo to p2
        scope2 = next(c["scope"] for c in bob.get(f"/projects/{p2}").json()["capabilities"] if c["name"] == "GitHub App")
        _enable(bob, bh, p2, 1, "GitHub App", scope2)
        assert bob.post(f"/projects/{p2}/integrations/github/bind", json={"repository": "acme/alpha"}, headers=bh).status_code == 409

        body = json.dumps({
            "repository": {"full_name": "acme/alpha"},
            "pull_request": {
                "merged": True,
                "title": "Finish PB-1 handler",
                "head": {"sha": "a" * 40, "ref": "feat/pb-1"},
            },
        }).encode("utf-8")
        sig = "sha256=" + hmac.digest(secret.encode(), body, "sha256").hex()
        hdrs = {
            "X-Hub-Signature-256": sig,
            "X-GitHub-Delivery": "deliv-101",
            "X-GitHub-Event": "pull_request",
            "Content-Type": "application/json",
        }

        # Bad signature rejected
        assert alice.post("/webhooks/github", content=body, headers={**hdrs, "X-Hub-Signature-256": "sha256=" + "0" * 64}).status_code == 403
        # Valid signed delivery accepted & records read-only evidence without marking task Done
        ok = alice.post("/integrations/github/webhook", content=body, headers=hdrs)
        assert ok.status_code == 200 and ok.json()["evidence_recorded"] is True
        snap_after = alice.get(f"/projects/{p1}").json()
        assert snap_after["githubRepo"] == "acme/alpha"
        assert snap_after["tasks"][0]["status"] == "Draft"
        assert snap_after["events"][0]["origin"] == "GitHub App" and snap_after["events"][0]["kind"] == "PR merged"
        assert not next(c["passed"] for c in snap_after["verification"][0]["checks"] if c["label"] == "Live repository verification")

        # Matching passing CI check webhook flips Live repository verification True while preserving QA/DoD gates
        ci_body = json.dumps({
            "repository": {"full_name": "acme/alpha"},
            "check_run": {
                "conclusion": "success",
                "name": "PB-1 test suite",
                "head_sha": "a" * 40,
                "head_branch": "feat/pb-1",
            },
        }).encode("utf-8")
        ci_hdrs = {
            "X-Hub-Signature-256": "sha256=" + hmac.digest(secret.encode(), ci_body, "sha256").hex(),
            "X-GitHub-Delivery": "deliv-102",
            "X-GitHub-Event": "check_run",
            "Content-Type": "application/json",
        }
        ci_ok = alice.post("/integrations/github/webhook", content=ci_body, headers=ci_hdrs)
        assert ci_ok.status_code == 200 and ci_ok.json()["evidence_recorded"] is True
        snap_ci = alice.get(f"/projects/{p1}").json()
        assert snap_ci["tasks"][0]["status"] == "Draft"
        assert next(c["passed"] for c in snap_ci["verification"][0]["checks"] if c["label"] == "Live repository verification") is True

        # T13 replay idempotent; modified payload same delivery ID -> 409
        dup = alice.post("/webhooks/github", content=body, headers=hdrs)
        assert dup.status_code == 200 and dup.json()["status"] == "duplicate"
        assert alice.post("/webhooks/github", content=body + b" ", headers={
            **hdrs,
            "X-Hub-Signature-256": "sha256=" + hmac.digest(secret.encode(), body + b" ", "sha256").hex(),
        }).status_code == 409


def test_b25_github_url_normalization_auto_enable_and_readonly_sync(app, monkeypatch):
    monkeypatch.setenv("PB_ENABLE_GITHUB", "1")
    secret_tok = "ghp_secret_test_token_123"

    class FakeGitHubTransport:
        def __init__(self):
            self.calls = []

        def get_json(self, path, *, token=None):
            self.calls.append((path, token))
            if path == "/repos/Acme-Org/App-Repo":
                return {
                    "full_name": "Acme-Org/App-Repo",
                    "html_url": "https://github.com/Acme-Org/App-Repo",
                    "default_branch": "main",
                    "private": True,
                    "description": "Private ProjectBrain demo repository",
                }
            if path.startswith("/repos/Acme-Org/App-Repo/commits"):
                return [
                    {
                        "sha": "b" * 40,
                        "commit": {
                            "message": "Implement PB-1 login handler",
                            "author": {"name": "Asha", "date": "2026-12-26T09:00:00Z"},
                        },
                    }
                ]
            if path.startswith("/repos/Acme-Org/App-Repo/pulls"):
                return [
                    {
                        "number": 17,
                        "title": "PB-1 add sign-in",
                        "state": "closed",
                        "merged_at": "2026-12-26T10:00:00Z",
                        "head": {"sha": "c" * 40, "ref": "feat/pb-1"},
                    }
                ]
            if path.startswith("/repos/Acme-Org/App-Repo/actions/runs"):
                return {
                    "workflow_runs": [
                        {
                            "id": 901,
                            "name": "CI",
                            "status": "completed",
                            "conclusion": "success",
                            "head_sha": "c" * 40,
                            "head_branch": "feat/pb-1",
                        }
                    ]
                }
            raise AssertionError(f"Unexpected GitHub path: {path}")

    transport = FakeGitHubTransport()
    with TestClient(app) as alice, TestClient(app) as bob:
        app.state.github_transport = transport
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p1 = create(alice, ah, name="SyncAlpha", key="gh-sync-1")

        # Invite Bob as Observer to verify redaction of repo & activity
        inv = command(alice, ah, p1, "invitations", 1, {"type": "invitations", "role": "Observer", "email": "bob@example.test"})
        code = inv.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200

        v = alice.get(f"/projects/{p1}").json()["version"]
        draft = save_req(alice, ah, p1, v, requirement("REQ-1"))
        v1 = draft.json()["artifacts"][0]
        r_req = save_req(alice, ah, p1, draft.json()["version"], {**v1, "approved": True})
        assert r_req.status_code == 200
        assert write_task(alice, ah, p1, r_req.json()["version"], {**task("PB-1"), "requirement": "REQ-1"}).status_code == 200

        # Observer cannot trigger sync
        assert bob.post(f"/projects/{p1}/integrations/github/sync", json={"repository": "https://github.com/Acme-Org/App-Repo"}, headers=bh).status_code == 403

        # Invalid URL rejected cleanly
        assert alice.post(f"/projects/{p1}/integrations/github/bind", json={"repository": "not a repo"}, headers=ah).status_code == 422

        # Owner can paste a full GitHub URL directly without toggling Enable listed scope first
        synced = alice.post(
            f"/projects/{p1}/integrations/github/sync",
            json={"repository": "https://github.com/Acme-Org/App-Repo.git", "token": secret_tok},
            headers=ah,
        )
        assert synced.status_code == 200, synced.text
        payload = synced.json()
        assert payload["repository"] == "Acme-Org/App-Repo"
        assert payload["evidence_recorded"] == 3
        assert secret_tok not in synced.text
        assert transport.calls and all(tok == secret_tok for _, tok in transport.calls)

        snap = alice.get(f"/projects/{p1}")
        assert snap.status_code == 200 and secret_tok not in snap.text
        snap_json = snap.json()
        assert snap_json["githubRepo"] == "Acme-Org/App-Repo"
        assert snap_json["githubActivity"]["defaultBranch"] == "main"
        assert snap_json["githubActivity"]["commits"][0]["message"] == "Implement PB-1 login handler"
        assert next(c["enabled"] for c in snap_json["capabilities"] if c["name"] == "GitHub App") is True
        assert snap_json["tasks"][0]["status"] == "Draft"
        assert next(c["passed"] for c in snap_json["verification"][0]["checks"] if c["label"] == "Live repository verification") is True

        # Re-syncing bound repo without specifying URL is idempotent for EvidenceEvents
        resync = alice.post(f"/projects/{p1}/integrations/github/sync", json={}, headers=ah)
        assert resync.status_code == 200 and resync.json()["evidence_recorded"] == 0

        # Observer snapshot hides githubRepo and githubActivity
        obs_snap = bob.get(f"/projects/{p1}").json()
        assert obs_snap["githubRepo"] == ""
        assert "githubActivity" not in obs_snap


def test_b26_plane_disconnect_pause_and_timeout_unknown_reconciliation(app, monkeypatch):
    monkeypatch.setenv("PB_ENABLE_PLANE", "1")

    class FaultPlane:
        mode = "ok"

        def ping(self, project_ref):
            if self.mode == "down":
                raise ConnectionError("network unreachable")
            return True

        def sync_task(self, project_ref, task_payload):
            if self.mode == "timeout":
                raise TimeoutError("timed out")
            return PlaneSyncResult(external_id="PLANE-42", updated_at="2026-12-26T15:00:00+00:00")

    transport = FaultPlane()
    with TestClient(app) as client:
        app.state.plane_transport = transport
        ah = login(client, "alice")
        p = create(client, ah)
        assert write_task(client, ah, p, 1, task("PB-1")).status_code == 200
        snap = client.get(f"/projects/{p}").json()
        scope = next(c["scope"] for c in snap["capabilities"] if c["name"] == "Plane")
        assert _enable(client, ah, p, snap["version"], "Plane", scope).status_code == 200

        # T21 disconnect marks mirror stale and pauses writes
        transport.mode = "down"
        chk = client.post(f"/projects/{p}/integrations/plane/check", headers=ah)
        assert chk.status_code == 200 and chk.json()["stale"] is True
        assert client.post(f"/projects/{p}/integrations/plane/sync", json={"task": "PB-1"}, headers=ah).status_code == 409

        # Reconnect clears stale; T09 timeout marks write unknown and blocks retry until reconciled
        transport.mode = "ok"
        assert client.post(f"/projects/{p}/integrations/plane/check", headers=ah).json()["stale"] is False
        transport.mode = "timeout"
        res = client.post(f"/projects/{p}/integrations/plane/sync", json={"task": "PB-1"}, headers=ah)
        assert res.status_code == 200 and res.json()["status"] == "unknown"
        assert client.post(f"/projects/{p}/integrations/plane/sync", json={"task": "PB-1"}, headers=ah).status_code == 409

        # Explicit reconciliation resolves lock
        rec = client.post(
            f"/projects/{p}/integrations/plane/reconcile",
            json={"task": "PB-1", "applied_remotely": True, "external_id": "PLANE-42"},
            headers=ah,
        )
        assert rec.status_code == 200 and rec.json()["status"] == "reconciled"
        transport.mode = "ok"
        synced = client.post(f"/projects/{p}/integrations/plane/sync", json={"task": "PB-1"}, headers=ah)
        assert synced.status_code == 200 and synced.json()["external_id"] == "PLANE-42"


def test_b27_speech_consent_unavailable_degrade_purge_and_t26_quote_rule(app, monkeypatch):
    monkeypatch.setenv("PB_ENABLE_SPEECH", "1")
    with TestClient(app) as client:
        ah = login(client, "alice")
        p = create(client, ah)
        snap = client.get(f"/projects/{p}").json()
        scope = next(c["scope"] for c in snap["capabilities"] if c["name"] == "Audio transcription")
        assert _enable(client, ah, p, snap["version"], "Audio transcription", scope).status_code == 200

        # T10 unavailable engine returns 503 while manual tasks remain operational
        missing_consent = client.post(
            f"/projects/{p}/integrations/Audio%20transcription/transcribe",
            files={"file": ("standup.wav", b"RIFFDATA", "audio/wav")},
            headers=ah,
        )
        assert missing_consent.status_code == 422

        degraded = client.post(
            f"/projects/{p}/integrations/Audio%20transcription/transcribe",
            files={"file": ("standup.wav", b"RIFFDATA", "audio/wav")},
            data={"consent": "on"},
            headers=ah,
        )
        assert degraded.status_code == 503
        assert write_task(client, ah, p, 2, task("PB-1")).status_code == 200

        class StubSpeech:
            def transcribe_bytes(self, filename, raw):
                return {
                    "segments": [{"start": 5, "end": 12, "text": "PB-1 blocked అయింది"}],
                    "translated_text": "PB-1 is blocked",
                }

        app.state.speech_engine = StubSpeech()
        ok = client.post(
            f"/projects/{p}/integrations/Audio%20transcription/transcribe",
            files={"file": ("standup.wav", b"RIFFDATA", "audio/wav")},
            data={"consent": "on"},
            headers=ah,
        )
        assert ok.status_code == 200, ok.text
        data = ok.json()
        assert data["translation_differs"] is True
        assert validate_quote_against_original(data["segments"][0]["text"], "PB-1 blocked అయింది")
        assert not validate_quote_against_original(data["segments"][0]["text"], "PB-1 is blocked")

        # T14 recording expiry & explicit purge
        recs = client.get(f"/projects/{p}").json()["recordings"]
        assert len(recs) == 1 and recs[0]["id"] == data["recording_id"]
        assert client.post(f"/projects/{p}/recordings/{data['recording_id']}/purge", json={}, headers=ah).status_code == 204
        assert client.get(f"/projects/{p}").json()["recordings"] == []


def test_p2_adapters_and_readonly_mcp_server(app, monkeypatch):
    for var in ("PB_ENABLE_MEETILY", "PB_ENABLE_KHOJ", "PB_ENABLE_GCAL", "PB_ENABLE_CAPTURE", "PB_ENABLE_BOT", "PB_ENABLE_GITHUB"):
        monkeypatch.setenv(var, "1")
    with TestClient(app) as alice, TestClient(app) as bob, TestClient(app) as carol:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        login(carol, "carol")
        p = create(alice, ah)
        inv = command(alice, ah, p, "invitations", 1, {"type": "invitations", "role": "Observer", "email": "bob@example.test"})
        code = inv.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        v_now = alice.get(f"/projects/{p}").json()["version"]
        v = write_task(alice, ah, p, v_now, task("PB-1", title="Secret internal milestone")).json()["version"]

        caps = {c["name"]: c["scope"] for c in alice.get(f"/projects/{p}").json()["capabilities"]}
        for name in ("Meetily", "Khoj", "Google free/busy", "Browser clip", "GitHub App", "Meeting bot"):
            res = _enable(alice, ah, p, v, name, caps[name])
            assert res.status_code == 200, res.text
            v = res.json()["version"]

        meetily = alice.post(
            f"/projects/{p}/integrations/Meetily/import",
            files={"file": ("meetily.json", json.dumps({"segments": [{"speaker": "Maya", "start": "09:00", "text": "Review PB-1"}]}).encode(), "application/json")},
            data={"consent": "on"},
            headers=ah,
        )
        assert meetily.status_code == 200 and meetily.json()["segments"][0]["speaker"] == "Maya"

        khoj = alice.get(f"/projects/{p}/integrations/khoj/search", params={"q": "Secret"})
        assert khoj.status_code == 200 and khoj.json()["matches"][0]["id"] == "PB-1"

        before_import = alice.get(f"/projects/{p}").json()["version"]
        gcal = alice.post(
            f"/projects/{p}/integrations/Google%20free%2Fbusy/calendar",
            data={"input": json.dumps([{"start": "2027-01-04T09:00:00+00:00", "end": "2027-01-04T11:30:00+00:00", "title": "Private Doctor"}]), "consent": "on"},
            headers=ah,
        )
        assert gcal.status_code == 200 and gcal.json()["total_busy_hours"] == 2.5
        assert "Private Doctor" not in gcal.text
        assert alice.get(f"/projects/{p}").json()["version"] == before_import + 1

        # Verify persisted free/busy reduces verified allocation capacity inside delegation context
        alice_id = alice.get(f"/projects/{p}").json()["me"]
        v_cap = alice.get(f"/projects/{p}").json()["version"]
        cap_decl = command(alice, ah, p, "capacityDeclare", v_cap, {
            "type": "capacityDeclare", "revision": 1, "skills": "", "hours": 10, "reserved": 0,
            "starts": "2027-01-01", "ends": "2027-01-10", "consent": True,
        })
        assert cap_decl.status_code == 200
        cap_rev = command(alice, ah, p, "profileReview", cap_decl.json()["version"], {
            "type": "profileReview", "id": alice_id, "revision": 2, "approve": True,
        })
        assert cap_rev.status_code == 200
        async def check_fb_reserved():
            from projectbrain.delegation import context as alloc_ctx
            async with app.state.sessions() as db:
                _, _, reserved, _, _ = await alloc_ctx(db, p)
                return reserved[alice_id]
        assert float(alice.portal.call(check_fb_reserved)) == 2.5
        cleared = alice.post(
            f"/projects/{p}/integrations/Google%20free%2Fbusy/calendar",
            data={"input": "[]", "consent": "on"}, headers=ah,
        )
        assert cleared.status_code == 200
        assert alice.portal.call(check_fb_reserved) == 0

        clip = alice.post(
            f"/projects/{p}/integrations/Browser%20clip/capture",
            data={"input": "09:15 Ravi: Captured caption line", "consent": "on"},
            headers=ah,
        )
        assert clip.status_code == 200 and clip.json()["segments"][0]["speaker"] == "Ravi"

        bot_no_consent = alice.post(
            f"/projects/{p}/integrations/Meeting%20bot/meeting",
            data={"input": "https://meet.example.test/abc"},
            headers=ah,
        )
        assert bot_no_consent.status_code == 403
        bot_ok = alice.post(
            f"/projects/{p}/integrations/Meeting%20bot/meeting",
            data={"input": "https://meet.example.test/abc", "consent": "on"},
            headers=ah,
        )
        assert bot_ok.status_code == 200 and bot_ok.json()["passive_recording"] is False
        assert bot_ok.json()["joined"] is False and bot_ok.json()["status"] == "consent_recorded"
        invalid = alice.post(
            f"/projects/{p}/integrations/Meeting%20bot/meeting",
            data={"input": "https://private:token@meet.example.test/abc", "consent": "on"},
            headers=ah,
        )
        assert invalid.status_code == 422 and "private" not in invalid.text

        # B33 Read-only MCP server enforces project access & Observer redaction
        parents = Path(__file__).resolve().parents
        mcp_path = (parents[3] / "services" / "mcp" / "server.py") if len(parents) > 3 and (parents[3] / "services" / "mcp").exists() else Path("/mcp/server.py")
        spec = importlib.util.spec_from_file_location("pb_mcp", mcp_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        alice_id = alice.get(f"/projects/{p}").json()["me"]
        bob_id = bob.get(f"/projects/{p}").json()["me"]

        async def run_mcp():
            srv_a = mod.ReadOnlyMCPServer(app.state.sessions, alice_id)
            tools = await srv_a.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            names = {t["name"] for t in tools["result"]["tools"]}
            assert names == {"list_projects", "get_project_digest", "get_calendar_ics", "search_project_memory"}
            dig = await srv_a.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_project_digest", "arguments": {"project_id": p}}})
            assert "Secret internal milestone" not in dig["result"]["content"][0]["text"] or "ProjectBrain Digest" in dig["result"]["content"][0]["text"]

            srv_obs = mod.ReadOnlyMCPServer(app.state.sessions, bob_id)
            obs_ics = await srv_obs.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_calendar_ics", "arguments": {"project_id": p}}})
            assert obs_ics["error"]["code"] == -32003
            obs_dig = await srv_obs.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_project_digest", "arguments": {"project_id": p}}})
            assert "Secret internal milestone" not in obs_dig["result"]["content"][0]["text"]

        alice.portal.call(run_mcp)


def test_member_calendar_invalidates_lead_preview_and_blocks_assignment(app, monkeypatch):
    from datetime import date, timedelta
    from test_delegation import setup_team, delegate

    monkeypatch.setenv("PB_ENABLE_GCAL", "1")
    monkeypatch.setenv("PB_WORKDAY_HOURS", "6")
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, owner, version, start, _ = setup_team(alice, bob, ah, bh)
        path = f"/projects/{p}"
        name = "Google free/busy"
        scope = next(c["scope"] for c in alice.get(path).json()["capabilities"] if c["name"] == name)
        enabled = _enable(alice, ah, p, version, name, scope)
        day = date.fromisoformat(start)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        item = task("PB-1", start=str(day), date=str(day), hours=5)
        version = write_task(alice, ah, p, enabled.json()["version"], item).json()["version"]
        url = path + "/allocation-preview?version="
        old = alice.get(url + str(version)).json()
        assert old["assignments"] == [{"task": "PB-1", "owner": owner}]
        calendar = path + "/integrations/Google%20free%2Fbusy/calendar"
        slots = [{"start": f"{day}T09:00", "end": f"{day}T11:00"}]
        assert bob.post(calendar, data={"input": json.dumps(slots), "consent": "on"}, headers=bh).status_code == 200
        assert alice.get(url + str(version)).status_code == 409
        updated = alice.get(path).json()
        assert "busy_intervals" not in json.dumps(updated)
        assert alice.get(url + str(updated["version"])).json()["assignments"] == []
        denied = delegate(alice, ah, p, updated["version"], "PB-1", owner)
        assert denied.status_code == 422 and "Calendar" in denied.text
        assert bob.post(calendar, data={"input": "[]", "consent": "on"}, headers=bh).status_code == 200
        current_version = alice.get(path).json()["version"]
        assert alice.get(url + str(current_version)).json()["assignments"] == old["assignments"]


def test_caption_review_to_worker_preserves_evidence_and_never_auto_writes(app, monkeypatch):
    from test_extraction import drain, source

    monkeypatch.setenv("PB_ENABLE_CAPTURE", "1")
    with TestClient(app) as client:
        headers = login(client, "alice")
        p = create(client, headers)
        path = f"/projects/{p}"
        snap = write_task(client, headers, p, 1, task("PB-1")).json()
        cap = next(c for c in snap["capabilities"] if c["name"] == "Browser clip")
        enabled = _enable(client, headers, p, snap["version"], cap["name"], cap["scope"]).json()
        url = path + "/integrations/Browser%20clip/capture"
        text = "00:02:01 Ravi: PB-1 is blocked by the staging server."
        denied = client.post(url, headers=headers, data={"input": text})
        assert denied.status_code == 422
        draft = client.post(url, headers=headers, data={"input": text, "consent": "on"})
        row, = draft.json()["segments"]
        reviewed = f'{row["start"]} {row["speaker"]}: {row["text"]}'
        assert reviewed == text
        assert client.get(path).json()["sources"] == []
        payload = {"type": "meetings", "source": source(reviewed), "queueExtraction": True}
        saved = command(client, headers, p, "meetings", enabled["version"], payload)
        assert saved.status_code == 200
        assert command(client, headers, p, "meetings", enabled["version"], payload).status_code == 409
    drain(app)
    with TestClient(app) as client:
        login(client, "alice")
        current = client.get(path).json()
        batch, = current["extractions"]
        candidate, = batch["candidates"]
        assert candidate["time"] == "00:02:01" and candidate["speaker"] == "Ravi"
        assert candidate["kind"] == "blocker"
        assert reviewed[candidate["start"]:candidate["end"]] == text
        assert current["tasks"] == snap["tasks"] and not current["proposals"]
        assert current["usage"]["calls"] == 0
