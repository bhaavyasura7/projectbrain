from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from test_identity import app, command, create, login, task, write_task


def replan(client, headers, project, version, key="PB-1", date="2027-01-05", option="Revise date", **changes):
    return command(client, headers, project, "replans", version,
                   {"type": "replans", "id": key, "date": date, "option": option, **changes})


def review(client, headers, project, version, proposal, op="approve", **changes):
    return command(client, headers, project, f"proposals/{proposal['id']}/{op}", version,
                   {"type": "proposals", "id": proposal["id"], "op": op, "revision": proposal["revision"],
                    "hash": proposal["hash"], **changes})


def test_approval_hash_audit_and_idempotent_replay(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        before = write_task(client, h, p, 1, task("PB-1")).json()["tasks"][0]
        response = replan(client, h, p, 2)
        assert response.status_code == 200, response.text
        snapshot = response.json()
        q = snapshot["proposals"][0]
        assert q["status"] == "Pending" and q["source"] == "PB-1@1"
        assert q["before"] == {"date": ""} and snapshot["tasks"][0] == before
        assert review(client, h, p, 3, q, hash="f"*64).status_code == 409
        assert review(client, h, p, 3, q, patch={"status": "Done"}).status_code == 422
        applied = review(client, h, p, 3, q)
        assert applied.status_code == 200, applied.text
        data = applied.json()
        assert data["tasks"][0]["date"] == "2027-01-05" and data["tasks"][0]["revision"] == 2
        assert data["proposals"][0]["status"] == "Applied"
        assert data["history"] == [before]
        assert any("Proposal applied:" in a["action"] for a in data["audit"])
        replay = review(client, h, p, 3, q)
        assert replay.status_code == 200, replay.text
        assert replay.json()["version"] == data["version"] and replay.json()["history"] == [before]


def test_t06_stale_guard_rebuild_and_rejection(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        write_task(client, h, p, 1, task("PB-1"))
        write_task(client, h, p, 2, task("PB-2", deps=["PB-1"]))
        q = replan(client, h, p, 3).json()["proposals"][0]
        assert q["guards"][0]["task"] == "PB-2"
        current = client.get(f"/projects/{p}").json()["tasks"][1]
        updated = write_task(client, h, p, 4, {**current, "title": "Changed guard"})
        assert updated.json()["proposals"][0]["status"] == "Stale"
        stale = review(client, h, p, 5, q)
        assert stale.status_code == 200, stale.text
        assert stale.json()["tasks"][0]["date"] == ""
        assert stale.json()["proposals"][0]["status"] == "Stale"
        rebuilt = review(client, h, p, 6, q, "rebuild")
        assert rebuilt.status_code == 200, rebuilt.text
        new = next(x for x in rebuilt.json()["proposals"] if x["status"] == "Pending")
        assert new["parent"] == q["id"] and new["revision"] == 2 and new["hash"] != q["hash"]
        reject = review(client, h, p, 7, new, "reject", reason="No longer needed")
        assert reject.status_code == 200, reject.text
        assert reject.json()["tasks"][0]["date"] == ""
        assert next(x for x in reject.json()["proposals"] if x["id"] == new["id"])["status"] == "Rejected"


def test_t12_role_revocation_and_cross_project(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, foreign = create(alice, ah), create(bob, bh, "Foreign")
        invite = command(alice, ah, p, "invitations", 1, {"type": "invitations", "role": "Lead", "email": "bob@example.test"})
        code = invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        v = alice.get(f"/projects/{p}").json()["version"]
        write_task(alice, ah, p, v, task("PB-1"))
        snapshot = replan(bob, bh, p, v+1).json()
        q = snapshot["proposals"][0]
        assert review(bob, bh, foreign, 1, q).status_code == 404
        member = next(x for x in snapshot["members"] if x["id"] == snapshot["me"])
        demotion = command(alice, ah, p, "members", v+2, {"type": "members", "member": {**member, "role": "Developer"}})
        assert demotion.status_code == 200, demotion.text
        assert review(bob, bh, p, v+3, q).status_code == 403
        assert alice.get(f"/projects/{p}").json()["tasks"][0]["date"] == ""


def test_edit_cycle_and_concurrent_duplicate(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        write_task(client, h, p, 1, task("PB-1"))
        write_task(client, h, p, 2, task("PB-2", deps=["PB-1"]))
        assert replan(client, h, p, 3, option="Resequence", deps=["PB-2"]).status_code == 422
        assert replan(client, h, p, 3, date="").status_code == 422
        q = replan(client, h, p, 3).json()["proposals"][0]
        edited = review(client, h, p, 4, q, "edit", patch={"date": "2027-01-06"}, target="PB-1", reason="Verified new target")
        assert edited.status_code == 200, edited.text
        q2 = next(x for x in edited.json()["proposals"] if x["status"] == "Pending")
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: review(client, h, p, 5, q2), range(2)))
        assert any(r.status_code == 200 for r in responses), [r.text for r in responses]
        assert all(r.status_code in (200, 409) for r in responses), [r.text for r in responses]
        final = client.get(f"/projects/{p}").json()
        assert final["tasks"][0]["revision"] == 2 and final["tasks"][0]["date"] == "2027-01-06"
        assert len(final["history"]) == 1
        assert sum("Proposal applied:" in a["action"] for a in final["audit"]) == 1


def test_stale_target_and_expired_proposal(app, monkeypatch):
    from datetime import timedelta
    from projectbrain import proposals
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        original = write_task(client, h, p, 1, task("PB-1")).json()["tasks"][0]
        q = replan(client, h, p, 2).json()["proposals"][0]
        changed = write_task(client, h, p, 3, {**original, "title": "New task title"})
        assert changed.status_code == 200
        rejected = review(client, h, p, 4, q)
        assert rejected.status_code == 200 and rejected.json()["proposals"][0]["status"] == "Stale"
        assert rejected.json()["tasks"][0]["date"] == ""
        q2 = replan(client, h, p, 5).json()["proposals"][0]
        future = proposals.now() + timedelta(days=2)
        monkeypatch.setattr(proposals, "now", lambda: future)
        expired = review(client, h, p, 6, q2)
        assert expired.status_code == 200, expired.text
        assert expired.json()["proposals"][0]["status"] == "Expired"
        assert expired.json()["tasks"][0]["date"] == ""


def test_approved_resequence_changes_only_target(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        write_task(client, h, p, 1, task("PB-1"))
        write_task(client, h, p, 2, task("PB-2"))
        snapshot = replan(client, h, p, 3, key="PB-2", option="Resequence", date="", deps=["PB-1"]).json()
        q = snapshot["proposals"][0]
        assert snapshot["tasks"][1]["deps"] == []
        result = review(client, h, p, 4, q)
        assert result.status_code == 200, result.text
        assert result.json()["tasks"][1]["deps"] == ["PB-1"]
        assert result.json()["tasks"][0]["revision"] == 1
        assert result.json()["tasks"][1]["revision"] == 2
