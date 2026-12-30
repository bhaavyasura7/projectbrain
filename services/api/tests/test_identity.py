import asyncio
import re

import pytest
from fastapi.testclient import TestClient

from projectbrain.accounts import add_user
from projectbrain.config import Settings
from projectbrain.db import Base
from projectbrain.main import create_app

ORIGIN = "http://testserver"
PASSWORD = "synthetic-test-password"


@pytest.fixture
def app(tmp_path):
    app = create_app(Settings(f"sqlite+aiosqlite:///{tmp_path / 'identity.db'}", False, ORIGIN))

    async def setup():
        async with app.state.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with app.state.sessions.begin() as db:
            for name in ["alice", "bob", "carol"]:
                await add_user(db, f"{name}@example.test", name, PASSWORD)

    asyncio.run(setup())
    return app


def login(client, name):
    page = client.get("/auth/login")
    nonce = re.search(r'name="nonce" type="hidden" value="([^"]+)"', page.text).group(1)
    response = client.post("/auth/login", data={"email": f"{name}@example.test", "password": PASSWORD, "nonce": nonce},
                           headers={"Origin": ORIGIN}, follow_redirects=False)
    assert response.status_code == 303, response.text
    assert "HttpOnly" in response.headers.get_list("set-cookie")[0]
    session = client.get("/auth").json()
    return {"Origin": ORIGIN, "X-CSRF-Token": session["csrf"], "Idempotency-Key": "test-create-1"}


def create(client, headers, name="Alpha", key="test-create-1"):
    response = client.post("/projects", json={"name": name, "zone": "Asia/Kolkata"}, headers={**headers, "Idempotency-Key": key})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def command(client, headers, project, route, version, command):
    return client.post(f"/projects/{project}/{route}", json={"expected_version": version, "command": command}, headers=headers)


def test_authentication_csrf_and_logout(app):
    with TestClient(app) as client:
        assert client.get("/auth").status_code == 401
        assert client.post("/auth/login", data={"email": "alice@example.test", "password": PASSWORD, "nonce": "forged"}, headers={"Origin": ORIGIN}).status_code == 403
        headers = login(client, "alice")
        assert client.post("/projects", json={"name": "A", "zone": "Asia/Kolkata"}, headers={**headers, "Origin": "https://untrusted.test"}).status_code == 403
        assert client.post("/projects", json={"name": "A", "zone": "Asia/Kolkata"}, headers={**headers, "X-CSRF-Token": "bad"}).status_code == 403
        token = client.cookies.get("pb_session")
        assert client.post("/auth/logout", headers=headers, json={}).status_code == 204
        client.cookies.set("pb_session", token)
        assert client.get("/auth").status_code == 401


