"""B17 greedy assignment and approval/acceptance constraints."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
from test_identity import app, login, create, command, task, write_task
from test_capacity import declare, verify
from test_proposals import review


def setup_team(alice,bob,ah,bh):
    p=create(alice,ah)
    inv=command(alice,ah,p,"invitations",1,{"type":"invitations","role":"Developer","email":"bob@example.test"})
    code=inv.json()["access"][0]["code"]
    assert bob.post(f"/auth/invitations/{code}",json={"accept":True},headers=bh).status_code==200
    data=bob.get(f"/projects/{p}").json()
    member=next(m for m in data["members"] if m["id"]==data["me"])
    today=datetime.now(ZoneInfo("Asia/Kolkata")).date()
    start=(today+timedelta(days=1)).isoformat()
    end=(today+timedelta(days=10)).isoformat()
    a=declare(bob,bh,p,data["version"],member,starts=start,ends=end,hours=10,reserved=2,skills="Python")
    assert a.status_code==200,a.text
    data=a.json()
    member=next(m for m in data["members"] if m["id"]==data["me"])
    a=verify(alice,ah,p,data["version"],member)
    assert a.status_code==200,a.text
    return p,member["id"],a.json()["version"],start,end


def delegate(client,h,p,v,key,owner):
    return command(client,h,p,"delegations",v,{"type":"delegations","id":key,"owner":owner})


def test_greedy_reservations_two_stage_acceptance_and_no_forgery(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah,bh=login(alice,"alice"),login(bob,"bob")
        p,owner,v,start,end=setup_team(alice,bob,ah,bh)
        drafts=[
            task("PB-1",skills="Python",hours=6,start=start,date=end,priority="High"),
            task("PB-2",skills="Python",hours=4,start=start,date=end,priority="Low"),
            task("PB-3",skills="Rust",hours=1,start=start,date=end),
            task("PB-4",skills="Python",hours=None,start=start,date=end),
            task("PB-5",skills="Python",hours=1),
        ]
        for t in drafts:
            r=write_task(alice,ah,p,v,t)
            assert r.status_code==200,r.text
            v=r.json()["version"]
        assert delegate(alice,ah,p,v,"PB-3",owner).status_code==422
        assert delegate(alice,ah,p,v,"PB-4",owner).status_code==422
        assert delegate(alice,ah,p,v,"PB-5",owner).status_code==422
        a=command(alice,ah,p,"autoAllocate",v,{"type":"autoAllocate"})
        assert a.status_code==200,a.text
        data=a.json()
        assert len(data["proposals"])==1
        q=data["proposals"][0]
        assert q["task"]=="PB-1" and q["status"]=="Pending" and q["patch"]["owner"]==owner
        assert all(not t["owner"] for t in data["tasks"])
        assert delegate(alice,ah,p,data["version"],"PB-2",owner).status_code==422
        assert review(bob,bh,p,data["version"],q,"accept").status_code==409
        assert review(bob,bh,p,data["version"],q,"approve").status_code==403
        a=review(alice,ah,p,data["version"],q,"approve")
        assert a.status_code==200,a.text
        data=a.json()
        assert data["proposals"][0]["status"]=="Awaiting acceptance"
        assert all(not t["owner"] for t in data["tasks"])
        assert review(alice,ah,p,data["version"],q,"accept").status_code==403
        a=review(bob,bh,p,data["version"],q,"accept")
        assert a.status_code==200,a.text
        data=a.json()
        assert data["proposals"][0]["status"]=="Applied"
        t=data["tasks"][0]
        assert t["owner"]==owner and t["revision"]==2 and t["status"]=="Draft"
        assert review(bob,bh,p,data["version"]-1,q,"accept").json()["version"]==data["version"]
        assert write_task(alice,ah,p,data["version"],{**t,"hours":20}).status_code==422
        assert delegate(alice,ah,p,data["version"],"PB-2",owner).status_code==422
        m=next(m for m in data["members"] if m["id"]==owner)
        a=declare(bob,bh,p,data["version"],m,consent=False,skills="",hours=0,reserved=0,starts="",ends="")
        assert a.status_code==200,a.text
        data=alice.get(f"/projects/{p}").json()
        assert data["tasks"][0]["owner"]==owner
        assert data["assignmentRisks"][0]["task"]=="PB-1"


def test_profile_change_and_predecessor_guard_stale(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah,bh=login(alice,"alice"),login(bob,"bob")
        p,owner,v,start,end=setup_team(alice,bob,ah,bh)
        a=write_task(alice,ah,p,v,task("PB-1",start=start,date=end,skills="Python",hours=2))
        v=a.json()["version"]
        a=write_task(alice,ah,p,v,task("PB-2",start=start,date=end,skills="Python",hours=2,deps=["PB-1"]))
        assert a.status_code==200,a.text
        v=a.json()["version"]
        assert delegate(alice,ah,p,v,"PB-2",owner).status_code==422
        a=delegate(alice,ah,p,v,"PB-1",owner)
        assert a.status_code==200,a.text
        data=a.json()
        q=data["proposals"][0]
        a=review(alice,ah,p,data["version"],q,"approve")
        assert a.status_code==200,a.text
        data=bob.get(f"/projects/{p}").json()
        m=next(m for m in data["members"] if m["id"]==owner)
        a=declare(bob,bh,p,data["version"],m,starts=start,ends=end,hours=10,reserved=2,skills="Python")
        assert a.status_code==200,a.text
        data=a.json()
        assert data["proposals"][0]["status"]=="Stale"
        a=review(bob,bh,p,data["version"],q,"accept")
        assert a.status_code==200,a.text
        assert a.json()["proposals"][0]["status"]=="Stale"
        assert all(not t["owner"] for t in a.json()["tasks"])
