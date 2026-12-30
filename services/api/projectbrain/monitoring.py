"""Deterministic schedule comparisons and per-project monitoring."""
from datetime import date, datetime, timedelta, timezone
from graphlib import TopologicalSorter
from hashlib import sha256
from math import ceil
from zoneinfo import ZoneInfo
from sqlalchemy import select
from .models import WorkspaceRecord


def weekday_after(day, count):
    if count:
        day += timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        count -= 1
    while day.weekday() >= 5:
        day += timedelta(days=1)
    weeks, rest = divmod(count, 5)
    return day + timedelta(days=7*weeks + rest + (2 if day.weekday()+rest >= 5 else 0))


def schedule(tasks, root=None, due=None):
    finish, affected, shifts = {}, set(), []
    for key in TopologicalSorter({k:t["deps"] for k,t in tasks.items()}).static_order():
        t = tasks[key]
        if key == root:
            finish[key] = due
            affected.add(key)
            continue
        previous = [finish[d] for d in t["deps"]]
        downstream = any(d in affected for d in t["deps"])
        if downstream:
            affected.add(key)
        if t["status"] == "Done":
            finish[key] = t["date"]
            continue
        try:
            if not t["hours"] or any(not x for x in previous):
                raise ValueError()
            start = max([t["start"]] + [weekday_after(date.fromisoformat(d),1).isoformat() for d in previous])
            end = weekday_after(date.fromisoformat(start),ceil(t["hours"]/8)-1).isoformat()
            finish[key] = max(t["date"],end)
        except (ValueError, OverflowError):
            finish[key] = ""
        if downstream:
            shifts.append({"task":key,"revision":t["revision"],"before":t["date"],"after":finish[key],
                           "deps":sorted(t["deps"]),"assigned":bool(t["owner"])})
    return finish, shifts


def fingerprint(text):
    return sha256(text.encode()).hexdigest()


async def dashboard(db,project,actor,observer,tasks,artifacts,commitments,events,checks,capacity,proposals, *, ws_rows=None):
    if ws_rows is None:
        stmt = select(WorkspaceRecord).where(WorkspaceRecord.project_id==project.id)
        if observer:
            stmt = stmt.where(WorkspaceRecord.kind=="report")
        rows=(await db.scalars(stmt.order_by(WorkspaceRecord.key))).all()
    else:
        rows=sorted((r for r in ws_rows if not observer or r.kind=="report"), key=lambda r: r.key)
    reports=[r.payload for r in rows if r.kind=="report" and (not observer or r.payload["approved"])]
    if observer:
        return {"reports":reports,"read":[],"findings":[],"notes":[],"currentReport":""}
    today=datetime.now(timezone.utc).astimezone(ZoneInfo(project.zone)).date().isoformat()
    tasks={t["id"]:t for t in tasks}
    finish,_=schedule(tasks)
    latest={a["id"]:a for a in artifacts if a["approved"]}
    events_by_task: dict[tuple[str, int], list[dict]] = {}
    for e in events:
        events_by_task.setdefault((e["task"], e["revision"]), []).append(e)
    findings=[]
    for k,t in tasks.items():
        if t["status"]=="Done":
            continue
        if t["status"]=="Blocked":
            findings.append(f"Blocked · {k} {t['title']}")
        if t["date"] and t["date"]<today:
            findings.append(f"Overdue · {k} {t['date']}")
        if not finish[k] or not t["date"]:
            findings.append(f"Schedule unknown · {k} {t['title']}")
        elif finish[k]>t["date"]:
            findings.append(f"Dependency delay · {k} {t['date']} → {finish[k]}")
        if t["requirement"] and latest.get(t["requirement"],{}).get("revision")!=t.get("requirementRevision"):
            findings.append(f"Scope changed · {k} {t['requirement']}@{t.get('requirementRevision')}")
        ev=events_by_task.get((k,t["revision"]),())
        head=next((e["commit"] for e in reversed(ev) if e["kind"] in ("Commit","PR open","PR merged")),None)
        ci=next((e for e in reversed(ev) if e["kind"]=="CI" and e["commit"]==head),None)
        if ci and ci["outcome"]=="Failed":
            findings.append(f"Failed CI · {k} {head[:12]}")
    for a in latest.values():
        if a["kind"]!="Milestone":
            continue
        dates=[finish.get(k) if tasks.get(k,{}).get("revision")==int(rev) else None
               for k,rev in (link.rsplit("@",1) for link in a["links"])]
        if not dates or not all(dates) or max(dates)>a["due"]:
            findings.append(f"Milestone · {a['id']} {a['due']} · forecast {max(dates) if dates and all(dates) else 'unknown'}")
    for c in commitments:
        if c["status"] in ("Stale","Needs clarification") or (c["status"]=="Open" and c["due"]<=today):
            findings.append(f"Commitment · {c['source']} {c['id']} · {c['status']} · {c['due']}")
    findings.extend(f"Capacity · {r['task']} {r['reason']}" for r in capacity)
    findings.extend(f"{q['status']} · {q['task']} proposal {q['id']}" for q in proposals if q["status"] in ("Pending","Awaiting acceptance"))
    notes=[r.payload for r in rows if r.kind=="question"]
    findings.extend(f"Lead response needed · {n['task']} {n['id']}" for n in notes if not n.get("answer"))
    delivery = next((r.payload for r in rows if r.kind == "delivery_agent" and r.key == "policy"), {})
    summary = delivery.get("summary")
    if delivery.get("enabled") and delivery.get("digestHour") is not None and summary:
        findings.append(f"Daily summary · {summary['date']} · {summary['blocked']} blocked · "
                        f"{summary['overdue']} overdue · {summary['due']} due that day · "
                        f"{summary['unassigned']} unassigned")
    findings=sorted(set(findings))
    seen=next((set(r.payload["seen"]) for r in rows if r.kind=="read" and r.actor_id==actor),set())
    unresolved=sum(not c["passed"] for t in checks for c in t["checks"])
    refs=sorted({f"{t['requirement']}@{t['requirementRevision']}" for t in tasks.values() if t.get("requirementRevision")}
                | {c["source"] for c in commitments} | {e["id"] for e in events})
    text="\n".join([f"Workspace revision {project.version} · {today} · {project.zone}",
        f"{len(tasks)} tasks · {sum(t['status']=='Done' for t in tasks.values())} done · {unresolved} unresolved checks",
        "Sources: "+(", ".join(refs) or "none"), "External sync: unknown · local records only",
        "Forecast assumes eight-hour weekdays, no holidays. Missing inputs remain unknown.",
        *findings])
    return {"reports":reports,"notes":notes,"findings":findings,"currentReport":text,
            "read":[f for f in findings if fingerprint(f) in seen]}
