"""Run explicitly with pytest -s tests/benchmark_reads.py on synthetic data."""
import asyncio
import platform
from time import perf_counter
from statistics import median
from httpx import ASGITransport, AsyncClient
from contextlib import AsyncExitStack
from fastapi.testclient import TestClient
from projectbrain.accounts import add_user
from test_identity import app, PASSWORD, ORIGIN, command, login, create, task, write_task


def test_snapshot_latency(app):
    async def users():
        async with app.state.sessions.begin() as db:
            for i in range(9):
                await add_user(db,f"user{i}@example.test",f"user{i}",PASSWORD)
    asyncio.run(users())
    credentials=[]
    with TestClient(app) as owner:
        h=login(owner,"alice")
        p=create(owner,h)
        credentials.append(dict(owner.cookies))
        path=f"/projects/{p}"
        for i in range(9):
            with TestClient(app) as member:
                mh=login(member,f"user{i}")
                invite={"type":"invitations","email":f"user{i}@example.test","role":"Developer"}
                v=owner.get(path).json()["version"]
                result=command(owner,h,p,"invitations",v,invite)
                assert result.status_code==200,result.text
                code=result.json()["access"][0]["code"]
                assert member.post(f"/auth/invitations/{code}",json={"accept":True},headers=mh).status_code==200
                credentials.append(dict(member.cookies))
        v=owner.get(path).json()["version"]
        for i in range(25):
            assert write_task(owner,h,p,v+i,task(f"PB-{i+1}")).status_code==200
    async def run():
        async with AsyncExitStack() as stack:
            clients=[await stack.enter_async_context(AsyncClient(transport=ASGITransport(app=app),
                     base_url=ORIGIN,cookies=c)) for c in credentials]
            async def read(c):
                start=perf_counter()
                res=await c.get(path)
                assert res.status_code==200 and len(res.json()["tasks"])==25
                return 1000*(perf_counter()-start)
            times=[]
            for i in range(11):
                batch=await asyncio.gather(*(read(c) for c in clients))
                if i:
                    times.extend(batch)
            print(platform.system(),platform.machine(),"SQLite ASGI 10 users 25 tasks 100 reads",
                  f"median {median(times):.1f} ms p95 {sorted(times)[94]:.1f} ms")
            assert sorted(times)[94]<500
    asyncio.run(run())
