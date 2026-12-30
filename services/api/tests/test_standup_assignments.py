"""A spoken commitment can propose ownership but cannot assign a task by itself."""
import pytest
from fastapi.testclient import TestClient

from test_candidate_reviews import decide
from test_delegation import setup_team
from test_extraction import drain, ingest, source
from test_identity import app, command, login, task, write_task
from test_proposals import review


def prepare(app, *, hours=4, condition=""):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, owner, version, start, due = setup_team(alice, bob, ah, bh)
        item = task("PB-8", skills="Python", start=start, date=due, hours=hours)
        saved = write_task(alice, ah, p, version, item)
        text = f"09:01 Bob: I will implement PB-8 by {due}{condition}."
        queued = command(alice, ah, p, "meetings", saved.json()["version"],
                         {"type": "meetings", "source": source(text), "queueExtraction": True})
        assert queued.status_code == 200
    drain(app)
    return p, owner, due, text


def test_standup_to_accepted_assignment_and_verified_evidence(app):
    p, owner, due, text = prepare(app)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = login(a, "alice"), login(b, "bob")
        before = a.get(f"/projects/{p}").json()
        c, = before["extractions"][0]["candidates"]
        assert before["standupAssignments"] is True
        assert b.get(f"/projects/{p}").json()["standupAssignments"] is False

        def submit(client, headers):
            return decide(client, headers, p, before["version"], c, "commit",
                          owner=owner, due=due, proposeAssignment=True)
        assert submit(b, bh).status_code == 403
        saved = submit(a, ah)
        assert saved.status_code == 200, saved.text
        data = saved.json()
        q, = data["proposals"]
        assert q["status"] == "Pending" and q["patch"] == {"owner": owner}
        assert q["source"] == "SU-1@1" and q["quote"] == text
        assert q["evidence"]["candidateId"] == c["id"]
        assert data["extractions"][0]["candidates"][0]["reviews"][0]["proposalId"] == q["id"]
        assert submit(a, ah).json()["version"] == data["version"]
        assert data["tasks"] == before["tasks"] and len(data["commitments"]) == 1
        approved = review(a, ah, p, data["version"], q).json()
        assert approved["proposals"][0]["status"] == "Awaiting acceptance"
        assert approved["tasks"] == before["tasks"]
        accepted = review(b, bh, p, approved["version"], q, "accept")
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["tasks"][0]["owner"] == owner


@pytest.mark.parametrize("change", ["correct", "resolve"])
def test_old_commitment_stops_reserving_capacity_and_cannot_be_accepted(app, change):
    p, owner, due, _ = prepare(app)
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = login(a, "alice"), login(b, "bob")
        snap = a.get(f"/projects/{p}").json()
        c = snap["extractions"][0]["candidates"][0]
        data = decide(a, ah, p, snap["version"], c, "commit", owner=owner, due=due).json()
        payload = {"type": "delegations", "commitment": c["id"], "id": "PB-8", "owner": owner}
        assert command(a, ah, p, "delegations", data["version"], {**payload, "owner": snap["me"]}).status_code == 409
        made = command(a, ah, p, "delegations", data["version"], payload).json()
        q, = made["proposals"]
        approved = review(a, ah, p, made["version"], q).json()
        if change == "correct":
            after = ingest(a, ah, p, approved["version"], source("Bob: Correction", revision=1)).json()
        else:
            current = approved["extractions"][0]["candidates"][0]
            after = decide(a, ah, p, approved["version"], current, "resolve").json()
        assert after["proposals"][0]["status"] == "Stale"
        assert after["allocationOptions"][0]["candidates"][0]["reason"] == ""
        review(b, bh, p, after["version"], q, "accept")
        assert not a.get(f"/projects/{p}").json()["tasks"][0]["owner"]


@pytest.mark.parametrize("reason", ["overload", "condition", "date", "pause"])
def test_standup_assignment_rolls_back_both_writes(app, reason):
    condition = " if the tests pass" if reason == "condition" else ""
    p, owner, due, _ = prepare(app, hours=9 if reason == "overload" else 4, condition=condition)
    with TestClient(app) as a:
        h = login(a, "alice")
        snap = a.get(f"/projects/{p}").json()
        if reason == "pause":
            snap = command(a, h, p, "budget", snap["version"],
                           {"type": "budget", "policy": {**snap["policy"], "paused": True}}).json()
        c = snap["extractions"][0]["candidates"][0]
        result = decide(a, h, p, snap["version"], c, "commit", owner=owner, condition=condition,
                        due="2000-01-01" if reason == "date" else due, proposeAssignment=True)
        assert result.status_code == (409 if reason == "pause" else 422), result.text
        after = a.get(f"/projects/{p}").json()
        assert after["version"] == snap["version"] and not after["commitments"] and not after["proposals"]
