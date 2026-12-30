"""Integration tests against the migrated disposable PostgreSQL service only."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from projectbrain.accounts import add_user
from projectbrain.config import Settings
from projectbrain.db import Base
from projectbrain.main import create_app
from test_model_gateway import accounting_config, FakeProvider, approve_test_provider
from projectbrain.model_gateway import ModelGateway, ModelRequest
from projectbrain.model_policy import default_policy
from projectbrain.models import Membership, Project
from test_identity import command, create, login, write_task, task
from test_requirements import requirement, save
from test_artifacts import artifact, write
from test_proposals import replan, review

URL = os.environ.get("PB_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="PostgreSQL integration URL not supplied")


def test_migrated_postgresql_roundtrip(monkeypatch):
    app = create_app(Settings(URL, False, "http://testserver"))
    # Inject a no-network gateway only inside this accounting test.
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    app.state.sarvam_gateway = ModelGateway(app.state.sessions, accounting_config(), {"test": FakeProvider()})
    names = ["ci-" + uuid4().hex for _ in range(2)]

    async def prepare():
        try:
            async with app.state.engine.connect() as conn:
                tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
                assert set(Base.metadata.tables).issubset(tables)
            async with app.state.sessions.begin() as db:
                for name in names:
                    await add_user(db, f"{name}@example.test", name, "synthetic-test-password")
        finally:
            await app.state.engine.dispose()

    asyncio.run(prepare())
    # One TestClient lifespan/event loop: asyncpg connections are loop-bound.
    # Switch independently issued session cookies, not server-side identity.
    with TestClient(app) as client:
        headers = login(client, names[0])
        alice_token = client.cookies.get("pb_session")
        project = create(client, headers)
        client.portal.call(approve_test_provider, app, project)
        client.cookies.clear()
        other_headers = login(client, names[1])
        bob_token = client.cookies.get("pb_session")
        foreign_project = create(client, other_headers, "Other")
        assert client.get(f"/projects/{project}").status_code == 404
        client.cookies.clear()
        client.cookies.set("pb_session", alice_token)
        response = write_task(client, headers, project, 1, task("PB-1"))
        assert response.status_code == 200, response.text
        response = write_task(client, headers, project, 2, task("PB-2", deps=["PB-1"]))
        assert response.status_code == 200, response.text
        current = response.json()["tasks"][0]
        assert write_task(client, headers, project, 3, {**current, "deps": ["PB-2"]}).status_code == 422
        client.cookies.clear()
        client.cookies.set("pb_session", bob_token)
        assert write_task(client, other_headers, foreign_project, 1, task("PB-2", deps=["PB-1"])).status_code == 422
        client.cookies.clear()
        client.cookies.set("pb_session", alice_token)
        source = {
            "id": "SU-PG", "text": "09:30 Demo: PB-1 is blocked", "date": "2026-12-25",
            "consent": True, "revision": 0, "author": "ignored", "at": "ignored",
        }
        response = command(client, headers, project, "meetings", 3, {"type": "meetings", "source": source})
        assert response.status_code == 200, response.text
        response = client.post(f"/projects/{project}/runs/check", json={"provider": "sarvam", "operation": "extraction"}, headers=headers)
        assert response.status_code == 200 and response.json()["status"] == "complete", response.text
        detail = f"/projects/{project}/model-runs/{response.json()['run_id']}"
        assert client.get(detail).json()["attempts"][0]["outcome"] == "complete"
        client.cookies.clear()
        client.cookies.set("pb_session", bob_token)
        assert client.get(detail).status_code == 404
        client.cookies.clear()
        client.cookies.set("pb_session", alice_token)
        snapshot = client.get(f"/projects/{project}").json()
        assert snapshot["usage"]["calls"] == 1 and len(snapshot["sources"]) == 1
        assert len(snapshot["tasks"]) == 2
        response = save(client, headers, project, snapshot["version"], requirement(approved=True))
        assert response.status_code == 200, response.text
        snapshot = response.json()
        response = write_task(client, headers, project, snapshot["version"],
                              {**snapshot["tasks"][0], "requirement": "REQ-1"})
        assert response.status_code == 200, response.text
        assert response.json()["tasks"][0]["requirementRevision"] == 1
        assert client.get(f"/projects/{project}").json()["artifacts"][0]["approved"] is True
        snapshot = response.json()
        response = write(client, headers, project, snapshot["version"],
                         artifact(approved=True, links=["REQ-1@1", "PB-1@1"]))
        assert response.status_code == 200, response.text
        assert next(a for a in response.json()["artifacts"] if a["id"] == "ADR-1")["links"] == ["PB-1@1", "REQ-1@1"]
        response = replan(client, headers, project, response.json()["version"])
        assert response.status_code == 200, response.text
        q, version = response.json()["proposals"][0], response.json()["version"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            approvals = list(pool.map(lambda _: review(client, headers, project, version, q), range(2)))
        assert all(r.status_code == 200 for r in approvals), [r.text for r in approvals]
        final = client.get(f"/projects/{project}").json()
        assert final["tasks"][0]["date"] == "2027-01-05"
        assert final["tasks"][0]["revision"] == 3
        assert sum("Proposal applied:" in a["action"] for a in final["audit"]) == 1
        assert final["version"] == version + 1
        extract = command(client, headers, project, "standups/SU-PG@1/extract", final["version"],
                          {"type": "extract", "id": "SU-PG@1"})
        assert extract.status_code == 200, extract.text

    async def finish_extraction():
        from projectbrain.worker import tick
        from projectbrain.models import ExtractionBatch, ExtractionCandidateRow
        try:
            for _ in range(20):
                if not await tick(app.state.sessions, str(uuid4())):
                    break
            async with app.state.sessions.begin() as db:
                batch = await db.get(ExtractionBatch, (project, "SU-PG", 1))
                assert batch is not None
                candidate = await db.get(ExtractionCandidateRow, (project, "SU-PG", 1, 1))
                assert candidate and candidate.kind == "blocker" and candidate.task_key == "PB-1"
        finally:
            await app.state.engine.dispose()
    asyncio.run(finish_extraction())
    from test_candidate_reviews import decide
    with TestClient(app) as client:
        headers = login(client, names[0])
        snap = client.get(f"/projects/{project}").json()
        c = snap["extractions"][0]["candidates"][0]
        response = decide(client, headers, project, snap["version"], c, "propose")
        assert response.status_code == 200, response.text
        data = response.json()
        q = next(q for q in data["proposals"] if q["status"] == "Pending")
        assert q["patch"] == {"status": "Blocked"}
        assert data["tasks"] == snap["tasks"]
        replay = decide(client, headers, project, snap["version"], c, "propose")
        assert replay.status_code == 200 and replay.json()["version"] == data["version"]
        applied = review(client, headers, project, data["version"], q)
        assert applied.status_code == 200, applied.text
        assert applied.json()["tasks"][0]["status"] == "Blocked"
        from test_memory import draft, approve
        a = draft(client, headers, project, applied.json()["version"], "SU-PG@1", "Reported blocked")
        assert a.status_code == 200, a.text
        a = approve(client, headers, project, a.json()["version"], a.json()["memoryClaims"][0])
        assert a.status_code == 200, a.text
        assert a.json()["memoryClaims"][0]["status"] == "Current"
        purged = command(client, headers, project, "purge", a.json()["version"], {"type":"purge","id":"SU-PG"})
        assert purged.status_code == 200, purged.text
        assert not purged.json()["sources"] and not purged.json()["memoryClaims"] and not purged.json()["extractions"]
        assert purged.json()["tasks"][0]["status"] == "Blocked"
        from test_capacity import declare, verify
        data = purged.json()
        me = next(m for m in data["members"] if m["id"] == data["me"])
        a = declare(client, headers, project, data["version"], me)
        assert a.status_code == 200, a.text
        data = a.json()
        me = next(m for m in data["members"] if m["id"] == data["me"])
        a = verify(client, headers, project, data["version"], me)
        assert a.status_code == 200, a.text
        assert next(m for m in a.json()["members"] if m["id"] == data["me"])["verified"]
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        from test_scope_plans import plan, decide as decide_plan
        from test_delegation import delegate
        data = a.json()
        current = next(r for r in data["artifacts"] if r["id"] == "REQ-1")
        # Existing committed task remains pinned to its prior requirement revision.
        scope = save(client, headers, project, data["version"], {**current, "body":"New capability", "approved":True})
        assert scope.status_code == 200, scope.text
        data = scope.json()
        latest = max(r["revision"] for r in data["artifacts"] if r["id"]=="REQ-1")
        a = plan(client, headers, project, data["version"], [task("PB-99",title="New capability",criteria="New capability",requirement="REQ-1")], f"REQ-1@{latest}")
        assert a.status_code == 200, a.text
        data = a.json()
        a = decide_plan(client,headers,project,data["version"],data["scopePlans"][0])
        assert a.status_code == 200, a.text
        data = a.json()
        new = next(t for t in data["tasks"] if t["id"]=="PB-99")
        today=datetime.now(ZoneInfo("Asia/Kolkata")).date()
        start=(today+timedelta(days=1)).isoformat()
        end=(today+timedelta(days=20)).isoformat()
        me=next(m for m in data["members"] if m["id"]==data["me"])
        a=declare(client,headers,project,data["version"],me,starts=start,ends=end)
        assert a.status_code==200,a.text
        data=a.json()
        me=next(m for m in data["members"] if m["id"]==data["me"])
        a=verify(client,headers,project,data["version"],me)
        assert a.status_code==200,a.text
        data=a.json()
        a=write_task(client,headers,project,data["version"],{**new,"skills":"Python","start":start,"date":end})
        assert a.status_code==200,a.text
        a=delegate(client,headers,project,a.json()["version"],"PB-99",me["id"])
        assert a.status_code==200,a.text
        data=a.json()
        q=next(q for q in data["proposals"] if q.get("assignment"))
        a=review(client,headers,project,data["version"],q)
        assert a.status_code==200,a.text
        a=review(client,headers,project,a.json()["version"],q,"accept")
        assert a.status_code==200,a.text
        assert next(t for t in a.json()["tasks"] if t["id"]=="PB-99")["owner"]==me["id"]
        from test_evidence import connect, deliver
        connect(app, client, headers, project, monkeypatch)
        for _ in range(2):
            response = deliver(client, project, 1, task="PB-99")
            assert response.status_code == 200, response.text
            snapshot = client.get(f"/projects/{project}").json()
            assert len(snapshot["events"]) == 1
            assert snapshot["tasks"] == a.json()["tasks"]


def test_postgresql_serializes_concurrent_model_reservations():
    app = create_app(Settings(URL, False, "http://testserver"))

    async def scenario():
        try:
            project, actor = str(uuid4()), str(uuid4())
            async with app.state.sessions.begin() as db:
                user = await add_user(db, f"ci-{actor}@example.test", "CI", "synthetic-test-password")
                actor = user.id
                db.add(Project(id=project, name="Concurrent budget", zone="Asia/Kolkata", version=1))
                await db.flush()
                db.add(Membership(project_id=project, user_id=actor, role="Owner", active=True, revision=1))
                policy = default_policy(project)
                policy.approved_providers = ["test"]
                policy.daily_calls = 1
                db.add(policy)
            gateway = ModelGateway(app.state.sessions, accounting_config(), {"test": FakeProvider()})
            request = ModelRequest("extraction", "pg-fixture", {"fixture": "synthetic"}, synthetic=True, use_cache=False)
            results = await asyncio.gather(gateway.run(project, actor, request), gateway.run(project, actor, request))
            assert sorted(r.status for r in results) == ["complete", "manual"]
            assert next(r for r in results if r.status == "manual").reason == "budget_exhausted"
        finally:
            await app.state.engine.dispose()

    asyncio.run(scenario())



def test_postgresql_worker_concurrent_receipt_and_lease():
    from projectbrain.jobs import receive, claim, process, ts
    from projectbrain.worker import tick
    from projectbrain.models import JobRow

    app = create_app(Settings(URL, False, "http://testserver"))

    async def scenario():
        try:
            # Dispose earlier integration jobs through the same real worker path.
            for _ in range(20):
                if not await tick(app.state.sessions, str(uuid4())):
                    break
            project = str(uuid4())
            async with app.state.sessions.begin() as db:
                user = await add_user(db, f"worker-ci-{project}@example.test", "CI", "synthetic-test-password")
                actor = user.id
                db.add(Project(id=project, name="Concurrent receipt", zone="Asia/Kolkata", version=1))
                await db.flush()
                db.add(Membership(project_id=project, user_id=actor, role="Owner", active=True, revision=1))
            async def receipt():
                async with app.state.sessions.begin() as db:
                    return (await receive(db, project, actor, "diagnostic", "one-event", {})).id
            first, second = await asyncio.gather(receipt(), receipt())
            assert first == second
            async def lease_one():
                async with app.state.sessions.begin() as db:
                    return await claim(db, str(uuid4()))
            results = await asyncio.gather(lease_one(), lease_one())
            leases = [lease for lease in results if lease is not None]
            assert len(leases) == 1 and leases[0].id == first
            async with app.state.sessions.begin() as db:
                assert await process(db, leases[0])
            async with app.state.sessions.begin() as db:
                row = await db.get(JobRow, (project, first))
                assert row.state == "complete" and row.attempts == 1
        finally:
            await app.state.engine.dispose()
    asyncio.run(scenario())


@pytest.mark.skipif(not os.getenv("PB_VERIFY_VECTOR"), reason="Requires disposable pgvector")
def test_persistent_memory_invalidates_on_revision():
    from pathlib import Path
    from sqlalchemy import text
    app = create_app(Settings(URL, False, "http://testserver"))
    name = "vec-" + uuid4().hex

    async def setup():
        async with app.state.engine.connect() as conn:
            raw = await conn.get_raw_connection()
            await raw.driver_connection.execute(Path("/vector.sql").read_text())
        async with app.state.sessions.begin() as db:
            await add_user(db, f"{name}@example.test", name, "synthetic-test-password")
        await app.state.engine.dispose()

    asyncio.run(setup())
    with TestClient(app) as client:
        h = login(client, name)
        pid = create(client, h)
        other = create(client, h, "Other", key="test-create-2")
        vector = [1.0] + [0.0]*767
        key = "a"*64
        def search(project, version=1, additions=None):
            return client.post(f"/projects/{project}/brief/vectors", headers=h, json={
                "version": version, "documents":[key], "query":vector, "additions":additions or {}})
        assert search(pid, additions={key:vector}).json()["scores"][key] == pytest.approx(1)
        assert search(pid).json()["scores"][key] == pytest.approx(1)
        assert search(other).json()["scores"] == {}
        assert write_task(client, h, pid, 1, task("PB-1")).status_code == 200
        assert search(pid).status_code == 409
        assert search(pid, 2).json()["scores"] == {}
        async def remaining():
            async with app.state.sessions() as db:
                return await db.scalar(text("SELECT count(*) FROM pb_search.embedding WHERE project_id=:pid"), {"pid":pid})
        assert client.portal.call(remaining) == 0
