"""NFR-03 PostgreSQL 17 10-concurrent-user read benchmark at documented scale.

Load profile (SPEC.md): 2 projects, 500 tasks, 200 requirements, 1,000 sources/events.
Run against disposable PostgreSQL via PB_TEST_POSTGRES_URL:
  python -m pytest -s tests/benchmark_postgres.py
"""
import asyncio
from datetime import datetime, timezone
import hashlib
import math
import os
from statistics import median
from time import perf_counter
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from projectbrain.accounts import add_user
from projectbrain.config import Settings
from projectbrain.main import create_app
from projectbrain.models import (
    EvidenceEvent,
    Membership,
    Project,
    RequirementVersion,
    SourceVersion,
    TaskRow,
    TranscriptSegment,
)
from projectbrain.security import password_hash

URL = os.getenv("PB_TEST_POSTGRES_URL")


@pytest.mark.skipif(not URL, reason="Requires disposable PostgreSQL")
def test_nfr03_postgresql_10_concurrent_users_under_500ms():
    async def scenario():
        app = create_app(Settings(URL, False, "http://testserver"))
        try:
            prefix = "nfr03-" + uuid4().hex[:8]
            owner_pwd = "synthetic-nfr03-password"
            users = []
            async with app.state.sessions.begin() as db:
                for i in range(10):
                    u = await add_user(db, f"{prefix}-{i}@example.test", f"Bench User {i}", owner_pwd)
                    users.append(u)
                pids = [str(uuid4()), str(uuid4())]
                now_iso = datetime.now(timezone.utc).isoformat()
                for idx, pid in enumerate(pids):
                    db.add(Project(id=pid, name=f"Bench Project {idx}", zone="Asia/Kolkata", version=1))
                await db.flush()
                for pid in pids:
                    for u_idx, u in enumerate(users):
                        role = "Owner" if u_idx == 0 else "Developer"
                        db.add(Membership(project_id=pid, user_id=u.id, role=role, active=True, revision=1))
                await db.flush()

                # 500 tasks (250 per project)
                for t in range(500):
                    pid = pids[t % 2]
                    tkey = f"PB-{t + 1}"
                    db.add(TaskRow(
                        id=str(uuid4()), project_id=pid, key=tkey, title=f"Benchmark Task {t + 1}",
                        criteria="Verified criterion", labels="bench", skills="Python",
                        hours=4.0, priority="High" if t % 3 == 0 else "Medium",
                        status="Backlog", start="2027-01-04", date="2027-01-08",
                        owner_id=users[(t % 9) + 1].id, revision=1, deleted=False,
                    ))

                # 200 requirements (100 per project)
                for r in range(200):
                    pid = pids[r % 2]
                    db.add(RequirementVersion(
                        project_id=pid, key=f"REQ-{r + 1}", revision=1,
                        title=f"Requirement {r + 1}", body="Criterion A\nCriterion B",
                        source="SU-1@1", links=[], approved=True,
                        author_id=users[0].id, at=now_iso,
                    ))

                # 1,000 source/event records (500 sources + 500 evidence events)
                for s in range(500):
                    pid = pids[s % 2]
                    skey = f"SU-{s + 1}"
                    txt = f"09:00 Bench User: Status note {s + 1}."
                    db.add(SourceVersion(
                        project_id=pid, key=skey, revision=1, author_id=users[0].id,
                        kind="meetings", text=txt, date="2026-12-20", at=now_iso,
                        content_hash=hashlib.sha256(txt.encode()).hexdigest(), consent=True,
                    ))
                await db.flush()
                for s in range(500):
                    pid = pids[s % 2]
                    skey = f"SU-{s + 1}"
                    txt = f"09:00 Bench User: Status note {s + 1}."
                    db.add(TranscriptSegment(
                        project_id=pid, source_key=skey, source_revision=1, line=1,
                        speaker="Bench User", start="09:00:00", end=None,
                        span_start=0, span_end=len(txt), text=txt,
                    ))
                await db.flush()
                for e in range(500):
                    pid = pids[e % 2]
                    tkey = f"PB-{(e % 250) * 2 + 1 if pid == pids[0] else (e % 250) * 2 + 2}"
                    db.add(EvidenceEvent(
                        project_id=pid, delivery=f"bench-del-{prefix}-{e}",
                        task_key=tkey, actor_id=users[0].id,
                        project_version=e + 1,
                        fingerprint="0" * 64,
                        payload={
                            "id": f"ev-{e}", "project": pid, "origin": "Manual",
                            "task": tkey, "revision": 1, "scope": "REQ-1@1",
                            "commit": "a" * 40, "run": f"run-{e}", "detail": "ok",
                            "outcome": "Passed", "kind": "CI", "at": now_iso,
                        },
                    ))

            # Log in 10 concurrent user clients and issue parallel normal reads
            async with app.state.lifespan_context(app) if hasattr(app.state, "lifespan_context") else _noop():
                pass

            cookies = []
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
                for i in range(10):
                    import re
                    page = await client.get("/auth/login")
                    nonce = re.search(r'name="nonce" type="hidden" value="([^"]+)"', page.text).group(1)
                    res = await client.post(
                        "/auth/login",
                        data={"email": f"{prefix}-{i}@example.test", "password": owner_pwd, "nonce": nonce},
                        headers={"Origin": "http://testserver"},
                        follow_redirects=False,
                    )
                    assert res.status_code == 303
                    cookies.append(dict(client.cookies))
                    client.cookies.clear()

            async def worker(user_idx: int, pid: str):
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                    cookies=cookies[user_idx],
                ) as c:
                    times = []
                    for _ in range(5):
                        t0 = perf_counter()
                        r = await c.get(f"/projects/{pid}")
                        assert r.status_code == 200
                        times.append((perf_counter() - t0) * 1000)
                    return times

            nested = await asyncio.gather(*(worker(i, pids[i % 2]) for i in range(10)))
            latencies = sorted(ms for group in nested for ms in group)
            p50 = median(latencies)
            p95 = latencies[max(0, math.ceil(len(latencies) * 0.95) - 1)]
            print(f"\nPostgreSQL 17 NFR-03 (2 projects, 500 tasks, 200 reqs, 1000 sources/events, 10 concurrent users x 5 reads = {len(latencies)}): median={p50:.1f}ms p95={p95:.1f}ms")
            assert p95 < 500.0
        finally:
            await app.state.engine.dispose()

    asyncio.run(scenario())


class _noop:
    async def __aenter__(self): return None
    async def __aexit__(self, *args): return False
