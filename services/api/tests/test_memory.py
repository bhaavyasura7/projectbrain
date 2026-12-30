"""B14 exact source claims, contradiction, temporal search, scoped deletion."""
from fastapi.testclient import TestClient
from test_identity import app, command, create, login, task, write_task
from test_extraction import source, ingest, extract, drain
from test_candidate_reviews import decide
from test_proposals import review


def draft(client,h,p,v,ref,value,line=1):
    return command(client,h,p,"memoryClaim",v,{"type":"memoryClaim","source":ref,"line":line,"subject":"Database choice","value":value})


def approve(client,h,p,v,c,**kw):
    return command(client,h,p,"memoryReview",v,{"type":"memoryReview","id":c["id"],"action":"approve","note":"Reviewed exact evidence",**kw})


def test_claims_contest_history_search_and_purge(app):
    with TestClient(app) as client:
        h=login(client,"alice")
        p=create(client,h)
        assert ingest(client,h,p,1,source("Maya: We decided PostgreSQL.")).status_code==200
        assert ingest(client,h,p,2,source("Ravi: We decided SQLite.",id="SU-2")).status_code==200
        assert draft(client,h,p,3,"SU-1@1","PostgreSQL",line=99).status_code==409
        a=draft(client,h,p,3,"SU-1@1","PostgreSQL")
        assert a.status_code==200,a.text
        data=a.json()
        assert data["memoryClaims"][0]["quote"]=="Maya: We decided PostgreSQL."
        assert data["memoryClaims"][0]["status"]=="Proposed"
        a=approve(client,h,p,data["version"],data["memoryClaims"][0])
        assert a.status_code==200,a.text
        a=draft(client,h,p,a.json()["version"],"SU-2@1","SQLite")
        assert a.status_code==200,a.text
        data=a.json()
        a=approve(client,h,p,data["version"],data["memoryClaims"][-1])
        assert a.status_code==200,a.text
        data=a.json()
        assert {c["status"] for c in data["memoryClaims"]}=={"Contested"}
        assert client.get(f"/projects/{p}/memory",params={"q":"database choice"}).json()["status"]=="known"
        multi = client.get(f"/projects/{p}/memory",params={"q":"PostgreSQL database"}).json()
        assert multi["status"]=="known" and "PostgreSQL" in multi["claims"][0]["value"]
        assert client.get(f"/projects/{p}/memory",params={"q":"nonexistent"}).json()["status"]=="unknown"
        assert client.get(f"/projects/{p}/memory",params={"as_of":"2000-01-01"}).json()["claims"]==[]
        corrected=ingest(client,h,p,data["version"],source("Ravi: Corrected choice PostgreSQL.",id="SU-2",revision=1))
        assert corrected.status_code==200,corrected.text
        data=corrected.json()
        assert {c["status"] for c in data["memoryClaims"]}=={"Current","Historical"}
        a=draft(client,h,p,data["version"],"SU-2@2","PostgreSQL")
        assert a.status_code==200,a.text
        data=a.json()
        a=approve(client,h,p,data["version"],data["memoryClaims"][-1],supersedes=data["memoryClaims"][0]["id"])
        assert a.status_code==200,a.text
        assert [c["status"] for c in a.json()["memoryClaims"]]==["Historical","Historical","Current"]
        purged=command(client,h,p,"purge",a.json()["version"],{"type":"purge","id":"SU-2"})
        assert purged.status_code==200,purged.text
        data=purged.json()
        assert len(data["sources"])==1 and len(data["memoryClaims"])==1
        assert "SQLite" not in str(data)
        assert ingest(client,h,p,data["version"],source("replay",id="SU-2")).status_code==409


def test_purge_extractions_commitments_applied_proposal_and_jobs(app):
    with TestClient(app) as client:
        h=login(client,"alice")
        p=create(client,h)
        assert write_task(client,h,p,1,task("PB-1")).status_code==200
        assert ingest(client,h,p,2,source("Maya: PB-1 is blocked by SECRET-fault.\nMaya: I will review PB-1 tomorrow.")).status_code==200
        assert extract(client,h,p,3).status_code==200
    drain(app)
    with TestClient(app) as client:
        h=login(client,"alice")
        snap=client.get(f"/projects/{p}").json()
        c,d=snap["extractions"][0]["candidates"]
        a=decide(client,h,p,snap["version"],c,"propose")
        assert a.status_code==200,a.text
        a=review(client,h,p,a.json()["version"],a.json()["proposals"][0])
        assert a.status_code==200,a.text
        # Task edit during approval invalidates the original commitment candidate.
        assert a.json()["tasks"][0]["status"]=="Blocked"
        r=command(client,h,p,"purge",a.json()["version"],{"type":"purge","id":"SU-1"})
        assert r.status_code==200,r.text
        data=r.json()
        assert not data["sources"] and not data["extractions"] and not data["proposals"] and not data["jobs"]
        assert data["tasks"][0]["status"]=="Blocked"
        assert "SECRET-fault" not in str(data)
        assert client.get(f"/projects/{p}/export").status_code==200
    drain(app)
    with TestClient(app) as client:
        login(client,"alice")
        assert not client.get(f"/projects/{p}").json()["jobs"]


def test_purge_requires_owner_and_scoped_search(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah,bh=login(alice,"alice"),login(bob,"bob")
        p=create(alice,ah)
        ingest(alice,ah,p,1,source("Private statement"))
        assert bob.get(f"/projects/{p}/memory").status_code==404
        invite=command(alice,ah,p,"invitations",2,{"type":"invitations","role":"Lead","email":"bob@example.test"})
        code=invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}",json={"accept":True},headers=bh).status_code==200
        snap=bob.get(f"/projects/{p}").json()
        assert command(bob,bh,p,"purge",snap["version"],{"type":"purge","id":"SU-1"}).status_code==403
