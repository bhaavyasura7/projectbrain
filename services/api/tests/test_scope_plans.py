"""B16: requirement coverage, batch approval and revision guards."""
from fastapi.testclient import TestClient
from test_identity import app, login, create, command, task, write_task
from test_requirements import save, requirement
from test_extraction import source, ingest


def plan(client, h, p, v, items, ref="REQ-1@1"):
    return command(client,h,p,"plans",v,{"type":"plans","source":ref,"items":items})


def decide(client,h,p,v,row,action="approve",**changes):
    return command(client,h,p,"planReview",v,{"type":"planReview","id":row["id"],"hash":row["hash"],"action":action,"note":"Reviewed coverage",**changes})


def drafts():
    return [
        task("PB-2", title="API",criteria="API works",requirement="REQ-1",deps=["PB-1"],hours=None),
        task("PB-1", title="Database",criteria="Database works",requirement="REQ-1")
    ]


def test_scope_plan_atomic_apply_coverage_and_duplicate_guards(app):
    with TestClient(app) as client:
        h=login(client,"alice")
        p=create(client,h)
        r=save(client,h,p,1,requirement(approved=True,body="Database works\nAPI works"))
        assert r.status_code==200,r.text
        items=drafts()
        assert plan(client,h,p,2,items[:1]).status_code==422
        assert plan(client,h,p,2,[{**items[0],"criteria":"Invented"},items[1]]).status_code==422
        assert plan(client,h,p,2,[{**items[0],"date":"2027-01-01"},items[1]]).status_code==422
        assert plan(client,h,p,2,[items[0],{**items[1],"deps":["PB-2"]}]).status_code==422
        assert plan(client,h,p,2,[items[0],{**items[1],"title":" api "}]).status_code==422
        a=plan(client,h,p,2,items)
        assert a.status_code==200,a.text
        data=a.json()
        assert not data["tasks"] and data["scopePlans"][0]["status"]=="Pending"
        q=data["scopePlans"][0]
        assert q["coverage"]==2 and q["items"][0]["hours"] is None
        assert plan(client,h,p,data["version"],items).status_code==409
        assert decide(client,h,p,data["version"],q,hash="0"*64).status_code==409
        a=decide(client,h,p,data["version"],q)
        assert a.status_code==200,a.text
        result=a.json()
        assert result["scopePlans"][0]["status"]=="Applied"
        assert {t["id"] for t in result["tasks"]}=={"PB-1","PB-2"}
        assert all(t["status"]=="Draft" and t["owner"]=="" and t["date"]=="" and t["requirementRevision"]==1 for t in result["tasks"])
        assert next(t for t in result["tasks"] if t["id"]=="PB-2")["deps"]==["PB-1"]
        replay=decide(client,h,p,data["version"],q)
        assert replay.status_code==200 and replay.json()["version"]==result["version"]
        assert len(replay.json()["tasks"])==2


def test_scope_staleness_and_partial_coverage(app):
    with TestClient(app) as client:
        h=login(client,"alice")
        p=create(client,h)
        req=save(client,h,p,1,requirement(approved=True,body="Database works\nAPI works")).json()["artifacts"][0]
        r=write_task(client,h,p,2,drafts()[1])
        assert r.status_code==200,r.text
        a=plan(client,h,p,3,drafts()[:1])
        assert a.status_code==200,a.text
        data=a.json()
        q=data["scopePlans"][0]
        a=save(client,h,p,data["version"],{**req,"body":"Different scope","approved":True})
        assert a.status_code==200,a.text
        data=a.json()
        assert data["scopePlans"][0]["status"]=="Stale"
        a=decide(client,h,p,data["version"],q)
        assert a.status_code==200,a.text
        assert len(a.json()["tasks"])==1 and a.json()["scopePlans"][0]["status"]=="Stale"


def test_scope_purge_removes_derived_plan_and_preserves_task_state(app):
    with TestClient(app) as client:
        h=login(client,"alice")
        p=create(client,h)
        a=ingest(client,h,p,1,source("Database works"))
        assert a.status_code==200,a.text
        a=save(client,h,p,2,requirement(approved=True,body="Database works",source="SU-1@1"))
        assert a.status_code==200,a.text
        a=plan(client,h,p,3,[drafts()[1]])
        assert a.status_code==200,a.text
        data=a.json()
        a=decide(client,h,p,data["version"],data["scopePlans"][0])
        assert a.status_code==200,a.text
        data=a.json()
        r=command(client,h,p,"purge",data["version"],{"type":"purge","id":"SU-1"})
        assert r.status_code==200,r.text
        data=r.json()
        assert not data["scopePlans"] and not data["sources"]
        assert data["tasks"][0]["status"]=="Draft" and data["tasks"][0]["criteria"]=="[Purged source]"
        assert "Database works" not in str(data)
