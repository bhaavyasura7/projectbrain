from fastapi.testclient import TestClient

from test_identity import app, command, login
from test_candidate_reviews import decide, prepare


def test_unlinked_commitment_to_reviewed_draft(app):
    p = prepare(app, "Maya: I will build the billing export tomorrow.")
    with TestClient(app) as c:
        h = login(c, "alice")
        snapshot = c.get(f"/projects/{p}").json()
        item, = snapshot["extractions"][0]["candidates"]
        assert item["suggestedTitle"] == "Build the billing export"
        assert not snapshot["tasks"]
        fields = dict(title=item["suggestedTitle"], date=item["due"], hours=4)
        def submit(**changes):
            return decide(c, h, p, snapshot["version"], item, "draft", draft={**fields, **changes})
        assert submit(owner=snapshot["me"]).status_code == 422
        saved = submit()
        assert saved.status_code == 200, saved.text
        data = saved.json()
        assert submit().json()["version"] == data["version"]
        task, = data["tasks"]
        assert task["status"] == "Draft" and not task["owner"]
        linked, = data["extractions"][0]["candidates"]
        assert linked["task"] == task["id"] and linked["taskRevision"] == task["revision"]
        assert "commit" in linked["actions"] and "draft" not in linked["actions"]
        assert submit(title="Another title").status_code == 409
        purged = command(c, h, p, "purge", data["version"], {"type":"purge", "id":"SU-1"})
        assert purged.status_code == 200, purged.text
        assert purged.json()["tasks"][0]["title"] == "[Purged source]"


def test_no_duplicate_or_ambiguous_draft(app):
    p = prepare(app, "Lee: I will build reports.\nLee: I will build reports tomorrow.\nLee: I will review PB-123.\nLee: I will ship if ready.")
    with TestClient(app) as c:
        h = login(c, "alice")
        data = c.get(f"/projects/{p}").json()
        first, second, unknown, conditional = data["extractions"][0]["candidates"]
        assert "draft" not in unknown["actions"] and "draft" not in conditional["actions"]
        saved = decide(c,h,p,data["version"],first,"draft",draft={"title":"Build reports"})
        assert saved.status_code == 200, saved.text
        assert decide(c,h,p,saved.json()["version"],second,"draft",draft={"title":"Build reports!"}).status_code == 422
        assert len(c.get(f"/projects/{p}").json()["tasks"]) == 1


def test_new_work_can_proceed_to_accepted_assignment(app):
    from test_delegation import setup_team
    from test_extraction import source, drain
    from test_proposals import review

    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = login(a, "alice"), login(b, "bob")
        p, owner, version, start, due = setup_team(a,b,ah,bh)
        statement = f"Bob: I will build the billing export by {due}."
        command(a,ah,p,"meetings",version,{"type":"meetings","source":source(statement),
                                           "queueExtraction":True}).raise_for_status()
    drain(app)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = login(a, "alice"), login(b, "bob")
        snap = a.get(f"/projects/{p}").json()
        item, = snap["extractions"][0]["candidates"]
        fields = {"title":item["suggestedTitle"], "start":start, "date":due, "hours":4}
        assert decide(b,bh,p,snap["version"],item,"draft",draft=fields).status_code == 403
        draft = decide(a,ah,p,snap["version"],item,"draft",draft=fields).json()
        linked, = draft["extractions"][0]["candidates"]
        proposed = decide(a,ah,p,draft["version"],linked,"commit",owner=owner,due=due,proposeAssignment=True)
        assert proposed.status_code == 200, proposed.text
        proposal, = proposed.json()["proposals"]
        assert proposal["quote"] == statement
        approved = review(a,ah,p,proposed.json()["version"],proposal).json()
        assert not approved["tasks"][0]["owner"]
        accepted = review(b,bh,p,approved["version"],proposal,"accept")
        assert accepted.json()["tasks"][0]["owner"] == owner
