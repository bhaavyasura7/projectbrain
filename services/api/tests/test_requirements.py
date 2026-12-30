from fastapi.testclient import TestClient

from test_identity import app, command, create, login, task, write_task


def requirement(key="REQ-1", **changes):
    return {"id": key, "kind": "Requirement", "title": "Scope", "body": "Original text",
            "source": "Approved brief", "links": [], "revision": 0, "approved": False,
            "author": "untrusted", "at": "untrusted", **changes}


def save(client, headers, project, version, item):
    path = "requirements" if item["revision"] == 0 else f"requirements/{item['id']}/versions"
    return command(client, headers, project, path, version, {"type": "requirements", "item": item})


def test_immutable_versions_and_task_pin(app):
    with TestClient(app) as client:
        headers = login(client, "alice")
        project = create(client, headers)
        draft = save(client, headers, project, 1, requirement())
        assert draft.status_code == 200, draft.text
        v1 = draft.json()["artifacts"][0]
        assert v1["revision"] == 1 and v1["author"] == draft.json()["me"] and v1["at"] != "untrusted"
        assert write_task(client, headers, project, 2, task("PB-1", requirement="REQ-1")).status_code == 422
        approved = save(client, headers, project, 2, {**v1, "approved": True})
        assert approved.status_code == 200, approved.text
        v2 = approved.json()["artifacts"][1]
        linked = write_task(client, headers, project, 3, task("PB-1", requirement="REQ-1"))
        assert linked.status_code == 200, linked.text
        t1 = linked.json()["tasks"][0]
        assert t1["requirementRevision"] == 2
        v3 = save(client, headers, project, 4, {**v2, "body": "Changed scope", "approved": False})
        assert v3.status_code == 200, v3.text
        v4 = save(client, headers, project, 5, {**v3.json()["artifacts"][2], "approved": True})
        assert v4.status_code == 200, v4.text
        assert v4.json()["artifacts"][:2] == [v1, v2]
        edited = write_task(client, headers, project, 6, {**t1, "title": "Updated task"})
        assert edited.status_code == 200, edited.text
        assert edited.json()["tasks"][0]["requirementRevision"] == 2
        assert edited.json()["history"][0]["requirementRevision"] == 2
        assert save(client, headers, project, 7, v2).status_code == 409
        new_task = write_task(client, headers, project, 7, task("PB-2", requirement="REQ-1"))
        assert new_task.status_code == 200, new_task.text
        assert new_task.json()["tasks"][1]["requirementRevision"] == 4


def test_scope_validation_and_roles(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        project = create(alice, ah)
        foreign = create(bob, bh, "Foreign")
        assert save(bob, bh, foreign, 1, requirement("EXTERNAL", approved=True)).status_code == 200
        assert save(alice, ah, project, 1, requirement(links=["EXTERNAL@1"])).status_code == 422
        assert save(alice, ah, project, 1, requirement(links=["REQ-1@1"])).status_code == 422
        assert save(alice, ah, project, 1, requirement(links=["invalid"])).status_code == 422
        invitation = command(alice, ah, project, "invitations", 1, {"type": "invitations", "email": "bob@example.test", "role": "Developer"})
        code = invitation.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        version = bob.get(f"/projects/{project}").json()["version"]
        assert save(bob, bh, project, version, requirement(approved=True)).status_code == 403
        draft = save(bob, bh, project, version, requirement())
        assert draft.status_code == 200, draft.text
        assert save(alice, ah, project, version+1, requirement("REQ-2", approved=True, links=["REQ-1@1"])).status_code == 422
        assert save(alice, ah, project, version+1, requirement("REQ-2", links=["REQ-1@1"])).status_code == 200
