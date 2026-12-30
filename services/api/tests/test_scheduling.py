from decimal import Decimal
from datetime import date, timedelta
from fastapi.testclient import TestClient
from projectbrain.scheduling import fits, plan, optimize
from test_identity import app, login, command, task, write_task
from test_delegation import setup_team, delegate
from test_capacity import declare, verify
from test_proposals import review


def test_work_windows():
    assert not fits([(0,8,5),(0,8,4)])
    assert fits([(0,24,16),(8,16,8)])
    assert not fits([(0,24,16),(8,16,Decimal("8.1"))])
    assert fits([(0,8,Decimal("3.5")),(0,8,Decimal("4.5"))])


def test_scarce_skills_and_priority():
    def item(key, priority="High"):
        return task(key,start="2027-01-04",date="2027-01-05",hours=8,priority=priority)
    jobs = [(item("general"),["a","b"]), (item("expert"),["a"]), (item("later","Low"),["b"])]
    hours = {"a":Decimal(8),"b":Decimal(8)}
    for order in (jobs, list(reversed(jobs))):
        assert dict(plan(order,hours,hours,{"a":(),"b":()})) == {"general":"b","expert":"a"}


def test_pending_work_blocks_same_day(app):
    with TestClient(app) as a, TestClient(app) as b:
        ah,bh=login(a,"alice"),login(b,"bob")
        p,owner,v,start,end=setup_team(a,b,ah,bh)
        data=b.get(f"/projects/{p}").json()
        m=next(m for m in data["members"] if m["id"]==owner)
        data=declare(b,bh,p,v,m,starts=start,ends=end,hours=20,reserved=0).json()
        m=next(m for m in data["members"] if m["id"]==owner)
        v=verify(a,ah,p,data["version"],m).json()["version"]
        day=date.fromisoformat(start)
        while day.weekday()>=5:
            day+=timedelta(days=1)
        for key in ["PB-1","PB-2"]:
            v=write_task(a,ah,p,v,task(key,start=str(day),date=str(day),hours=5)).json()["version"]
        data=command(a,ah,p,"autoAllocate",v,{"type":"autoAllocate"}).json()
        assert len(data["proposals"])==1
        assert data["proposals"][0]["task"]=="PB-1"
        refused=delegate(a,ah,p,data["version"],"PB-2",owner)
        assert refused.status_code==422 and "Overlapping" in refused.text


def test_reassignment_requires_current_owner_and_acceptance(app):
    with TestClient(app) as a, TestClient(app) as b, TestClient(app) as c:
        ah,bh,ch=login(a,"alice"),login(b,"bob"),login(c,"carol")
        p,owner,v,start,end=setup_team(a,b,ah,bh)
        inv=command(a,ah,p,"invitations",v,{"type":"invitations","role":"Developer","email":"carol@example.test"})
        code=inv.json()["access"][0]["code"]
        assert c.post(f"/auth/invitations/{code}",json={"accept":True},headers=ch).status_code==200
        data=c.get(f"/projects/{p}").json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        data=declare(c,ch,p,data["version"],m,starts=start,ends=end).json()
        m=next(m for m in data["members"] if m["id"]==data["me"])
        v=verify(a,ah,p,data["version"],m).json()["version"]
        write_task(a,ah,p,v,task("PB-1",start=start,date=end))
        q=delegate(a,ah,p,v+1,"PB-1",owner).json()["proposals"][0]
        review(a,ah,p,v+2,q)
        v=review(b,bh,p,v+3,q,"accept").json()["version"]
        assert delegate(a,ah,p,v,"PB-1",m["id"]).status_code==409
        transfer={"type":"delegations","id":"PB-1","owner":m["id"],"previous":owner}
        data=command(a,ah,p,"delegations",v,transfer).json()
        q=next(x for x in data["proposals"] if x["status"]=="Pending")
        assert q["before"]["owner"]==owner
        assert review(c,ch,p,v+1,q,"accept").status_code==409
        approved=review(a,ah,p,v+1,q).json()
        assert approved["tasks"][0]["owner"]==owner
        assert review(b,bh,p,v+2,q,"accept").status_code==403
        assert review(c,ch,p,v+2,q,"accept").json()["tasks"][0]["owner"]==m["id"]


