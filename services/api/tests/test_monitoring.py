from fastapi.testclient import TestClient
from test_identity import app, command, create, login, task, write_task
from test_proposals import review, replan
from test_artifacts import artifact, write


def test_review_successors(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        for i in range(1, 4):
            item = task(f"PB-{i}", deps=[f"PB-{i-1}"] if i>1 else [],
                        hours=8 if i<3 else None, date=f"2027-01-0{i+3}")
            assert write_task(client,h,p,i,item).status_code == 200
        response = replan(client,h,p,4,date="2027-01-06",option="Shift successors")
        assert response.status_code == 200, response.text
        q = response.json()["proposals"][0]
        assert [s["after"] for s in q["impact"]] == ["2027-01-07",""]
        assert response.json()["tasks"][0]["revision"] == 1
        result = review(client,h,p,5,q)
        assert result.status_code == 200, result.text
        assert {t["id"]:t["date"] for t in result.json()["tasks"]} == {
            "PB-1":"2027-01-06","PB-2":"2027-01-07","PB-3":"2027-01-06"}
        assert review(client,h,p,5,q).status_code == 200


def test_dashboard(app):
    with TestClient(app) as client:
        h = login(client,"alice")
        p = create(client,h)
        write_task(client,h,p,1,task("PB-1",date="2027-01-06",start="2027-01-05"))
        m = artifact("M-1","Milestone",approved=True,due="2027-01-04",links=["PB-1@1"])
        response = write(client,h,p,2,m,"milestones")
        assert response.status_code == 200, response.text
        risks = response.json()["findings"]
        assert any("Milestone" in r for r in risks)
        def send(route,v,**fields):
            return command(client,h,p,route,v,{"type":route,**fields})
        assert send("notifications",3,ids=["bogus"]).status_code == 409
        assert send("notifications",3,ids=risks).json()["read"] == risks
        note = dict(task="PB-1",question="Can we move this?")
        key = send("questions",4,**note).json()["notes"][0]["id"]
        assert send("questions",5,id=key,answer="Yes",**note).json()["notes"][0]["answer"] == "Yes"
        draft = send("reports",6).json()["reports"][0]
        assert not draft["approved"]
        assert send("reports",7,approve=draft["at"]).json()["reports"] == [{**draft,"approved":True}]
        assert send("reports",8,approve=draft["at"]).status_code == 409


def test_changed_successor_blocks_batch(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        write_task(client,h,p,1,task("PB-1",date="2027-01-04"))
        write_task(client,h,p,2,task("PB-2",deps=["PB-1"],date="2027-01-05"))
        res = replan(client,h,p,3,date="2027-01-08",option="Shift successors").json()
        q = res["proposals"][0]
        assert q["impact"][0]["after"]=="2027-01-11"
        successor = next(t for t in res["tasks"] if t["id"]=="PB-2")
        updated = write_task(client,h,p,4,{**successor,"title":"Changed"}).json()
        assert updated["proposals"][0]["status"]=="Stale"
        stale = review(client,h,p,5,q)
        assert stale.status_code == 200 and stale.json()["proposals"][0]["status"]=="Stale"
        assert stale.json()["tasks"] == updated["tasks"]
        current = client.get(f"/projects/{p}").json()
        assert next(t for t in current["tasks"] if t["id"]=="PB-1")["date"]=="2027-01-04"


def test_observer_sees_only_approved_reports(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice,"alice"), login(bob,"bob")
        p = create(alice,ah)
        invite = {"type":"invitations","email":"bob@example.test","role":"Observer"}
        code = command(alice,ah,p,"invitations",1,invite).json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}",json={"accept":True},headers=bh).status_code == 200
        path = f"/projects/{p}"
        v = alice.get(path).json()["version"]
        report = {"type":"reports"}
        draft = command(alice,ah,p,"reports",v,report).json()["reports"][0]
        assert bob.get(path).json()["reports"] == []
        approve = {**report,"approve":draft["at"]}
        assert command(bob,bh,p,"reports",v+1,approve).status_code == 403
        assert command(alice,ah,p,"reports",v+1,approve).status_code == 200
        observed = bob.get(path).json()
        assert observed["reports"] == [{**draft,"approved":True}]
        assert not observed["findings"] and not observed["currentReport"]


def test_b28_calendar_ics_and_digest_role_isolation_and_escaping(app):
    from projectbrain.exports import fold_ics_line
    with TestClient(app) as alice, TestClient(app) as bob, TestClient(app) as carol:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        login(carol, "carol")
        p = create(alice, ah)
        invite = {"type": "invitations", "email": "bob@example.test", "role": "Observer"}
        code = command(alice, ah, p, "invitations", 1, invite).json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        v = alice.get(f"/projects/{p}").json()["version"]
        secret_title = "హలో 🔐 Private roadmap\nATTENDEE:mailto:evil@example.com"
        r = write_task(alice, ah, p, v, task("PB-9", title=secret_title, start="2027-01-04", date="2027-01-08"))
        assert r.status_code == 200, r.text
        v = r.json()["version"]

        # Non-member isolation
        assert carol.get(f"/projects/{p}/calendar.ics").status_code == 404
        assert carol.get(f"/projects/{p}/digest").status_code == 404

        # Observer cannot fetch detailed task calendar ICS, and digest redacts unapproved/private details
        assert bob.get(f"/projects/{p}/calendar.ics").status_code == 403
        pre_digest = bob.get(f"/projects/{p}/digest")
        assert pre_digest.status_code == 200
        assert "none published yet" in pre_digest.text
        assert "Private roadmap" not in pre_digest.text and "PB-9" not in pre_digest.text

        # Draft + approve report so Observer digest exposes approved summary only
        draft = command(alice, ah, p, "reports", v, {"type": "reports"}).json()["reports"][0]
        v += 1
        assert command(alice, ah, p, "reports", v, {"type": "reports", "approve": draft["at"]}).status_code == 200
        obs_digest = bob.get(f"/projects/{p}/digest")
        assert obs_digest.status_code == 200
        assert "Workspace revision" in obs_digest.text
        assert "Private roadmap" not in obs_digest.text

        # Owner ICS export escapes CRLF property injection and folds <= 75 UTF-8 octets cleanly
        ics_resp = alice.get(f"/projects/{p}/calendar.ics")
        assert ics_resp.status_code == 200
        assert ics_resp.headers["content-type"].startswith("text/calendar")
        body = ics_resp.text
        assert "\r\nBEGIN:VEVENT\r\n" in body
        assert "ATTENDEE:mailto:" not in body.replace("\\nATTENDEE:mailto:", "")
        assert "\\nATTENDEE:mailto:evil@example.com" in body.replace("\r\n ", "")
        for physical in body.split("\r\n"):
            assert len(physical.encode("utf-8")) <= 75

        folded = fold_ics_line("SUMMARY:" + ("అ" * 40))
        for seg in folded.split("\r\n"):
            assert len(seg.encode("utf-8")) <= 75
            seg.encode("utf-8").decode("utf-8")

        owner_digest = alice.get(f"/projects/{p}/digest")
        assert owner_digest.status_code == 200
        assert "Status summary:" in owner_digest.text and "Latest approved snapshot" in owner_digest.text
