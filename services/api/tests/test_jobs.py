"""B11 durability, bounded retries, pause, fencing and isolation."""
import asyncio
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from projectbrain.jobs import claim, dispatch_one, emit, EventConflict, receive, process, settle, ts, MAX_ATTEMPTS
from projectbrain.models import InboxEvent, JobRow, LocalExecution, Membership, OutboxEvent, ModelPolicy
from projectbrain.model_policy import get_policy
from projectbrain.worker import tick
from test_identity import app, command, create, login, task, write_task
from test_proposals import replan, review


def actor_for(db, project):
    return db.scalar(select(Membership.user_id).where(Membership.project_id == project, Membership.role == "Owner"))


def test_source_approval_and_worker_diagnostic_roundtrip(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        h, other = login(alice, "alice"), login(bob, "bob")
        p = create(alice, h)
        foreign = create(bob, other, "Foreign")
        source = {"id": "SU-1", "text": "09:30 Maya: private fixture", "date": "2026-12-25",
                  "consent": True, "revision": 0, "author": "", "at": ""}
        r = command(alice, h, p, "meetings", 1, {"type": "meetings", "source": source})
        assert r.status_code == 200, r.text
        assert r.json()["jobs"][0]["source"] == "source.version"
        assert write_task(alice, h, p, 2, task("PB-1")).status_code == 200
        q = replan(alice, h, p, 3).json()["proposals"][0]
        r = review(alice, h, p, 4, q)
        assert r.status_code == 200 and len(r.json()["jobs"]) == 2
        assert review(alice, h, p, 4, q).status_code == 200
        assert len(alice.get(f"/projects/{p}").json()["jobs"]) == 2
        check = command(alice, h, p, "jobs/check", 5, {"type": "jobCheck"})
        assert check.status_code == 200, check.text
        assert len(check.json()["jobs"]) == 3
        assert len(command(alice, h, p, "jobs/check", 5, {"type": "jobCheck"}).json()["jobs"]) == 3
        assert command(alice, h, p, "jobs/check", 5, {"type": "jobCheck", "prompt": "injection"}).status_code == 422
        assert command(bob, other, p, "jobs/check", 5, {"type": "jobCheck"}).status_code == 404
        assert bob.get(f"/projects/{foreign}").json()["jobs"] == []

    async def drain():
        try:
            for _ in range(5):
                if not await tick(app.state.sessions, str(uuid4())):
                    break
            async with app.state.sessions.begin() as db:
                jobs = (await db.scalars(select(JobRow).where(JobRow.project_id == p))).all()
                assert len(jobs) == 3 and all(j.state == "complete" and j.attempts == 1 for j in jobs)
                assert await db.scalar(select(func.count()).select_from(LocalExecution).where(LocalExecution.project_id == p)) == 1
                events = (await db.scalars(select(InboxEvent).where(InboxEvent.project_id == p))).all()
                assert len(events) == 3
                assert all("private fixture" not in str(e.payload) for e in events)
        finally:
            await app.state.engine.dispose()

    asyncio.run(drain())
    with TestClient(app) as alice:
        login(alice, "alice")
        snapshot = alice.get(f"/projects/{p}").json()
        assert all(j["status"] == "Complete" for j in snapshot["jobs"])
        assert snapshot["version"] == 5 and snapshot["usage"]["calls"] == 0
        assert snapshot["tasks"][0]["revision"] == 2


def test_deduplication_collision_and_rollback(app):
    with TestClient(app) as client:
        p = create(client, login(client, "alice"))
    async def run():
        try:
            async with app.state.sessions.begin() as db:
                actor = await actor_for(db, p)
                e = await receive(db, p, actor, "diagnostic", "same-id", {})
                assert (await receive(db, p, actor, "diagnostic", "same-id", {})).id == e.id
                # Same identity but distinct actor or event id must not silently overwrite.
                with pytest.raises(EventConflict):
                    await receive(db, p, actor, "diagnostic", "same-id", {}, event_id=str(uuid4()))
                assert await db.scalar(select(func.count()).select_from(JobRow)) == 1
            with pytest.raises(RuntimeError):
                async with app.state.sessions.begin() as db:
                    await emit(db, p, actor, "diagnostic", "rollback", {})
                    await receive(db, p, actor, "diagnostic", "rollback-inbox", {})
                    raise RuntimeError("simulated abort of domain transaction")
            async with app.state.sessions.begin() as db:
                assert await db.scalar(select(func.count()).select_from(OutboxEvent)) == 0
                assert await db.scalar(select(func.count()).select_from(InboxEvent)) == 1
        finally:
            await app.state.engine.dispose()
    asyncio.run(run())


def test_t11_worker_death_fencing_and_retry_dead_letter(app):
    with TestClient(app) as client:
        p = create(client, login(client, "alice"))
    async def run():
        try:
            at = ts() + 1
            async with app.state.sessions.begin() as db:
                actor = await actor_for(db, p)
                event = await receive(db, p, actor, "diagnostic", "crash", {})
                event_id = event.id
            async with app.state.sessions.begin() as db:
                first = await claim(db, str(uuid4()), at, lease_seconds=5)
                assert first.attempt == 1
            # Simulate a process disappearing after lease commit.
            await app.state.engine.dispose()
            async with app.state.sessions.begin() as db:
                assert await claim(db, str(uuid4()), at+4) is None
                second = await claim(db, str(uuid4()), at+5, lease_seconds=5)
                assert second.attempt == 2 and second.token != first.token
                assert not await process(db, first, at+5)
                assert await settle(db, second, "retry", "retry", at=at+6)
            async with app.state.sessions.begin() as db:
                assert await claim(db, str(uuid4()), at+9) is None
                third = await claim(db, str(uuid4()), at+10, lease_seconds=5)
                assert third.attempt == MAX_ATTEMPTS
            async with app.state.sessions.begin() as db:
                assert await claim(db, str(uuid4()), at+15) is None
                j = await db.get(JobRow, (p, event_id))
                assert j.state == "dead" and j.detail == "exhausted"
                assert not await process(db, third, at+15)
        finally:
            await app.state.engine.dispose()
    asyncio.run(run())


def test_pause_blocks_claim_and_invalid_event_dead_letters(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        assert command(client, h, p, "jobs/check", 1, {"type": "jobCheck"}).status_code == 200
    async def run():
        try:
            async with app.state.sessions.begin() as db:
                policy = await get_policy(db, p, create=True)
                policy.paused = True
            async with app.state.sessions.begin() as db:
                assert await claim(db, str(uuid4())) is None
                (await db.get(ModelPolicy, p)).paused = False
                event = await db.scalar(select(InboxEvent).where(InboxEvent.project_id == p))
                event.fingerprint = "0" * 64
            async with app.state.sessions.begin() as db:
                lease = await claim(db, str(uuid4()))
                assert lease
            async with app.state.sessions.begin() as db:
                assert await process(db, lease)
                job = await db.get(JobRow, (p, lease.id))
                assert job.state == "dead" and job.detail == "invalid_event"
        finally:
            await app.state.engine.dispose()
    asyncio.run(run())


def test_observer_and_developer_cannot_queue_check(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p = create(alice, ah)
        invite = command(alice, ah, p, "invitations", 1, {"type": "invitations", "email": "bob@example.test", "role": "Observer"})
        code = invite.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        version = alice.get(f"/projects/{p}").json()["version"]
        assert command(alice, ah, p, "jobs/check", version, {"type": "jobCheck"}).status_code == 200
        assert bob.get(f"/projects/{p}").json()["jobs"] == []
        assert command(bob, bh, p, "jobs/check", version, {"type": "jobCheck"}).status_code == 403
        b = next(m for m in alice.get(f"/projects/{p}").json()["members"] if m["role"] == "Observer")
        assert command(alice, ah, p, "members", version, {"type": "members", "member": {**b, "role": "Developer"}}).status_code == 200
        assert command(bob, bh, p, "jobs/check", version+1, {"type": "jobCheck"}).status_code == 403


def test_owner_can_expedite_safe_retry_but_not_dead_or_unknown(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        response = command(client, h, p, "jobs/check", 1, {"type": "jobCheck"})
        job_id = response.json()["jobs"][0]["id"]

    async def schedule():
        try:
            async with app.state.sessions.begin() as db:
                lease = await claim(db, str(uuid4()), lease_seconds=100)
                assert lease.id == job_id
            async with app.state.sessions.begin() as db:
                assert await settle(db, lease, "retry", "retry")
                job = await db.get(JobRow, (p, job_id))
                # Leave sufficient time for HTTP startup and test scheduling.
                job.available_at = ts() + 120
        finally:
            await app.state.engine.dispose()
    asyncio.run(schedule())
    with TestClient(app) as client:
        h = login(client, "alice")
        snap = client.get(f"/projects/{p}").json()
        assert snap["jobs"][0]["retryable"]
        r = command(
            client, h, p, "recovery", 1, {"type": "recovery", "id": job_id, "action": "reconcile"})
        assert r.status_code == 422
        r = command(client, h, p, "recovery", 1, {"type": "recovery", "id": job_id, "action": "retry"})
        assert r.status_code == 200, r.text
        assert r.json()["jobs"][0]["attempts"] == 1 and not r.json()["jobs"][0]["retryable"]
        assert command(client, h, p, "recovery", 2, {"type": "recovery", "id": job_id, "action": "retry"}).status_code == 409


def test_corrupt_outbox_is_dead_letter_and_does_not_block_following_event(app):
    with TestClient(app) as client:
        p = create(client, login(client, "alice"))
    async def run():
        try:
            async with app.state.sessions.begin() as db:
                actor = await actor_for(db, p)
                bad = await emit(db, p, actor, "diagnostic", "bad-outbox", {})
                bad.fingerprint = "0"*64
                good = await emit(db, p, actor, "diagnostic", "good-outbox", {})
                bad.created_at = good.created_at - 1
            async with app.state.sessions.begin() as db:
                assert await dispatch_one(db)
            async with app.state.sessions.begin() as db:
                assert await dispatch_one(db)
                assert await db.scalar(select(func.count()).select_from(InboxEvent)) == 1
                b = await db.get(OutboxEvent, (p, bad.id))
                assert b.dispatch_error == "invalid_event"
            assert await tick(app.state.sessions, str(uuid4()))
        finally:
            await app.state.engine.dispose()
    asyncio.run(run())