def test_t01_project_isolation_and_idempotent_creation(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        a, b = create(alice, ah), create(bob, bh, "Beta")
        assert a != b
        assert create(alice, ah) == a
        assert alice.post("/projects", json={"name": "Different", "zone": "Asia/Kolkata"}, headers=ah).status_code == 409
        assert alice.get("/auth").json()["projects"] == [{"id": a, "name": "Alpha"}]
        for suffix in ("", "/export"):
            assert alice.get(f"/projects/{b}{suffix}").status_code == 404
            assert bob.get(f"/projects/{a}{suffix}").status_code == 404
        assert command(bob, bh, a, "invitations", 1, {"type": "invitations", "email": "carol@example.test", "role": "Lead"}).status_code == 404
        snapshot = alice.get(f"/projects/{a}").json()
        assert snapshot["members"][0]["id"] == snapshot["me"]
        assert snapshot["members"][0]["verified"] is False
        assert snapshot["tasks"] == [] and snapshot["policy"]["monthly_inr"] == 0


def test_invite_recipient_binding_observer_redaction_and_revocation(app):
    with TestClient(app) as alice, TestClient(app) as bob, TestClient(app) as carol:
        ah, bh, ch = login(alice, "alice"), login(bob, "bob"), login(carol, "carol")
        project = create(alice, ah)
        invite = {"type": "invitations", "email": "bob@example.test", "role": "Observer"}
        r = command(alice, ah, project, "invitations", 1, invite)
        assert r.status_code == 200, r.text
        code = r.json()["access"][0]["code"]
        assert carol.post(f"/auth/invitations/{code}", json={"accept": True}, headers=ch).status_code == 404
        assert bob.get("/auth").json()["pending"][0]["id"] == code
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 404
        s = bob.get(f"/projects/{project}").json()
        assert s["members"] == [s["members"][0]] and s["members"][0]["role"] == "Observer"
        assert s["access"] == [] and s["invitations"] == []
        assert all(a["actor"] == "Project member" for a in s["audit"])
        assert bob.get(f"/projects/{project}/export").status_code == 403
        assert command(bob, bh, project, "invitations", s["version"], invite).status_code == 403
        own = alice.get(f"/projects/{project}").json()
        member = next(m for m in own["members"] if m["id"] == s["me"])
        change = {"type": "members", "member": {**member, "active": False}}
        assert command(alice, ah, project, "members", own["version"] - 1, change).status_code == 409
        r = command(alice, ah, project, "members", own["version"], change)
        assert r.status_code == 200, r.text
        assert bob.get(f"/projects/{project}").status_code == 404
        assert bob.get("/auth").json()["projects"] == []


def test_revoke_invitation_and_unknown_routes_fail_closed(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        project = create(alice, ah)
        r = command(alice, ah, project, "invitations", 1, {"type": "invitations", "email": "bob@example.test", "role": "Developer"})
        code = r.json()["access"][0]["code"]
        r = command(alice, ah, project, "invitationActions", 2, {"type": "invitationActions", "action": "revoke", "code": code})
        assert r.status_code == 200 and not r.json()["access"], r.text
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 404
        assert command(alice, ah, project, "extract", 3, {"type": "extract", "id": "x"}).status_code == 404


def task(key, **changes):
    return {"id": key, "title": "Implement " + key, "criteria": "Review manually", "labels": "", "skills": "",
            "hours": 4, "priority": "High", "status": "Draft", "start": "", "date": "", "owner": "",
            "deps": [], "requirement": "", "revision": 0, **changes}


def write_task(client, headers, project, version, item, remove=False):
    return command(client, headers, project, "tasks", version, {"type": "tasks", "task": item, "remove": remove})


def test_t04_task_crud_cycle_and_history(app):
    with TestClient(app) as alice:
        headers = login(alice, "alice")
        project = create(alice, headers)
        a = write_task(alice, headers, project, 1, task("PB-1"))
        assert a.status_code == 200, a.text
        b = write_task(alice, headers, project, 2, task("PB-2", deps=["PB-1"]))
        assert b.status_code == 200, b.text
        current = b.json()["tasks"][0]
        cycle = write_task(alice, headers, project, 3, {**current, "deps": ["PB-2"]})
        assert cycle.status_code == 422 and "cycle" in cycle.json()["detail"]
        assert alice.get(f"/projects/{project}").json()["version"] == 3
        assert write_task(alice, headers, project, 3, current, True).status_code == 422
        updated = write_task(alice, headers, project, 3, {**current, "status": "Backlog", "date": "2027-01-01"})
        assert updated.status_code == 200, updated.text
        assert updated.json()["history"][0] == current
        assert write_task(alice, headers, project, 4, current).status_code == 409
        assert write_task(alice, headers, project, 4, {**updated.json()["tasks"][0], "status": "Done"}).status_code == 422
        b = updated.json()["tasks"][1]
        assert write_task(alice, headers, project, 4, b, True).status_code == 200
        persisted = alice.get(f"/projects/{project}").json()
        assert len(persisted["tasks"]) == 1 and len(persisted["history"]) == 2


def test_task_scope_and_validation(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        a, b = create(alice, ah), create(bob, bh, "Beta")
        assert write_task(alice, ah, a, 1, task("PB-1")).status_code == 200
        assert write_task(bob, bh, b, 1, task("PB-2", deps=["PB-1"])).status_code == 422
        assert write_task(bob, bh, a, 2, task("PB-3")).status_code == 404
        for invalid in ({"hours": -1}, {"date": "2027-02-30"}, {"owner": "forged"}, {"requirement": "REQ-1"}, {"status": "Done"}):
            assert write_task(bob, bh, b, 1, task("PB-2", **invalid)).status_code == 422
        assert write_task(bob, bh, b, 1, task("PB-1")).status_code == 200
        assert alice.get(f"/projects/{a}").json()["tasks"][0]["id"] == "PB-1"


def test_source_versions_consent_and_isolation(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        a, b = create(alice, ah), create(bob, bh, "Beta")
        source = {"id": "SU-1", "text": "09:30 Alice: PB-1 is blocked\nUnknown statement", "date": "2026-12-25",
                  "consent": False, "revision": 0, "author": "forged", "at": "forged"}
        def ingest(c, h, p, v, s, route="meetings"):
            return command(c, h, p, route, v, {"type": route, "source": s})
        assert ingest(alice, ah, a, 1, source).status_code == 422
        r = ingest(alice, ah, a, 1, {**source, "consent": True})
        assert r.status_code == 200, r.text
        first = r.json()["sources"][0]
        assert first["revision"] == 1 and first["author"] == r.json()["me"] and first["at"] != "forged"
        assert ingest(bob, bh, a, 2, {**source, "consent": True}).status_code == 404
        assert bob.get(f"/projects/{b}").json()["sources"] == []
        r = ingest(alice, ah, a, 2, {**source, "consent": True, "revision": 1, "text": "Corrected"})
        assert r.status_code == 200, r.text
        assert r.json()["sources"][0] == first and r.json()["sources"][1]["revision"] == 2
        assert ingest(alice, ah, a, 3, {**source, "consent": True, "revision": 1}).status_code == 409
        checkin = ingest(alice, ah, a, 3, {**source, "id": "CI-1", "consent": True, "text": "Planned: tests"}, "checkins")
        assert checkin.status_code == 200


def test_transcript_exact_spans_and_unknowns():
    from projectbrain.sources import segments
    text = "09:30 Priya: తెలుగు text\r\n\r\nUnknown statement\n25:00 Wrong: time"
    values = list(segments(text))
    assert len(values) == 3
    assert values[0]["start"] == "09:30:00" and values[0]["speaker"] == "Priya"
    assert values[1]["start"] is None and values[1]["speaker"] is None
    assert values[2]["start"] is None
    for segment in values:
        assert text[segment["span_start"]:segment["span_end"]] == segment["text"]


def test_local_profile_is_separate_persistent_and_opt_in(app):
    from dataclasses import replace
    origin = "http://localhost:3000"
    headers = {"Origin":origin, "X-PB-Local-Key":"a"*64}
    with TestClient(app) as client:
        other = create(client,login(client,"alice"))
        assert client.post("/auth/local",headers=headers).status_code == 404
        initial = app.state.settings
        app.state.settings = replace(initial,public_origin=origin,local_key="a"*64)
        assert client.post("/auth/local",headers={"Origin":origin}).status_code == 403
        assert client.post("/auth/local",headers={**headers,"Origin":"https://other.example"}).status_code == 403
        assert client.post("/auth/local",headers=headers,follow_redirects=False).status_code == 303
        assert client.get(f"/projects/{other}").status_code == 404
        session = client.get("/auth").json()
        assert not session["projects"]
        local = create(client,{"Origin":origin,"X-CSRF-Token":session["csrf"]},"Personal")
        snapshot = client.get(f"/projects/{local}").json()
        assert [member["id"] for member in snapshot["members"]] == [snapshot["me"]]
        for field in ("tasks", "events", "sources", "artifacts", "proposals", "commitments",
                      "memoryClaims", "extractions", "reports", "runs", "invitations", "agenda"):
            assert snapshot[field] == [], field
        client.cookies.clear()
        assert client.post("/auth/local",headers=headers,follow_redirects=False).status_code == 303
        assert client.get("/auth").json()["projects"] == [{"id":local,"name":"Personal"}]
        app.state.settings = initial
        assert client.get("/auth").status_code == 401


def test_login_throttling_and_security_headers(app):
    with TestClient(app) as client:
        page = client.get("/auth/login")
        assert page.headers["x-content-type-options"] == "nosniff"
        assert page.headers["x-frame-options"] == "DENY"
        assert page.headers["referrer-policy"] == "no-referrer"
        nonce = re.search(r'name="nonce" type="hidden" value="([^"]+)"', page.text).group(1)
        for _ in range(6):
            res = client.post(
                "/auth/login",
                data={"email": "alice@example.test", "password": "wrong-password", "nonce": nonce},
                headers={"Origin": ORIGIN},
                follow_redirects=False,
            )
            assert res.status_code == 401
        blocked = client.post(
            "/auth/login",
            data={"email": "alice@example.test", "password": PASSWORD, "nonce": nonce},
            headers={"Origin": ORIGIN},
            follow_redirects=False,
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
