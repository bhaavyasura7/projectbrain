"""Human QA and verified GitHub delivery evidence."""
from collections import defaultdict
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .models import EvidenceEvent
from .proposals import digest


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Event(Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    task: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    revision: int = Field(ge=1)
    scope: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}@[1-9][0-9]{0,8}$")
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    run: str = Field(min_length=1, max_length=128)
    detail: str = Field(min_length=1, max_length=2000)
    outcome: Literal["Passed", "Failed", "Unknown"]

    @field_validator("detail", "run")
    @classmethod
    def required(cls, v):
        if not v.strip() or "\x00" in v:
            raise ValueError("Missing evidence")
        return v


class Manual(Event):
    kind: str = Field(max_length=112)
    criterion: str | None = Field(default=None,max_length=20000)
    test: str | None = Field(default=None,max_length=100)
    check: str | None = Field(default=None,max_length=20000)
    at: str = Field(default="",max_length=64)


class Record(Strict):
    type: Literal["evidence"]
    item: Manual


def parse(command, actor):
    item = Record.model_validate(command).item
    return item, "manual-" + item.id, digest([actor,item.model_dump(exclude={"at"})])


def approved(artifacts, kind):
    latest = {}
    for a in artifacts:
        if a["approved"] and a["kind"] == kind and a["revision"] > latest.get(a["id"],{}).get("revision",0):
            latest[a["id"]] = a
    return {f"{a['id']}@{a['revision']}": a for a in latest.values()}


def scope_for(task, artifacts):
    ref = f"{task['requirement']}@{task.get('requirementRevision')}"
    return next((a for a in artifacts if a["kind"]=="Requirement" and a["approved"]
                 and f"{a['id']}@{a['revision']}"==ref), None)


def lines(a):
    return [s for s in a["body"].split("\n") if s.strip()] if a else []


def validate(item, task, artifacts):
    if not task or task["revision"] != item.revision or item.scope != f"{task['requirement']}@{task.get('requirementRevision')}":
        raise HTTPException(409, "Task revision or scope changed")
    scope = scope_for(task,artifacts)
    if not scope:
        raise HTTPException(422, "Approved pinned requirement required")
    if item.kind == "QA":
        test = approved(artifacts,"Test case").get(item.test)
        if item.check is not None or item.criterion not in lines(scope) or not test or item.scope not in test["links"]:
            raise HTTPException(422, "Exact criterion and linked approved test case required")
    else:
        definition = approved(artifacts,"Definition of done").get(item.kind.removeprefix("Checklist "))
        if not item.kind.startswith("Checklist ") or item.criterion is not None or item.test is not None or item.check not in lines(definition):
            raise HTTPException(422, "Approved checklist item required")


async def events_for(db, project):
    rows = (await db.scalars(select(EvidenceEvent).where(EvidenceEvent.project_id==project)
                             .order_by(EvidenceEvent.project_version))).all()
    return [r.payload for r in rows if r.payload.get("origin") in ("Manual", "GitHub App")]


def gates(tasks, artifacts, events):
    by_task = defaultdict(list)
    has_live = False
    for e in events:
        by_task[e["task"]].append(e)
        if e.get("origin") == "GitHub App":
            has_live = True
    scopes = {
        f"{a['id']}@{a['revision']}": (a, lines(a))
        for a in artifacts
        if a["kind"] == "Requirement" and a["approved"]
    }
    tests = approved(artifacts,"Test case")
    definitions = approved(artifacts,"Definition of done")
    def_lines = {ver: lines(defn) for ver, defn in definitions.items()}
    results = []
    for t in tasks:
        ref = f"{t['requirement']}@{t.get('requirementRevision')}"
        scope, scope_lines = scopes.get(ref, (None, ()))
        current = [e for e in by_task[t["id"]] if scope and e["revision"]==t["revision"] and e["scope"]==ref
                   and e.get("origin") in ("Manual", "GitHub App")]
        activity = [e for e in current if e["origin"] == "GitHub App" and e["kind"] in ("Commit","PR open","PR merged")]
        head = activity[-1] if activity else None
        same = [e for e in current if head and e["commit"]==head["commit"]
                and (not e.get("repository") or e["repository"]==head["repository"])]
        ci = [e for e in same if e["origin"] == "GitHub App" and e["kind"]=="CI"]
        checks = {"Approved scope":bool(scope),
                  "Merged PR":bool(head and head["kind"]=="PR merged" and head["outcome"]=="Passed"),
                  "CI":bool(ci and ci[-1]["outcome"]=="Passed")}
        for line in scope_lines:
            qa = [e for e in same if e["kind"]=="QA" and e["criterion"]==line]
            last = qa[-1] if qa else None
            checks["QA · "+line] = bool(last and last["outcome"]=="Passed" and
                    ref in tests.get(last["test"],{}).get("links",[]))
        checks["Approved definition of done"] = bool(definitions)
        for version, d_lines in def_lines.items():
            for line in d_lines:
                records = [e for e in same if e["kind"]=="Checklist "+version and e["check"]==line]
                checks[f"{version} · {line}"] = bool(records and records[-1]["outcome"]=="Passed")
        if has_live:
            live_events = [e for e in current if e.get("origin") == "GitHub App"]
            live_activity = [e for e in live_events if e["kind"] in ("Commit", "PR open", "PR merged")]
            live_head = live_activity[-1] if live_activity else None
            live_same = [e for e in live_events if live_head and e["commit"] == live_head["commit"]
                         and (not e.get("repository") or e["repository"] == live_head["repository"])]
            live_ci = [e for e in live_same if e["kind"] == "CI"]
            checks["Live repository verification"] = bool(
                scope
                and live_head
                and live_head["kind"] == "PR merged"
                and live_head["outcome"] == "Passed"
                and live_ci
                and live_ci[-1]["outcome"] == "Passed"
            )
        else:
            checks["Live repository verification"] = False
        results.append({"task":t["id"],"revision":t["revision"],"checks":[{"label":k,"passed":v} for k,v in checks.items()]})
    return results