def test_small_plans_match_exhaustive_feasible_assignments():
    from itertools import product
    from random import Random

    rng = Random(20261226)
    for _ in range(40):
        capacity = {m: Decimal(rng.randint(4, 12)) for m in "ab"}
        jobs = [(task(str(i), start="2027-01-04", date="2027-01-05",
                      hours=rng.randint(1, 8), priority=rng.choice(["High", "Low"])),
                 rng.choice(["a", "b", "ab"])) for i in range(4)]

        def evaluate(assignment):
            used = {"a": 0, "b": 0}
            high = 0
            for job, eligible in jobs:
                member = assignment.get(job["id"])
                if member:
                    assert member in eligible
                    used[member] += job["hours"]
                    high += job["priority"] == "High"
            if any(used[k] > capacity[k] for k in used):
                return (-1, -1, 0)
            return high, len(assignment), -sum((used[k]/capacity[k])**2 for k in used)

        possibilities = product(*["-"+eligible for _,eligible in jobs])
        expected = max(evaluate({str(i):m for i,m in enumerate(choice) if m!="-"})
                       for choice in possibilities)
        actual = plan(jobs,capacity,capacity,{"a":(),"b":()})
        assert evaluate(dict(actual)) == expected
        chosen, _, complete = optimize(jobs, capacity, capacity, {"a": (), "b": ()})
        assert complete and evaluate(dict(chosen)) == expected


def test_coordinated_plan_improves_greedy_and_reports_its_search_limit():
    jobs = [(task(str(i), start="2027-01-04", date="2027-01-04", hours=n), ["a"])
            for i, n in enumerate([8, 4, 4])]
    available = {"a": Decimal(8)}
    chosen, baseline, complete = optimize(jobs, available, available, {"a": ()})
    assert complete and len(baseline) == 1 and dict(chosen) == {"1": "a", "2": "a"}
    bounded, _, complete = optimize(jobs, available, available, {"a": ()}, budget=1)
    assert not complete and len(bounded) >= len(baseline)
    assert available["a"] == 8


def test_allocation_preview_is_scoped_read_only_and_bound_to_confirmation(app):
    with TestClient(app) as a, TestClient(app) as b:
        ah, bh = login(a, "alice"), login(b, "bob")
        p, owner, version, start, end = setup_team(a,b,ah,bh)
        for i, skill in enumerate(["Python", "Rust"]):
            saved = write_task(a, ah, p, version, task(f"PB-{i}", skills=skill, start=start, date=end))
            assert saved.status_code == 200
            version = saved.json()["version"]
        path = f"/projects/{p}"
        url = path + f"/allocation-preview?version={version}"
        assert b.get(url).status_code == 403
        before = a.get(path).json()
        result = a.get(url).json()
        assert result["assignments"] == [{"task": "PB-0", "owner": owner}]
        assert result["unassigned"][0]["task"] == "PB-1"
        assert a.get(path).json()["version"] == version
        def submit(token):
            return command(a, ah, p, "autoAllocate", version, {"type":"autoAllocate","preview":token})
        assert submit("0"*64).status_code == 409
        assert a.get(path).json()["proposals"] == before["proposals"]
        after = submit(result["preview"]).json()
        assert after["tasks"] == before["tasks"]
        assert after["proposals"][0]["patch"] == {"owner": owner}
        assert submit(result["preview"]).status_code == 409
        assert a.get(url).status_code == 409


def test_b17_cpsat_certifies_larger_knapsack_and_matches_exhaustive():
    from ortools.sat.python import cp_model  # noqa: F401
    from projectbrain.scheduling import cpsat_plan

    # 20-task instance exceeds pure DFS (>18 limit) so CP-SAT must certify optimality cleanly.
    jobs = [(task("FULL-0", start="2027-01-04", date="2027-01-12", hours=8, priority="Medium"), ["a"])]
    jobs += [
        (task(f"PACK-{i}", start="2027-01-04", date="2027-01-12", hours=4, priority="Medium"), ["a"])
        for i in range(2)
    ]
    jobs += [
        (task(f"EXTRA-{i}", start="2027-01-04", date="2027-01-12", hours=10, priority="Low"), ["a"])
        for i in range(18)
    ]
    avail = {"a": Decimal(8)}
    chosen, greedy, complete = optimize(jobs, avail, avail, {"a": ()})
    assert complete is True
    assert dict(greedy) == {"FULL-0": "a"}
    assert dict(chosen) == {"PACK-0": "a", "PACK-1": "a"}

    # Decimal fractional hours + pre-booked overlap certified by CP-SAT directly
    frac_jobs = [
        (task("F1", start="2027-01-04", date="2027-01-04", hours=Decimal("3.5"), priority="High"), ["a", "b"]),
        (task("F2", start="2027-01-04", date="2027-01-04", hours=Decimal("4.5"), priority="High"), ["a"]),
    ]
    cp_chosen, cp_ok = cpsat_plan(
        frac_jobs,
        {"a": Decimal(8), "b": Decimal(8)},
        {"a": Decimal(8), "b": Decimal(8)},
        {"a": (), "b": ()},
    )
    assert cp_ok and dict(cp_chosen) == {"F1": "b", "F2": "a"}

    # Rounding both estimates to hundredths would incorrectly fit both.
    precise = [(task(str(i), start="2027-01-04", date="2027-01-04",
                     hours=Decimal("2.004")), ["a"]) for i in range(2)]
    picked, certified = cpsat_plan(precise, {"a": Decimal(4)}, avail, {"a": ()})
    assert certified and len(picked) == 1
    batch = [(task(str(i), start="2027-01-04", date="2027-01-29", hours=1), ["a"])
             for i in range(101)]
    capacity = {"a": Decimal(120)}
    picked, _ = cpsat_plan(batch, capacity, capacity, {"a": ()})
    assert len(picked) == 100


