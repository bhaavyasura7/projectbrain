"""B09: immutable artifacts and exact, project-scoped trace references."""
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import Field, model_validator
from sqlalchemy import select

from .models import ArtifactTrace, ArtifactVersion, RequirementVersion, TaskRow
from .requirements import RequirementInput, RequirementConflict, RequirementInvalid, validate_trace


class ArtifactInput(RequirementInput):
    kind: Literal["ADR", "Document", "Test case", "Definition of done", "Test result", "Milestone"]
    due: str | None = None
    alternatives: str | None = Field(default=None, max_length=20000)
    outcome: Literal["Pass", "Fail", "Blocked"] | None = None

    @model_validator(mode="after")
    def validate_kind(self):
        if self.kind=="Milestone":
            if not self.due or date.fromisoformat(self.due).isoformat()!=self.due:
                raise ValueError("Milestone needs an ISO date")
        elif self.due is not None:
            raise ValueError("Only milestones have a deadline")
        if self.kind != "ADR" and self.alternatives is not None:
            raise ValueError("Alternatives belong to ADRs")
        if (self.kind == "Test result") != (self.outcome is not None):
            raise ValueError("Test results require an outcome")
        return self


async def latest_artifact(db, project_id, key):
    return await db.scalar(select(ArtifactVersion).where(
        ArtifactVersion.project_id == project_id, ArtifactVersion.key == key
    ).order_by(ArtifactVersion.revision.desc()).limit(1))


async def list_artifacts(db, project_id):
    rows = (await db.scalars(select(ArtifactVersion).where(ArtifactVersion.project_id == project_id)
                             .order_by(ArtifactVersion.key, ArtifactVersion.revision))).all()
    traces = (await db.scalars(select(ArtifactTrace).where(ArtifactTrace.project_id == project_id)
                               .order_by(ArtifactTrace.target_key, ArtifactTrace.target_revision))).all()
    links = {}
    for trace in traces:
        links.setdefault((trace.artifact_key, trace.artifact_revision), []).append(f"{trace.target_key}@{trace.target_revision}")
    return [{"id": r.key, "kind": r.kind, "title": r.title, "body": r.body, "source": r.source,
             "links": links.get((r.key, r.revision), []), "revision": r.revision, "approved": r.approved,
             "author": r.author_id, "at": r.at,
             **({"due": r.due} if r.due else {}),
             **({"alternatives": r.alternatives} if r.alternatives is not None else {}),
             **({"outcome": r.outcome} if r.outcome is not None else {})} for r in rows]


async def save_artifact(db, project_id, actor_id, item: ArtifactInput):
    previous = await latest_artifact(db, project_id, item.id)
    if (previous.revision if previous else 0) != item.revision:
        raise RequirementConflict("Stale artifact version")
    if previous and previous.kind != item.kind:
        raise RequirementInvalid("Artifact kind cannot change")
    if await db.scalar(select(RequirementVersion.key).where(RequirementVersion.project_id == project_id,
                                                           RequirementVersion.key == item.id).limit(1)) or await db.scalar(
        select(TaskRow.id).where(TaskRow.project_id == project_id, TaskRow.key == item.id)):
        raise RequirementInvalid("Artifact key conflicts with existing record")
    targets = await validate_trace(db, project_id, item)
    if item.kind == "Test result":
        tests = [x for x in targets if x[2] == "Test case"]
        if len(tests) != 1:
            raise RequirementInvalid("Test result requires exactly one test case revision")
        test = await db.get(ArtifactVersion, (project_id, tests[0][0], tests[0][1]))
        if not test.approved:
            raise RequirementInvalid("Test case must be approved before recording a result")
    revision = item.revision + 1
    db.add(ArtifactVersion(project_id=project_id, key=item.id, revision=revision,
                           kind=item.kind, due=item.due, title=item.title, body=item.body, source=item.source,
                           alternatives=item.alternatives, outcome=item.outcome, approved=item.approved,
                           author_id=actor_id, at=datetime.now(timezone.utc).isoformat()))
    await db.flush()
    db.add_all(ArtifactTrace(project_id=project_id, artifact_key=item.id, artifact_revision=revision,
                            target_key=key, target_revision=rev, target_kind=kind) for key, rev, kind in targets)
    await db.flush()
