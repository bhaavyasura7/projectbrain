"""Ground new work in a single statement. Only a reviewed draft can enter the board."""
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .models import TaskRow
from .sources import LINE
from .tasks import InvalidTask, LocalTaskStore, TaskInput


class DraftFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    title: str = Field(min_length=1, max_length=240)
    start: str = ""
    date: str = ""
    hours: float | None = Field(default=None, gt=0, le=100000)

    @field_validator("title")
    @classmethod
    def title_required(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("Enter a task title")
        return " ".join(value.split())


def suggested_title(candidate):
    if candidate.task_key or candidate.kind not in {"planned", "commitment"} or candidate.condition:
        return None
    # Unresolved task identifiers and conditional promises need clarification.
    if re.search(r"\b[A-Z][A-Z0-9]{0,15}-\d+\b|\b(?:unless|if|once|after|maybe|might|not|never)\b|\?", candidate.quote, re.I):
        return None
    line = LINE.fullmatch(candidate.quote)
    text = line.group(4) if line else candidate.quote
    text = re.sub(r"^(?:(?:I|we)\s+(?:will|plan to|promise to|commit to)|I['’]ll|we['’]ll|planned|next step|planning to)\s*[:\-]?\s+", "", text, flags=re.I)
    text = re.sub(r"\s+(?:by\s+)?(?:today|tomorrow|\d{4}-\d\d-\d\d)[.!]?$", "", text, flags=re.I)
    text = " ".join(text.split()).strip(" .")
    if len(text) < 4 or len(text) > 240:
        return None
    return text[:1].upper() + text[1:]


def normalized(title):
    return " ".join(re.findall(r"\w+", title.casefold()))


async def create_linked_draft(db, project, actor, candidate, fields):
    # The caller holds the project write lock and has verified the source and review token.
    rows = (await db.execute(select(TaskRow.key, TaskRow.title, TaskRow.deleted)
                             .where(TaskRow.project_id == project))).all()
    title = normalized(fields.title)
    if not title:
        raise InvalidTask("Enter a descriptive title")
    if any(not deleted and normalized(existing) == title for _, existing, deleted in rows):
        raise InvalidTask("This project already has a task with that title")
    keys = {key.casefold() for key, _, _ in rows}
    number = 1
    while f"pb-{number}" in keys:
        number += 1
    task = TaskInput(id=f"PB-{number}", title=fields.title, criteria="", labels="", skills="",
                     priority="Medium", status="Draft", owner="", deps=[], requirement="", revision=0,
                     hours=fields.hours, start=fields.start, date=fields.date)
    await LocalTaskStore(db).create_draft(project, actor, task)
    candidate.task_key = task.id
    candidate.task_revision = 1
