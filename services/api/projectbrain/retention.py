"""B23 retention policy inspection and explicit source expiration cleanup."""
from __future__ import annotations

import argparse
import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .config import Settings
from .db import database
from .memory import purge_source
from .model_policy import get_policy
from .models import Audit, Membership, Project, SourceVersion


def cutoff_date(zone: str, retention_days: int, *, reference_time: datetime | None = None) -> str:
    """Compute ISO YYYY-MM-DD cutoff matching workspace UI (`today(zone) - retention_days`)."""
    now_utc = reference_time or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_day = now_utc.astimezone(ZoneInfo(zone)).date()
    return (local_day - timedelta(days=retention_days)).isoformat()


async def expired_sources(
    db,
    project_id: str,
    *,
    reference_time: datetime | None = None,
    retention_days: int | None = None,
) -> tuple[str, list[dict]]:
    """Return `(cutoff, candidates)` for source keys whose latest version predates `cutoff`."""
    project = await db.get(Project, project_id)
    if project is None:
        raise ValueError(f"Unknown project {project_id}")
    policy = await get_policy(db, project_id)
    days = policy.retention if retention_days is None else retention_days
    cutoff = cutoff_date(project.zone, days, reference_time=reference_time)

    rows = (await db.scalars(
        select(SourceVersion)
        .where(SourceVersion.project_id == project_id)
        .order_by(SourceVersion.key, SourceVersion.revision.desc())
    )).all()
    latest_by_key: dict[str, SourceVersion] = {}
    for row in rows:
        if row.key not in latest_by_key:
            latest_by_key[row.key] = row

    ref_day = date.fromisoformat(cutoff) + timedelta(days=days)
    candidates = []
    for key in sorted(latest_by_key):
        latest = latest_by_key[key]
        if latest.date < cutoff:
            age_days = (ref_day - date.fromisoformat(latest.date)).days
            candidates.append({
                "source_key": key,
                "latest_revision": latest.revision,
                "latest_date": latest.date,
                "cutoff": cutoff,
                "age_days": age_days,
                "retention_days": days,
            })
    return cutoff, candidates


async def _owner_id(db, project_id: str) -> str | None:
    member = await db.scalar(
        select(Membership).where(Membership.project_id == project_id, Membership.role == "Owner")
    )
    return member.user_id if member else None


async def apply_retention(
    db,
    project_id: str,
    *,
    actor_id: str | None = None,
    reference_time: datetime | None = None,
    retention_days: int | None = None,
    dry_run: bool = True,
) -> dict:
    """Inspect expired sources and optionally purge them using `memory.purge_source`."""
    cutoff, candidates = await expired_sources(
        db,
        project_id,
        reference_time=reference_time,
        retention_days=retention_days,
    )
    purged: list[str] = []
    if not dry_run and candidates:
        project = await db.get(Project, project_id)
        audit_actor = actor_id or await _owner_id(db, project_id)
        for item in candidates:
            await purge_source(db, project_id, item["source_key"])
            purged.append(item["source_key"])
        project.version += 1
        if audit_actor:
            db.add(Audit(
                id=str(uuid4()),
                project_id=project_id,
                actor_id=audit_actor,
                at=(reference_time or datetime.now(timezone.utc)).isoformat(),
                action=f"Retention purge: {len(purged)} expired sources",
            ))
        await db.flush()
    return {
        "project_id": project_id,
        "cutoff": cutoff,
        "dry_run": dry_run,
        "expired_count": len(candidates),
        "candidates": candidates,
        "purged": purged,
    }


async def _run_cli(args) -> int:
    import json
    settings = Settings.from_env()
    engine, sessions = database(settings.database_url)
    try:
        async with sessions.begin() as db:
            project_ids = [args.project] if args.project else list((await db.scalars(select(Project.id).order_by(Project.id))).all())
            results = []
            for pid in project_ids:
                results.append(await apply_retention(db, pid, dry_run=not args.apply))
        print(json.dumps({"dry_run": not args.apply, "projects": results}, indent=2))
        return 0
    finally:
        await engine.dispose()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=None, help="Limit scan to a single project UUID")
    parser.add_argument("--apply", action="store_true", help="Execute purge (default is dry-run)")
    parser.add_argument("--confirm-prune", action="store_true", help="Required alongside --apply to mutate DB")
    args = parser.parse_args(argv)
    if args.apply and not args.confirm_prune:
        parser.error("--apply requires --confirm-prune")
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
