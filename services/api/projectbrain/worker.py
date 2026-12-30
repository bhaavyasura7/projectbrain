"""Standalone local worker: run with python -m projectbrain.worker."""
import asyncio
import logging
import os
from pathlib import Path
import signal
import time
from uuid import uuid4

from sqlalchemy import select

from .adapters.recall import Recall
from .meeting_delivery import poll_meetings
from .db import database
from .delivery_agent import run_enabled
from .jobs import claim, dispatch_one, process, settle
from .model_config import load_model_config
from .model_gateway import reconcile_runs
from .models import Project
from .retention import apply_retention

logger = logging.getLogger("projectbrain.worker")


async def maintenance(sessions, *, auto_purge: bool = False) -> dict:
    """Reconcile timed-out model runs and optionally apply retention policy across projects."""
    reconciled_total = 0
    purged_total = 0
    async with sessions.begin() as db:
        project_ids = list((await db.scalars(select(Project.id).order_by(Project.id))).all())
    for pid in project_ids:
        async with sessions.begin() as db:
            reconciled_total += len(await reconcile_runs(db, pid))
            if auto_purge:
                res = await apply_retention(db, pid, dry_run=False)
                purged_total += len(res.get("purged", []))
    return {"reconciled": reconciled_total, "purged": purged_total}


async def tick(sessions, worker_id):
    # Commit dispatch before claiming; a crash cannot lose domain outbox events.
    async with sessions.begin() as db:
        dispatched = await dispatch_one(db)
    async with sessions.begin() as db:
        lease = await claim(db, worker_id)
    if lease is None:
        return dispatched
    # A crashed process leaves a durable lease; a new worker can reclaim it.
    try:
        async with sessions.begin() as db:
            await process(db, lease)
    except Exception:
        logger.warning("Local processing failed; retry if lease is still valid")
        async with sessions.begin() as db:
            await settle(db, lease, "retry", "retry")
    return True


async def watch_meetings(sessions, provider, stop):
    while not stop.is_set():
        try:
            await poll_meetings(sessions, provider)
        except Exception:
            logger.warning("Meeting delivery cycle failed. Pending imports will be retried.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except asyncio.TimeoutError:
            pass


def healthy(path: Path, now: float) -> bool:
    """A live process alone does not prove database dispatch is working."""
    try:
        return 0 <= now - path.stat().st_mtime < 90
    except OSError:
        return False


async def run():
    engine, sessions = database(os.environ["DATABASE_URL"])
    marker = os.environ.get("PB_WORKER_HEARTBEAT")
    heartbeat = Path(marker) if marker else None
    if heartbeat:
        heartbeat.unlink(missing_ok=True)
    worker_id = str(uuid4())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stop.set)
    try:
        cfg = load_model_config()
        route = cfg.llm.extraction.primary or "manual-rules"
        external = bool(cfg.providers)
    except Exception:
        route = "local-rules"
        external = False
    try:
        maint_seconds = max(0, int(os.environ.get("PB_WORKER_MAINTENANCE_SECONDS", "0").strip() or "0"))
    except ValueError:
        maint_seconds = 0
    auto_purge = os.environ.get("PB_WORKER_AUTO_PURGE") == "1"
    logger.info(
        "Worker started (extraction_route=%s, external_configured=%s, maintenance_seconds=%s, auto_purge=%s)",
        route,
        external,
        maint_seconds,
        auto_purge,
    )
    provider = Recall.configured()
    watcher = asyncio.create_task(watch_meetings(sessions, provider, stop)) if provider else None
    last_sweep = None
    last_maint = 0.0
    try:
        while not stop.is_set():
            try:
                if last_sweep is None or time.monotonic() - last_sweep >= 60:
                    last_sweep = time.monotonic()
                    await run_enabled(sessions)
                if maint_seconds and time.monotonic() - last_maint >= maint_seconds:
                    last_maint = time.monotonic()
                    summary = await maintenance(sessions, auto_purge=auto_purge)
                    if summary["reconciled"] or summary["purged"]:
                        logger.info("Worker maintenance complete: %s", summary)
                processed = await tick(sessions, worker_id)
                if heartbeat:
                    heartbeat.touch(mode=0o600)
                if processed:
                    continue
            except Exception:
                # Do not log DB connection strings, payloads, or raw exception text.
                logger.warning("Worker database cycle failed; waiting before recovery")
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass
    finally:
        stop.set()
        if heartbeat:
            heartbeat.unlink(missing_ok=True)
        if watcher:
            await watcher
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(run())
