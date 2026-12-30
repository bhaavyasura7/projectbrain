from fastapi.testclient import TestClient
from projectbrain.delivery_agent import run_enabled
from test_identity import app, command, create, login, task, write_task
from test_proposals import review


def toggle(c, h, project, version, enabled):
    return command(c, h, project, "deliveryAgent", version, {"type":"deliveryAgent", "enabled":enabled})


def test_continuous_followups_and_dependency_review(app):
    with TestClient(app) as c:
        h = login(c, "alice")
        p = create(c, h)
        def snapshot():
            return c.get(f"/projects/{p}").json()
        def scan():
            c.portal.call(run_enabled, app.state.sessions)
            return snapshot()
        assert snapshot()["deliveryAgent"] is False
        for i in range(1,4):
            response = write_task(c,h,p,i,task(f"PB-{i}", start="2030-01-07", date="2030-01-07",
                                                deps=[f"PB-{i-1}"] if i>1 else [],hours=8))
            assert response.status_code == 200, response.text
        before = scan()
        assert not before["proposals"]
        active = toggle(c,h,p,before["version"],True)
        assert active.status_code == 200, active.text
        saved = active.json()
        proposal, = saved["proposals"]
        assert saved["tasks"] == before["tasks"]
        assert proposal["task"] == "PB-2" and proposal["patch"]["date"] == "2030-01-08"
        assert proposal["impact"][0]["after"] == "2030-01-09"
        assert scan()["version"] == saved["version"]
        assert snapshot()["deliveryChecked"]
        approved = review(c,h,p,saved["version"],proposal)
        assert approved.status_code == 200, approved.text
        data = approved.json()
        assert [t["date"] for t in sorted(data["tasks"], key=lambda x: x["id"])] == [
            "2030-01-07", "2030-01-08", "2030-01-09"]
        first = next(t for t in data["tasks"] if t["id"]=="PB-1")
        assert write_task(c,h,p,data["version"],{**first,"status":"Blocked"}).status_code == 200
        checked = scan()
        question, = checked["notes"]
        assert question["task"] == "PB-1" and "dependent task" in question["question"]
        assert scan()["version"] == checked["version"]
        stopped = toggle(c,h,p,checked["version"],False).json()
        second = next(t for t in data["tasks"] if t["id"]=="PB-2")
        assert write_task(c,h,p,stopped["version"],{**second,"status":"Blocked"}).status_code == 200
        assert len(scan()["notes"]) == 1


def test_schedule_one_digest_and_unique_assignment_requires_acceptance(app):
    from test_delegation import setup_team
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, person, version, start, end = setup_team(alice, bob, ah, bh)
        for key, hours in (("PB-1", 6), ("PB-2", 4)):
            data = write_task(alice, ah, p, version, task(
                key, skills="Python", hours=hours, start=start, date=end)).json()
            version = data["version"]
        settings = dict(type="deliveryAgent", enabled=True, assignments=True, digestHour=0)
        assert command(bob, bh, p, "deliveryAgent", version, settings).status_code == 403
        assert command(alice, ah, p, "deliveryAgent", version, {**settings,"digestHour":24}).status_code == 422
        saved = command(alice, ah, p, "deliveryAgent", version, settings).json()
        proposal, = saved["proposals"]
        assert proposal["patch"] == {"owner": person} and proposal["task"] == "PB-1"
        assert all(not t["owner"] for t in saved["tasks"])
        assert len([f for f in saved["findings"] if f.startswith("Daily summary")]) == 1
        alice.portal.call(run_enabled, app.state.sessions)
        assert alice.get(f"/projects/{p}").json()["version"] == saved["version"]
        approved = review(alice, ah, p, saved["version"], proposal).json()
        assert approved["proposals"][0]["status"] == "Awaiting acceptance"
        accepted = review(bob, bh, p, approved["version"], approved["proposals"][0], "accept").json()
        assert next(t["owner"] for t in accepted["tasks"] if t["id"] == "PB-1") == person
        stopped = toggle(alice, ah, p, accepted["version"], False).json()
        assert not stopped["assignmentWatch"] and stopped["digestHour"] is None
        assert not any(f.startswith("Daily summary") for f in stopped["findings"])


def test_worker_respects_calendar_and_does_not_reopen_rejected_assignment(app, monkeypatch):
    from datetime import date, timedelta
    import json
    from test_delegation import setup_team
    from test_integrations import _enable

    monkeypatch.setenv("PB_ENABLE_GCAL", "1")
    monkeypatch.setenv("PB_WORKDAY_HOURS", "6")
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, person, version, start, _ = setup_team(alice, bob, ah, bh)
        path = f"/projects/{p}"
        name = "Google free/busy"
        scope = next(c["scope"] for c in alice.get(path).json()["capabilities"] if c["name"] == name)
        enabled = _enable(alice, ah, p, version, name, scope).json()
        day = date.fromisoformat(start)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        item = task("PB-1", start=str(day), date=str(day), hours=5, skills="Python")
        assert write_task(alice, ah, p, enabled["version"], item).status_code == 200
        calendar = path + "/integrations/Google%20free%2Fbusy/calendar"
        slots = [{"start": f"{day}T09:00", "end": f"{day}T11:00"}]
        assert bob.post(calendar, data={"input": json.dumps(slots), "consent": "on"}, headers=bh).status_code == 200
        settings = dict(type="deliveryAgent", enabled=True, assignments=True)
        version = alice.get(path).json()["version"]
        assert not command(alice, ah, p, "deliveryAgent", version, settings).json()["proposals"]
        assert bob.post(calendar, data={"input": "[]", "consent": "on"}, headers=bh).status_code == 200
        alice.portal.call(run_enabled, app.state.sessions)
        data = alice.get(path).json()
        proposal, = data["proposals"]
        assert proposal["patch"] == {"owner": person}
        result = review(alice, ah, p, data["version"], proposal, "reject", reason="Keep unassigned")
        assert result.status_code == 200, result.text
        alice.portal.call(run_enabled, app.state.sessions)
        assert [q["status"] for q in alice.get(path).json()["proposals"]] == ["Rejected"]
