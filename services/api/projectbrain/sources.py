"""B04 immutable, consented source versions and exact original spans."""
import hashlib
import re
from typing import Literal
from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from .models import SourceVersion, TranscriptSegment


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    kind: Literal["meetings", "checkins"] | None = None
    text: str = Field(min_length=1, max_length=100000)
    date: str
    consent: bool
    revision: int = Field(ge=0)
    author: str = Field(max_length=100)
    at: str = Field(max_length=100)

    @field_validator("date")
    @classmethod
    def valid_date(cls, value):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Date must be YYYY-MM-DD")
        date.fromisoformat(value)
        return value

    @field_validator("text")
    @classmethod
    def nonempty(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("Nonempty source text required")
        return value


LINE = re.compile(r"^\s*(?:(\d{1,2}:\d\d(?::\d\d)?)(?:\s*[–-]\s*(\d{1,2}:\d\d(?::\d\d)?))?\s+)?(?:([^:]{1,50}):\s*)?(.*)$")


def normalized_time(value):
    if not value:
        return None
    parts = value.split(":")
    if len(parts) == 2:
        parts.append("00")
    hour, minute, second = map(int, parts)
    if hour >= 24 or minute >= 60 or second >= 60:
        return None
    return f"{hour:02}:{minute:02}:{second:02}"


def segments(text):
    offset = 0
    for number, raw in enumerate(text.splitlines(keepends=True), 1):
        original = raw.rstrip("\r\n")
        if original.strip():
            match = LINE.fullmatch(original)
            start, end, speaker, body = match.groups() if match else (None, None, None, original)
            start, end = normalized_time(start), normalized_time(end)
            if end and (not start or end < start):
                end = None
            yield {"line": number, "speaker": speaker.strip() if speaker and speaker.strip() else None,
                   "start": start, "end": end, "span_start": offset,
                   "span_end": offset + len(original), "text": original}
        offset += len(raw)


def dto(row):
    return {"kind": row.kind, "id": row.key, "revision": row.revision, "text": row.text, "date": row.date,
            "at": row.at, "author": row.author_id, "consent": row.consent}


async def list_sources(db, project_id):
    rows = (await db.execute(select(
        SourceVersion.kind, SourceVersion.key, SourceVersion.revision, SourceVersion.text,
        SourceVersion.date, SourceVersion.at, SourceVersion.author_id, SourceVersion.consent,
    ).where(SourceVersion.project_id == project_id).order_by(SourceVersion.at, SourceVersion.revision))).all()
    return [
        {"kind": kind, "id": key, "revision": rev, "text": text, "date": d,
         "at": at, "author": author_id, "consent": consent}
        for kind, key, rev, text, d, at, author_id, consent in rows
    ]


async def latest_source(db, project_id, key):
    return await db.scalar(select(SourceVersion).where(SourceVersion.project_id == project_id, SourceVersion.key == key)
                           .order_by(SourceVersion.revision.desc()).limit(1))


async def save_source(db, project_id, user_id, kind, source):
    row = SourceVersion(project_id=project_id, key=source.id, revision=source.revision + 1,
                        author_id=user_id, kind=kind, text=source.text, date=source.date,
                        at=datetime.now(timezone.utc).isoformat(), consent=True,
                        content_hash=hashlib.sha256(source.text.encode("utf-8")).hexdigest())
    db.add(row)
    await db.flush()
    db.add_all(TranscriptSegment(project_id=project_id, source_key=source.id, source_revision=row.revision, **segment)
               for segment in segments(source.text))
    await db.flush()
    return row
