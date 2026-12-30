"""B26 Guarded Plane mirror adapter (pause on disconnect, unknown-write lock)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from typing import Protocol
import urllib.error
import urllib.request
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from ..integrations import is_enabled
from ..model_policy import lock_project
from ..models import Audit, TaskRow, WorkspaceRecord


@dataclass(frozen=True)
class PlaneSyncResult:
    external_id: str
    updated_at: str


class PlaneTransport(Protocol):
    def sync_task(self, project_ref: str, task_payload: dict) -> PlaneSyncResult: ...
    def ping(self, project_ref: str) -> bool: ...


class HttpxPlaneTransport:
    """Explicit opt-in HTTP transport using environment credentials."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or os.environ.get("PB_PLANE_BASE_URL", "")).rstrip("/")
        self.api_key = (api_key or os.environ.get("PB_PLANE_API_KEY", "")).strip()

    def ping(self, project_ref: str) -> bool:
        if not self.base_url or not self.api_key:
            raise ConnectionError("Plane credentials not configured")
        req = urllib.request.Request(
            f"{self.base_url}/api/v1/workspaces/{project_ref}/",
            headers={"X-API-Key": self.api_key},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300

    def sync_task(self, project_ref: str, task_payload: dict) -> PlaneSyncResult:
        if not self.base_url or not self.api_key:
            raise ConnectionError("Plane credentials not configured")
        body = json.dumps(task_payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/v1/workspaces/{project_ref}/issues/",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "X-API-Key": self.api_key},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return PlaneSyncResult(external_id=str(data["id"]), updated_at=datetime.now(timezone.utc).isoformat())


async def _set_state(db, project_id: str, actor_id: str, *, healthy: bool, stale: bool, reason: str) -> dict:
    payload = {
        "healthy": healthy,
        "stale": stale,
        "reason": reason,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    row = await db.get(WorkspaceRecord, (project_id, "plane_state", "mirror"))
    if row is None:
        db.add(WorkspaceRecord(
            project_id=project_id,
            kind="plane_state",
            key="mirror",
            actor_id=actor_id,
            payload=payload,
        ))
    else:
        row.payload = payload
    await db.flush()
    return payload


async def check_mirror(
    db,
    project_id: str,
    actor_id: str,
    transport: PlaneTransport,
    *,
    project_ref: str = "default",
    overrides: dict[str, bool] | None = None,
) -> dict:
    """Ping Plane upstream; T21 marks mirror stale and pauses writes on disconnect."""
    await lock_project(db, project_id)
    if not await is_enabled(db, project_id, "Plane", overrides):
        raise HTTPException(403, "Plane capability is disabled")
    try:
        ok = transport.ping(project_ref)
    except (OSError, TimeoutError, urllib.error.URLError):
        ok = False
    if not ok:
        state = await _set_state(db, project_id, actor_id, healthy=False, stale=True, reason="Disconnected: writes paused")
        db.add(Audit(
            id=str(uuid4()),
            project_id=project_id,
            actor_id=actor_id,
            at=state["updated_at"],
            action="Plane disconnect detected: writes paused",
        ))
        await db.flush()
        return state
    pending_unknown = await db.scalar(
        select(WorkspaceRecord).where(WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "plane_unknown")
    )
    if pending_unknown is not None:
        return await _set_state(db, project_id, actor_id, healthy=True, stale=True, reason="Unreconciled write pending")
    return await _set_state(db, project_id, actor_id, healthy=True, stale=False, reason="Healthy")


async def push_task(
    db,
    project_id: str,
    actor_id: str,
    task_key: str,
    transport: PlaneTransport,
    *,
    project_ref: str = "default",
    overrides: dict[str, bool] | None = None,
) -> dict:
    """Push a local task to Plane; T09 records `unknown` on timeout and blocks retries until reconciled."""
    await lock_project(db, project_id)
    if not await is_enabled(db, project_id, "Plane", overrides):
        raise HTTPException(403, "Plane capability is disabled")

    state_row = await db.get(WorkspaceRecord, (project_id, "plane_state", "mirror"))
    if state_row and state_row.payload.get("stale"):
        raise HTTPException(409, "Plane mirror stale or disconnected; writes paused")

    unknown_row = await db.get(WorkspaceRecord, (project_id, "plane_unknown", task_key))
    if unknown_row is not None:
        raise HTTPException(409, "Uncertain Plane write pending reconciliation")

    task = await db.scalar(
        select(TaskRow).where(TaskRow.project_id == project_id, TaskRow.key == task_key, TaskRow.deleted.is_(False))
    )
    if task is None:
        raise HTTPException(404, "Task unavailable")

    payload = {
        "key": task.key,
        "title": task.title,
        "status": task.status,
        "revision": task.revision,
        "due": task.date,
    }
    try:
        result = transport.sync_task(project_ref, payload)
    except (TimeoutError, ConnectionError, OSError, urllib.error.URLError):
        now_iso = datetime.now(timezone.utc).isoformat()
        db.add(WorkspaceRecord(
            project_id=project_id,
            kind="plane_unknown",
            key=task.key,
            actor_id=actor_id,
            payload={"task": task.key, "revision": task.revision, "outcome": "unknown", "at": now_iso},
        ))
        await _set_state(db, project_id, actor_id, healthy=False, stale=True, reason="Write timeout: reconcile before retry")
        db.add(Audit(
            id=str(uuid4()),
            project_id=project_id,
            actor_id=actor_id,
            at=now_iso,
            action=f"Plane write outcome unknown for {task.key} (timeout)",
        ))
        await db.flush()
        return {"status": "unknown", "task": task.key, "stale": True}

    now_iso = result.updated_at
    mapped = await db.get(WorkspaceRecord, (project_id, "plane_map", task.key))
    map_payload = {"task": task.key, "external_id": result.external_id, "revision": task.revision, "at": now_iso}
    if mapped is None:
        db.add(WorkspaceRecord(project_id=project_id, kind="plane_map", key=task.key, actor_id=actor_id, payload=map_payload))
    else:
        mapped.payload = map_payload
    await _set_state(db, project_id, actor_id, healthy=True, stale=False, reason="Healthy")
    db.add(Audit(
        id=str(uuid4()),
        project_id=project_id,
        actor_id=actor_id,
        at=now_iso,
        action=f"Plane synced {task.key} -> {result.external_id}",
    ))
    await db.flush()
    return {"status": "synced", "task": task.key, "external_id": result.external_id}


async def reconcile_write(
    db,
    project_id: str,
    actor_id: str,
    task_key: str,
    *,
    external_id: str | None = None,
    applied_remotely: bool,
) -> dict:
    """Resolve an uncertain `unknown` Plane write cleanly before resuming sync."""
    await lock_project(db, project_id)
    unknown_row = await db.get(WorkspaceRecord, (project_id, "plane_unknown", task_key))
    if unknown_row is None:
        raise HTTPException(404, "No uncertain Plane write for task")
    await db.delete(unknown_row)
    now_iso = datetime.now(timezone.utc).isoformat()
    if applied_remotely and external_id:
        mapped = await db.get(WorkspaceRecord, (project_id, "plane_map", task_key))
        data = {"task": task_key, "external_id": external_id, "revision": unknown_row.payload["revision"], "at": now_iso}
        if mapped is None:
            db.add(WorkspaceRecord(project_id=project_id, kind="plane_map", key=task_key, actor_id=actor_id, payload=data))
        else:
            mapped.payload = data
    remaining = await db.scalar(
        select(WorkspaceRecord).where(
            WorkspaceRecord.project_id == project_id,
            WorkspaceRecord.kind == "plane_unknown",
            WorkspaceRecord.key != task_key,
        )
    )
    if remaining is None:
        await _set_state(db, project_id, actor_id, healthy=True, stale=False, reason="Reconciled")
    db.add(Audit(
        id=str(uuid4()),
        project_id=project_id,
        actor_id=actor_id,
        at=now_iso,
        action=f"Plane uncertain write reconciled for {task_key} (applied={applied_remotely})",
    ))
    await db.flush()
    return {"status": "reconciled", "task": task_key, "applied_remotely": applied_remotely}
