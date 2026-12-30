from fastapi.testclient import TestClient

from test_identity import app, command, create, login, task, write_task
from test_requirements import requirement, save


def artifact(key="ADR-1", kind="ADR", **changes):
    return requirement(key, kind=kind, **changes)


def write(client, headers, project, version, item, route=None):
    route = route or {"ADR": "adrs", "Document": "documents"}.get(item["kind"], "tests")
    return command(client, headers, project, route, version, {"type": route, "item": item})


def test_trace_history_and_manual_result_never_completes_task(app):
    with TestClient(app) as client:
        headers = login(client, "alice")
        p = create(client, headers)
        assert save(client, headers, p, 1, requirement(approved=True)).status_code == 200
        t = write_task(client, headers, p, 2, task("PB-1", requirement="REQ-1")).json()["tasks"][0]
        t2 = write_task(client, headers, p, 3, {**t, "title": "Revised"}).json()["tasks"][0]
        adr = write(client, headers, p, 4, artifact(approved=True, alternatives="Option B", links=["REQ-1@1", "PB-1@1"]))
        assert adr.status_code == 200, adr.text
        old = next(x for x in adr.json()["artifacts"] if x["id"] == "ADR-1")
        assert old["links"] == ["PB-1@1", "REQ-1@1"]
        edited = write(client, headers, p, 5, {**old, "body": "New rationale", "approved": False})
        assert edited.status_code == 200, edited.text
        assert old in edited.json()["artifacts"]
        doc = write(client, headers, p, 6, artifact("DOC-1", "Document", approved=True, links=["ADR-1@1"]))
        assert doc.status_code == 200, doc.text
        assert write(client, headers, p, 7, artifact("DOC-2", "Document", approved=True, links=["ADR-1@2"])).status_code == 422
        test = write(client, headers, p, 7, artifact("TEST-1", "Test case", approved=True, links=["REQ-1@1"]))
        assert test.status_code == 200, test.text
        result = write(client, headers, p, 8, artifact("RESULT-1", "Test result", approved=True, outcome="Pass", links=["TEST-1@1", "PB-1@2"]))
        assert result.status_code == 200, result.text
        assert next(x for x in result.json()["artifacts"] if x["id"] == "RESULT-1")["outcome"] == "Pass"
        assert result.json()["tasks"][0] == t2
        assert write_task(client, headers, p, 9, {**t2, "status": "Done"}).status_code == 422
        assert write(client, headers, p, 9, artifact("DOD-1", "Definition of done", approved=True)).status_code == 200


def test_artifact_scope_role_and_type_validation(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, foreign = create(alice, ah), create(bob, bh, "Foreign")
        assert write(bob, bh, foreign, 1, artifact(approved=True)).status_code == 200
        assert write(alice, ah, p, 1, artifact("DOC-1", "Document", links=["ADR-1@1"])).status_code == 422
        assert write(alice, ah, p, 1, artifact(), "documents").status_code == 422
        assert write(alice, ah, p, 1, artifact("RESULT-1", "Test result", outcome="Pass")).status_code == 422
        invite = command(alice, ah, p, "invitations", 1, {"type": "invitations", "role": "Developer", "email": "bob@example.test"})
        code = invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        version = bob.get(f"/projects/{p}").json()["version"]
        assert write(bob, bh, p, version, artifact(approved=True)).status_code == 403
        draft = write(bob, bh, p, version, artifact())
        assert draft.status_code == 200, draft.text
        assert save(alice, ah, p, version+1, requirement("ADR-1")).status_code == 422
        assert write_task(alice, ah, p, version+1, task("ADR-1")).status_code == 422
        assert write(alice, ah, p, version+1, artifact("ADR-1", "Document", revision=1)).status_code == 422


def test_qa_can_approve_manual_result_not_other_artifacts(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p = create(alice, ah)
        assert write(alice, ah, p, 1, artifact("TEST-1", "Test case", approved=True)).status_code == 200
        invite = command(alice, ah, p, "invitations", 2, {"type": "invitations", "role": "QA", "email": "bob@example.test"})
        code = invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        version = bob.get(f"/projects/{p}").json()["version"]
        assert write(bob, bh, p, version, artifact(approved=True)).status_code == 403
        result = write(bob, bh, p, version, artifact("RESULT-1", "Test result", approved=True, outcome="Fail", links=["TEST-1@1"]))
        assert result.status_code == 200, result.text
        assert next(x for x in result.json()["artifacts"] if x["id"] == "RESULT-1")["author"] == result.json()["me"]
        assert result.json()["events"] == []
