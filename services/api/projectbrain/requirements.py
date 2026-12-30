"""B08 immutable requirement revisions, approved scope and scoped trace checks."""
from datetime import datetime, timezone
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .models import ArtifactVersion, RequirementVersion, TaskHistory, TaskRow


class RequirementInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    kind: Literal["Requirement"]
    title: str = Field(min_length=1, max_length=240)
    body: str = Field(min_length=1, max_length=20000)
    source: str = Field(min_length=1, max_length=20000)
    links: list[str] = Field(max_length=100)
    revision: int = Field(ge=0)
    approved: bool
    author: str = Field(max_length=100)
    at: str = Field(max_length=100)

    @field_validator("title", "body", "source")
    @classmethod
    def nonempty(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("Required text must be nonempty")
        return value

    @field_validator("links")
    @classmethod
    def valid_links(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate links")
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}@[1-9][0-9]{0,8}", item) for item in value):
            raise ValueError("Links must be exact revision references")
        return value


class RequirementConflict(Exception):
    pass


class RequirementInvalid(Exception):
    pass


def dto(row):
    return {"id": row.key, "kind": "Requirement", "title": row.title, "body": row.body,
            "source": row.source, "links": row.links, "revision": row.revision, "approved": row.approved,
            "at": row.at, "author": row.author_id}


async def list_requirements(db, project_id):
    rows = (await db.scalars(select(RequirementVersion).where(RequirementVersion.project_id == project_id)
                            .order_by(RequirementVersion.key, RequirementVersion.revision))).all()
    return [dto(row) for row in rows]


async def latest_requirement(db, project_id, key, approved=False):
    stmt = select(RequirementVersion).where(RequirementVersion.project_id == project_id, RequirementVersion.key == key)
    if approved:
        stmt = stmt.where(RequirementVersion.approved.is_(True))
    return await db.scalar(stmt.order_by(RequirementVersion.revision.desc()).limit(1))


async def validate_trace(db, project_id, item):
    targets = []
    for link in item.links:
        key, revision = link.rsplit("@", 1)
        revision = int(revision)
        if key == item.id:
            raise RequirementInvalid("Self-referential requirement link")
        requirement = await db.get(RequirementVersion, (project_id, key, revision))
        artifact = await db.get(ArtifactVersion, (project_id, key, revision))
        task = await db.scalar(select(TaskRow).where(TaskRow.project_id == project_id, TaskRow.key == key))
        task_exists = bool(task and not task.deleted and task.revision == revision)
        if not task_exists and task:
            task_exists = await db.get(TaskHistory, (project_id, key, revision)) is not None
        if sum(map(bool, (requirement, artifact, task_exists))) != 1:
            raise RequirementInvalid("Unknown or ambiguous trace revision")
        if item.approved and ((requirement and not requirement.approved) or (artifact and not artifact.approved)):
            raise RequirementInvalid("Cannot verify a link to an unapproved artifact")
        targets.append((key, revision, artifact.kind if artifact else "Requirement" if requirement else "Task"))
    return targets


async def save_requirement(db, project_id, actor_id, item):
    existing = await latest_requirement(db, project_id, item.id)
    if (existing.revision if existing else 0) != item.revision:
        raise RequirementConflict("Stale requirement version")
    # DTO keys are shared by requirements/tasks for unambiguous human trace refs.
    collision = await db.scalar(select(TaskRow.id).where(TaskRow.project_id == project_id, TaskRow.key == item.id))
    artifact = await db.scalar(select(ArtifactVersion.key).where(ArtifactVersion.project_id == project_id, ArtifactVersion.key == item.id).limit(1))
    if collision or artifact:
        raise RequirementInvalid("Requirement key conflicts with a task")
    await validate_trace(db, project_id, item)
    db.add(RequirementVersion(project_id=project_id, key=item.id, revision=item.revision + 1,
                              title=item.title, body=item.body, source=item.source, links=item.links,
                              approved=item.approved, author_id=actor_id, at=datetime.now(timezone.utc).isoformat()))
    await db.flush()
