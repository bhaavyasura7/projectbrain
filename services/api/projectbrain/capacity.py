"""B15 member-declared capacity and owner-confirmed revisions."""
from datetime import date, datetime, timezone
from math import isfinite
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from .models import CapacityRevision, Membership


class CapacityInvalid(Exception):
    pass


class CapacityConflict(Exception):
    pass


class Declaration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["capacityDeclare"]
    revision: int = Field(ge=1)
    skills: str = Field(max_length=500)
    hours: float = Field(ge=0, le=10000)
    reserved: float = Field(ge=0, le=10000)
    starts: str = Field(max_length=10)
    ends: str = Field(max_length=10)
    consent: bool

    @model_validator(mode="after")
    def validate_range(self):
        if not isfinite(self.hours) or not isfinite(self.reserved) or self.reserved > self.hours:
            raise ValueError("Invalid hours")
        if self.consent:
            start, end = date.fromisoformat(self.starts), date.fromisoformat(self.ends)
            if start.isoformat() != self.starts or end.isoformat() != self.ends or start > end:
                raise ValueError("Invalid availability range")
        elif self.skills or self.hours or self.reserved or self.starts or self.ends:
            raise ValueError("Withdrawal must omit capacity details")
        return self


class CapacityReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["profileReview"]
    id: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=1)
    approve: bool


def now():
    return datetime.now(timezone.utc).isoformat()


async def latest(db, project, user):
    return await db.scalar(select(CapacityRevision).where(CapacityRevision.project_id == project,
        CapacityRevision.user_id == user).order_by(CapacityRevision.revision.desc()).limit(1))


async def declare(db, project, member, command):
    if member.revision != command.revision:
        raise CapacityConflict("Stale member revision")
    if not member.active or member.role == "Observer":
        raise CapacityInvalid("Active non-observer membership required")
    member.revision += 1
    db.add(CapacityRevision(project_id=project, user_id=member.user_id, revision=member.revision,
           skills=command.skills.strip(), hours=command.hours, reserved=command.reserved,
           starts=command.starts, ends=command.ends, consent=command.consent, at=now()))
    await db.flush()


async def review(db, project, actor, command):
    member = await db.get(Membership, (project, command.id))
    if not member or not member.active or member.role == "Observer":
        raise CapacityInvalid("Active non-observer membership required")
    if member.revision != command.revision:
        raise CapacityConflict("Stale member revision")
    prev = await latest(db, project, member.user_id)
    if not prev or not prev.consent or prev.revision != member.revision:
        raise CapacityConflict("A current consented declaration is required")
    member.revision += 1
    db.add(CapacityRevision(project_id=project, user_id=member.user_id, revision=member.revision,
           skills=prev.skills, hours=prev.hours, reserved=prev.reserved, starts=prev.starts, ends=prev.ends,
           consent=True, reviewer_id=actor if command.approve else None, at=now()))
    await db.flush()


async def capacity_view(db, project, actor, memberships):
    rows = (await db.scalars(select(CapacityRevision).where(CapacityRevision.project_id == project)
                             .order_by(CapacityRevision.user_id, CapacityRevision.revision))).all()
    latest_rows = {r.user_id: r for r in rows}
    current = {m["id"]: m for m in memberships}
    owner = current[actor]["role"] == "Owner"
    history = []
    for r in rows:
        member = current.get(r.user_id)
        if not member:
            continue
        # Withdrawn consent hides old declarations from other members, including owner.
        last = latest_rows[r.user_id]
        if r.user_id == actor or (owner and last.consent and member["active"] and member["role"] != "Observer"):
            history.append({**member, "revision": r.revision, **fields(r, bool(r.reviewer_id))})
    for member in memberships:
        r = latest_rows.get(member["id"])
        if not r or not r.consent or not member["active"] or member["role"] == "Observer":
            continue
        member.update(fields(r, bool(r.reviewer_id and r.revision == member["revision"])))
    return history


def fields(r, verified):
    return {"skills": r.skills, "hours": r.hours, "reserved": r.reserved, "from": r.starts, "to": r.ends,
            "consent": r.consent, "verified": verified, **({"verifiedBy": r.reviewer_id} if verified else {})}
