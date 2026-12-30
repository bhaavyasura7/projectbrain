"""B15 consented member declarations, revisioned owner review and stale checks."""
from fastapi.testclient import TestClient
from test_identity import app, command, create, login


def declare(client,h,p,v,member,**changes):
    return command(client,h,p,"capacityDeclare",v,{
        "type":"capacityDeclare","revision":member["revision"],"skills":"Python, SQL",
        "hours":20,"reserved":4,"starts":"2026-12-25","ends":"2027-01-10","consent":True,**changes})


def verify(client,h,p,v,member,**changes):
    return command(client,h,p,"profileReview",v,{
        "type":"profileReview","id":member["id"],"revision":member["revision"],"approve":True,**changes})


def test_review_revision_withdrawal_and_role_guards(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah,bh=login(alice,"alice"),login(bob,"bob")
        p=create(alice,ah)
        invite=command(alice,ah,p,"invitations",1,{"type":"invitations","role":"Developer","email":"bob@example.test"})
        code=invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}",json={"accept":True},headers=bh).status_code==200
        data=bob.get(f"/projects/{p}").json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        assert declare(bob,bh,p,data["version"],m,reserved=30).status_code==422
        assert declare(bob,bh,p,data["version"],m,ends="2025-01-01").status_code==422
        assert declare(bob,bh,p,data["version"],m,verified=True).status_code==422
        a=declare(bob,bh,p,data["version"],m)
        assert a.status_code==200,a.text
        data=a.json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        assert m["consent"] and not m["verified"] and m["hours"]==20
        assert verify(bob,bh,p,data["version"],m).status_code==403
        a=verify(alice,ah,p,data["version"],m)
        assert a.status_code==200,a.text
        data=a.json()
        verified=next(x for x in data["members"] if x["id"]==m["id"])
        assert verified["verified"] and verified["verifiedBy"]==data["me"]
        assert verified["revision"]==m["revision"]+1
        assert verify(alice,ah,p,data["version"],m).status_code==409
        a=declare(bob,bh,p,data["version"],verified,hours=12)
        assert a.status_code==200,a.text
        data=a.json()
        changed=next(m for m in data["members"] if m["id"]==data["me"])
        assert not changed["verified"] and changed["hours"]==12
        a=declare(bob,bh,p,data["version"],changed,consent=False,skills="",hours=0,reserved=0,starts="",ends="")
        assert a.status_code==200,a.text
        data=alice.get(f"/projects/{p}").json()
        withdrawn=next(m for m in data["members"] if m["id"]==changed["id"])
        assert not withdrawn["consent"] and not withdrawn["verified"] and not withdrawn["skills"]
        assert not any(r["id"]==withdrawn["id"] for r in data["profiles"])
        assert len(a.json()["profiles"])==4
        assert verify(alice,ah,p,data["version"],withdrawn).status_code==409


def test_membership_change_invalidates_review_and_cannot_forge_capacity(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah,bh=login(alice,"alice"),login(bob,"bob")
        p=create(alice,ah)
        invite=command(alice,ah,p,"invitations",1,{"type":"invitations","role":"Developer","email":"bob@example.test"})
        code=invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}",json={"accept":True},headers=bh).status_code==200
        data=bob.get(f"/projects/{p}").json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        a=declare(bob,bh,p,data["version"],m)
        data=a.json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        forged=command(alice,ah,p,"members",data["version"],{"type":"members","member":{**m,"verified":True}})
        assert forged.status_code==422
        a=verify(alice,ah,p,data["version"],m)
        assert a.status_code==200,a.text
        data=a.json()
        verified=next(x for x in data["members"] if x["id"]==m["id"])
        a=command(alice,ah,p,"members",data["version"],{"type":"members","member":{**verified,"role":"QA"}})
        assert a.status_code==200,a.text
        data=a.json()
        new=next(x for x in data["members"] if x["id"]==m["id"])
        assert new["role"]=="QA" and not new["verified"]
        assert verify(alice,ah,p,data["version"],new).status_code==409
