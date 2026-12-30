import hmac
import json
from fastapi.testclient import TestClient
from test_identity import app, command, create, login, task, write_task
from test_requirements import requirement, save
from test_artifacts import artifact, write

SECRET = "synthetic-fixture-only-key-0123456789"


def connect(app, c, h, p, monkeypatch):
    from test_integrations import _enable
    monkeypatch.setenv("PB_ENABLE_GITHUB", "1")
    app.state.github_webhook_secret = SECRET
    snap = c.get(f"/projects/{p}").json()
    scope = next(x["scope"] for x in snap["capabilities"] if x["name"] == "GitHub App")
    assert _enable(c, h, p, snap["version"], "GitHub App", scope).status_code == 200
    assert c.post(f"/projects/{p}/integrations/github/bind",
                  json={"repository": "acme/" + p}, headers=h).status_code == 200


def deliver(c, p, seq, task="PB-1", *, sha="a", ci=None):
    event = "check_run" if ci else "pull_request"
    payload = ({"conclusion": ci, "name": task + " tests", "head_sha": sha * 40}
               if ci else {"merged": True, "title": "Finish " + task, "head": {"sha": sha * 40}})
    data = json.dumps({"repository": {"full_name": "acme/" + p}, event: payload}).encode()
    return c.post("/webhooks/github", content=data, headers={
        "X-Hub-Signature-256": "sha256=" + hmac.digest(SECRET.encode(), data, "sha256").hex(),
        "X-GitHub-Delivery": f"{p}-{seq}", "X-GitHub-Event": event,
        "Content-Type": "application/json",
    })


def setup(c,h):
    p=create(c,h)
    assert save(c,h,p,1,requirement(approved=True)).status_code==200
    assert write_task(c,h,p,2,task("PB-1",requirement="REQ-1")).status_code==200
    return p


def checks(data):
    return {v["label"]:v["passed"] for v in data["verification"][0]["checks"]}


def test_replay_removed_and_manual_spoof_rejected(app):
    with TestClient(app) as c:
        h = login(c, "alice")
        p = setup(c, h)
        cmd = {"type": "githubFixture", "raw": "{}", "signature": "x"}
        assert command(c, h, p, "githubFixture", 3, cmd).status_code == 404
        assert command(c, h, p, "evidence", 3, cmd).status_code == 422
        assert not c.get(f"/projects/{p}").json()["events"]


def test_t05_merge_ci_qa_checklist_stale_and_failure(app,monkeypatch):
    with TestClient(app) as c:
        h=login(c,"alice")
        p=setup(c,h)
        assert write(c,h,p,3,artifact("TEST-1","Test case",approved=True,links=["REQ-1@1"])).status_code==200
        assert write(c,h,p,4,artifact("DOD-1","Definition of done",approved=True,body="Reviewed")).status_code==200
        connect(app, c, h, p, monkeypatch)
        def snapshot():
            return c.get(f"/projects/{p}").json()
        def record(item):
            return command(c, h, p, "evidence", snapshot()["version"], {"type": "evidence", "item": item})
        assert deliver(c, p, 1).json()["evidence_recorded"]
        assert not checks(snapshot())["QA · Original text"]
        assert deliver(c, p, 2, ci="success").json()["evidence_recorded"]
        assert checks(snapshot())["CI"]
        item={"id":"qa-1","kind":"QA","task":"PB-1","revision":1,"scope":"REQ-1@1","commit":"a"*40,
              "run":"human-1","detail":"Checked","criterion":"Original text","test":"TEST-1@1","outcome":"Passed"}
        for invalid in [{"test":"OTHER@1"},{"criterion":"different"},{"kind":"CI"},{"reviewer":"forged"}]:
            assert record({**item, **invalid}).status_code == 422
        assert checks(record(item).json())["QA · Original text"]
        item.pop("test")
        item.pop("criterion")
        assert checks(record({**item,"id":"check","kind":"Checklist DOD-1@1","check":"Reviewed"}).json())["DOD-1@1 · Reviewed"]
        assert checks(snapshot())["Live repository verification"]
        assert deliver(c, p, 3, ci="failure").status_code == 200
        assert not checks(snapshot())["CI"]
        assert deliver(c, p, 4, sha="b").status_code == 200
        assert not checks(snapshot())["QA · Original text"]
        t = snapshot()["tasks"][0]
        assert t["status"] == "Draft" and t["revision"] == 1
        updated = write_task(c,h,p,snapshot()["version"],{**t,"title":"Updated scope"})
        assert not checks(updated.json())["Merged PR"]


def test_purge_and_history(app,monkeypatch):
    from test_extraction import ingest, source
    with TestClient(app) as c:
        h=login(c,"alice")
        p=create(c,h)
        ingest(c,h,p,1,source("Source draft"))
        save(c,h,p,2,requirement(approved=True,source="SU-1@1"))
        write_task(c,h,p,3,task("PB-1",requirement="REQ-1"))
        connect(app, c, h, p, monkeypatch)
        assert deliver(c, p, 1).json()["evidence_recorded"]
        data = c.get(f"/projects/{p}").json()
        assert checks(data)["Merged PR"]
        purged = command(c,h,p,"purge",data["version"],{"type":"purge","id":"SU-1"})
        assert purged.status_code == 200, purged.text
        assert not purged.json()["events"]


def test_legacy_replay_cannot_surface_or_approve_a_release(app):
    from projectbrain.models import EvidenceEvent

    with TestClient(app) as client:
        project = setup(client, login(client, "alice"))
        before = client.get(f"/projects/{project}").json()

        async def insert_legacy_event():
            async with app.state.sessions.begin() as db:
                db.add(EvidenceEvent(
                    project_id=project, delivery="fixture-old", task_key="PB-1",
                    actor_id=before["me"], project_version=before["version"], fingerprint="a" * 64,
                    payload={"id": "fixture-old", "task": "PB-1", "revision": 1,
                             "origin": "Signed fixture", "scope": "REQ-1@1", "kind": "PR merged",
                             "commit": "a" * 40, "outcome": "Passed"},
                ))

        client.portal.call(insert_legacy_event)
        after = client.get(f"/projects/{project}").json()
        assert after["events"] == []
        assert not checks(after)["Merged PR"]
        assert not checks(after)["Live repository verification"]
        assert after["tasks"] == before["tasks"]
