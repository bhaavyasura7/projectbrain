"""Revision-scoped document embeddings. The query vector is never persisted."""
import json
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, FiniteFloat, model_validator
from sqlalchemy import text

from .model_gateway import Schema

Digest = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]
Vector = Annotated[list[FiniteFloat], Field(min_length=768, max_length=768)]


class Search(Schema):
    version: int = Field(ge=1)
    documents: list[Digest] = Field(min_length=1, max_length=64)
    query: Vector
    additions: dict[Digest, Vector] = Field(default_factory=dict, max_length=64)

    @model_validator(mode="after")
    def validate_batch(self):
        if set(self.additions).difference(self.documents):
            raise ValueError("Unexpected document")
        for vector in [self.query, *self.additions.values()]:
            if not 0.98 < sum(x*x for x in vector) < 1.02:
                raise ValueError("Expected normalized vectors")
        return self


async def available(db):
    if db.get_bind().dialect.name != "postgresql":
        return False
    return bool(await db.scalar(text("SELECT to_regclass('pb_search.embedding') IS NOT NULL")))


async def scores(db, project, actor, body):
    if not await available(db):
        raise HTTPException(503, "Vector store unavailable")
    scope = dict(project=project.id, actor=actor.id, rev=body.version)
    if body.additions:
        # The project is locked. Keep a single bounded snapshot per actor.
        await db.execute(text("""
            DELETE FROM pb_search.embedding WHERE project_id=:project AND actor_id=:actor
            AND NOT (digest = ANY(CAST(:keys AS varchar[])))"""), dict(scope, keys=body.documents))
        await db.execute(text("""
            INSERT INTO pb_search.embedding(project_id,actor_id,revision,digest,embedding)
            VALUES(:project,:actor,:rev,:digest,CAST(:vector AS vector))
            ON CONFLICT DO NOTHING"""), [
                dict(scope, digest=k, vector=json.dumps(v)) for k,v in body.additions.items()])
    found = await db.execute(text("""
        SELECT digest, 1 - (embedding <=> CAST(:query AS vector)) AS score
        FROM pb_search.embedding
        WHERE project_id=:project AND actor_id=:actor AND revision=:rev
        AND digest = ANY(CAST(:keys AS varchar[]))"""),
        dict(scope, query=json.dumps(body.query), keys=body.documents))
    return {"scores": dict(found.all())}
