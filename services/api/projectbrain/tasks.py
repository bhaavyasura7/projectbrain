"""B03 local TaskStore. Caller must authorize and serialize writes by project."""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import delete, select

from .models import DependencyRow, TaskHistory, TaskRow, TaskRequirementLink
from .requirements import latest_requirement
from .artifacts import latest_artifact


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1, max_length=240)
    criteria: str = Field(max_length=20000)
    labels: str = Field(max_length=500)
    skills: str = Field(max_length=500)
    hours: float | None = Field(gt=0, le=100000)
    priority: str = Field(min_length=1, max_length=40)
    status: Literal["Draft", "Backlog", "In progress", "In review", "Blocked", "Done"]
    start: str
    date: str
    owner: str = Field(max_length=36)
    deps: list[str] = Field(max_length=500)
    requirement: str = Field(max_length=80)
    requirementRevision: int | None = Field(default=None, ge=1)
    revision: int = Field(ge=0)

    @field_validator("start", "date")
    @classmethod
    def valid_date(cls, value):
        if value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError("Date must be YYYY-MM-DD")
            date.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def validate_fields(self):
        if not self.title.strip():
            raise ValueError("Title is required")
        if self.start and self.date and self.start > self.date:
            raise ValueError("Start must not be after the due date")
        if len(self.deps) != len(set(self.deps)):
            raise ValueError("Duplicate dependency")
        return self


class TaskConflict(Exception):
    pass


class InvalidTask(Exception):
    pass


class TaskStore(Protocol):
    async def list(self, project_id: str) -> list[dict]: ...
    async def get(self, project_id: str, key: str) -> dict | None: ...
    async def create_draft(self, project_id: str, actor_id: str, task: TaskInput) -> None: ...
    async def apply_patch(self, project_id: str, actor_id: str, task: TaskInput, remove: bool = False) -> None: ...
    async def links(self, project_id: str) -> dict[str, list[str]]: ...


def validate_graph(graph: dict[str, list[str]]):
    # Iterative topological validation avoids recursion depth limits.
    from collections import deque
    incoming = {key: len(deps) for key, deps in graph.items()}
    successors = {key: [] for key in graph}
    for key, deps in graph.items():
        for dep in deps:
            if dep not in graph:
                raise InvalidTask(f"Unknown dependency: {dep}")
            successors[dep].append(key)
    queue = deque(key for key, count in incoming.items() if count == 0)
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for successor in successors[current]:
            incoming[successor] -= 1
            if incoming[successor] == 0:
                queue.append(successor)
    if visited != len(graph):
        raise InvalidTask("Dependency cycle detected")