def test_calendar_limits_each_day_and_warns_on_existing_assignments(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from projectbrain.calendar_busy import daily_windows
    from projectbrain.delegation import Reservations, allocation_plan, assigned_risks, capacity_reason

    monkeypatch.setenv("PB_WORKDAY_HOURS", "6")
    monday, tuesday = "2027-01-04", "2027-01-05"
    profile = SimpleNamespace(hours=20, reserved=0, starts=monday, ends=tuesday, skills="")
    profiles = {"a": profile}
    slots = [{"start": monday+"T10:00", "end": monday+"T12:00"}]
    reserved = Reservations(profiles)
    reserved.calendar["a"] = tuple(daily_windows(slots, "Asia/Kolkata", monday, tuesday))
    reserved["a"] += 2
    tasks = {d: task(d, start=d, date=d, hours=5) for d in (monday, tuesday)}
    ctx = tasks, profiles, reserved, [], monday
    assert "Calendar" in capacity_reason(ctx, monday, "a")
    assert capacity_reason(ctx, tuesday, "a") == ""
    assert allocation_plan(ctx, "p", "a", 1)["assignments"] == [{"task": tuesday, "owner": "a"}]
    tasks[monday]["owner"] = "a"
    risks = asyncio.run(assigned_risks(None, "p", ctx))
    assert len(risks) == 1 and "Calendar" in risks[0]["reason"]


def test_busy_intervals_merge_clip_and_split_in_project_zone(monkeypatch):
    import json
    import pytest
    from fastapi import HTTPException
    from projectbrain.adapters.p2 import parse_google_freebusy
    from projectbrain.calendar_busy import daily_windows

    monkeypatch.setenv("PB_WORKDAY_HOURS", "8")
    zone = "Asia/Kolkata"
    spans = [{"start": "2027-01-03T17:30Z", "end": "2027-01-03T20:30Z"},
             {"start": "2027-01-04T01:00", "end": "2027-01-04T03:00", "title": "Private"},
             {"start": "2027-01-04T23:00", "end": "2027-01-06T12:00"}]
    parsed = parse_google_freebusy(json.dumps(spans), True, zone)
    assert parsed["total_busy_hours"] == 41 and "Private" not in str(parsed)
    windows = daily_windows(parsed["busy_intervals"], zone, "2027-01-02", "2027-01-05")
    assert [w[2] for w in windows] == [4, 8]
    assert parse_google_freebusy("[]", True, zone)["busy_intervals"] == []
    for bad in ["[null]", "[{}]", '[{"start":"2027-01-05","end":"2027-01-04"}]']:
        with pytest.raises(HTTPException) as exc:
            parse_google_freebusy(bad, True, zone)
        assert exc.value.status_code == 422


def test_solver_fallback_after_search_budget(monkeypatch):
    from projectbrain import scheduling
    jobs = [(task(str(i), start="2027-01-04", date="2027-01-08", hours=1), ["a", "b"]) for i in range(8)]
    free = {"a": Decimal(6), "b": Decimal(6)}
    calls = []
    def fallback(*args):
        calls.append(True)
        return None, False
    monkeypatch.setattr(scheduling, "cpsat_plan", fallback)
    result, _, complete = optimize(jobs, free, free, {"a": (), "b": ()}, budget=100)
    assert calls == [True] and len(result) == 8 and not complete