class LocalTaskStore:
    def __init__(self, db):
        self.db = db

    async def links(self, project_id):
        edges = (await self.db.scalars(select(DependencyRow).where(
            DependencyRow.project_id == project_id
        ).order_by(DependencyRow.predecessor_key))).all()
        result = {}
        for edge in edges:
            result.setdefault(edge.task_key, []).append(edge.predecessor_key)
        return result

    @staticmethod
    def dto(row, deps, requirement=None):
        return {
            "id": row.key, "title": row.title, "criteria": row.criteria, "labels": row.labels,
            "skills": row.skills, "hours": row.hours, "priority": row.priority, "status": row.status,
            "start": row.start or "", "date": row.date or "", "owner": row.owner_id or "",
            "deps": deps, "requirement": requirement.requirement_key if requirement else "", "revision": row.revision,
            **({"requirementRevision": requirement.requirement_revision} if requirement else {}),
        }

    async def list(self, project_id):
        rows = (await self.db.execute(select(
            TaskRow.key, TaskRow.title, TaskRow.criteria, TaskRow.labels,
            TaskRow.skills, TaskRow.hours, TaskRow.priority, TaskRow.status,
            TaskRow.start, TaskRow.date, TaskRow.owner_id, TaskRow.revision,
        ).where(
            TaskRow.project_id == project_id, TaskRow.deleted.is_(False)
        ).order_by(TaskRow.key))).all()
        edges = await self.links(project_id)
        reqs = {k: (req_key, req_rev) for k, req_key, req_rev in (await self.db.execute(select(
            TaskRequirementLink.task_key, TaskRequirementLink.requirement_key, TaskRequirementLink.requirement_revision
        ).where(TaskRequirementLink.project_id == project_id))).all()}
        out = []
        for key, title, criteria, labels, skills, hours, priority, status, start, d, owner_id, revision in rows:
            req = reqs.get(key)
            out.append({
                "id": key, "title": title, "criteria": criteria, "labels": labels,
                "skills": skills, "hours": hours, "priority": priority, "status": status,
                "start": start or "", "date": d or "", "owner": owner_id or "",
                "deps": edges.get(key, []), "requirement": req[0] if req else "", "revision": revision,
                **({"requirementRevision": req[1]} if req else {}),
            })
        return out

    async def get(self, project_id, key):
        row = await self._row(project_id, key)
        if not row or row.deleted:
            return None
        return self.dto(row, (await self.links(project_id)).get(key, []), await self.db.get(TaskRequirementLink, (project_id, key)))

    async def history(self, project_id):
        rows = (await self.db.scalars(select(TaskHistory).where(TaskHistory.project_id == project_id)
                                      .order_by(TaskHistory.at, TaskHistory.revision))).all()
        return [row.snapshot for row in rows]

    async def _row(self, project_id, key):
        return await self.db.scalar(select(TaskRow).where(TaskRow.project_id == project_id, TaskRow.key == key))

    async def create_draft(self, project_id, actor_id, task):
        if task.status != "Draft":
            raise InvalidTask("New tasks must start in Draft")
        if await self._row(project_id, task.id):
            raise TaskConflict("Task key already exists")
        await self.apply_patch(project_id, actor_id, task)

    async def apply_patch(self, project_id, actor_id, task, remove=False, assignment_owner=None, previous_owner=""):
        row = await self._row(project_id, task.id)
        if (row and row.deleted) or (row.revision if row else 0) != task.revision:
            raise TaskConflict("Stale or deleted task")
        if remove and not row:
            raise InvalidTask("Task does not exist")
        if task.owner != (row.owner_id or "" if row else ""):
            if not row or (row.owner_id or "") != previous_owner or not assignment_owner or task.owner != assignment_owner or actor_id != assignment_owner or remove:
                raise InvalidTask("Assignment requires its approval and acceptance workflow")
        if row and row.owner_id and not remove:
            prior = await self.get(project_id, task.id)
            if any(getattr(task, k) != prior[k] for k in ("hours", "skills", "start", "date")) or set(task.deps) != set(prior["deps"]):
                raise InvalidTask("Assigned capacity or schedule changes require a reviewed reassignment workflow")
        existing_link = await self.db.get(TaskRequirementLink, (project_id, task.id))
        selected_requirement = None
        if task.requirement and not remove and (not existing_link or existing_link.requirement_key != task.requirement):
            selected_requirement = await latest_requirement(self.db, project_id, task.requirement, approved=True)
            if selected_requirement is None:
                raise InvalidTask("Select an approved requirement in this project")
        if not row and (await latest_requirement(self.db, project_id, task.id) or await latest_artifact(self.db, project_id, task.id)):
            raise InvalidTask("Task key conflicts with a requirement")
        if task.status == "Done":
            raise InvalidTask("Completion requires verified evidence")
        if not row and task.status != "Draft":
            raise InvalidTask("New tasks must start in Draft")
        graph = {item["id"]: item["deps"] for item in await self.list(project_id)}
        if remove:
            graph.pop(task.id)
        else:
            graph[task.id] = task.deps
        validate_graph(graph)
        if row:
            self.db.add(TaskHistory(project_id=project_id, task_key=task.id, revision=row.revision,
                                    actor_id=actor_id, at=datetime.now(timezone.utc).isoformat(),
                                    snapshot=self.dto(row, (await self.links(project_id)).get(task.id, []), existing_link)))
        else:
            row = TaskRow(id=str(uuid4()), project_id=project_id, key=task.id)
            self.db.add(row)
        if remove:
            row.deleted = True
        else:
            for key in ("title", "criteria", "labels", "skills", "hours", "priority", "status"):
                setattr(row, key, getattr(task, key))
            row.start = task.start or None
            row.date = task.date or None
            row.owner_id = task.owner or None
            row.deleted = False
        row.revision = task.revision + 1
        await self.db.flush()
        if not remove:
            if existing_link and not task.requirement:
                await self.db.delete(existing_link)
            elif selected_requirement:
                if existing_link:
                    existing_link.requirement_key = selected_requirement.key
                    existing_link.requirement_revision = selected_requirement.revision
                else:
                    self.db.add(TaskRequirementLink(project_id=project_id, task_key=task.id,
                                                    requirement_key=selected_requirement.key,
                                                    requirement_revision=selected_requirement.revision))
        await self.db.flush()
        await self.db.execute(delete(DependencyRow).where(
            DependencyRow.project_id == project_id, DependencyRow.task_key == task.id))
        if not remove:
            self.db.add_all(DependencyRow(project_id=project_id, task_key=task.id, predecessor_key=dep) for dep in task.deps)
        await self.db.flush()
