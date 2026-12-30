"""Capability flags, per-project toggles, connection status, and recording inventory."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .models import WorkspaceRecord


@dataclass(frozen=True)
class CapabilitySpec:
    name: str
    scope: str
    description: str
    action: Literal["configure", "transcribe", "import", "export", "capture", "meeting", "calendar"]
    hosted: bool = False
    flag_env: str | None = None
    default_available: bool = False
    tier: Literal["P1", "P2"] = "P2"


CATALOG: tuple[CapabilitySpec, ...] = (
    # M7 P1 capabilities
    CapabilitySpec(
        "GitHub App",
        "read-only webhook & PR/CI evidence",
        "Receive signed GitHub delivery webhooks into project verification checks",
        "configure",
        hosted=False,
        flag_env="PB_ENABLE_GITHUB",
        tier="P1",
    ),
    CapabilitySpec(
        "Plane",
        "scoped work-item mirror & guarded sync",
        "Synchronize approved tasks with Plane while pausing writes on disconnect",
        "configure",
        hosted=True,
        flag_env="PB_ENABLE_PLANE",
        tier="P1",
    ),
    CapabilitySpec(
        "Audio transcription",
        "consented local/approved speech to editable segments",
        "Transcribe consented meeting audio with original-language segment review",
        "transcribe",
        hosted=False,
        flag_env="PB_ENABLE_SPEECH",
        tier="P1",
    ),
    CapabilitySpec(
        "ICS export",
        "project calendar tasks, milestones, and commitments",
        "Download RFC 5545 calendar feed for schedules and deadlines",
        "export",
        hosted=False,
        default_available=True,
        tier="P1",
    ),
    CapabilitySpec(
        "Notification digest",
        "role-scoped status summary digest",
        "Download a concise project status and reminder digest",
        "export",
        hosted=False,
        default_available=True,
        tier="P1",
    ),
    # M8 P2 gated capabilities (default OFF unless explicitly configured/flagged)
    CapabilitySpec(
        "Meetily",
        "consented meeting transcript bundle import",
        "Import consented Meetily JSON/Markdown speaker segments",
        "import",
        hosted=False,
        flag_env="PB_ENABLE_MEETILY",
        tier="P2",
    ),
    CapabilitySpec(
        "Khoj",
        "project-scoped read-only semantic bridge",
        "Read-only local semantic search scoped strictly to this project",
        "configure",
        hosted=False,
        flag_env="PB_ENABLE_KHOJ",
        tier="P2",
    ),
    CapabilitySpec(
        "Google free/busy",
        "consented availability free/busy window overlay",
        "Read free/busy intervals only without importing private event details",
        "calendar",
        hosted=True,
        flag_env="PB_ENABLE_GCAL",
        tier="P2",
    ),
    CapabilitySpec(
        "Browser clip",
        "explicit user-selected caption or text clip",
        "Normalize consented manual browser selections into segment drafts",
        "capture",
        hosted=False,
        flag_env="PB_ENABLE_CAPTURE",
        tier="P2",
    ),
    CapabilitySpec(
        "VS Code",
        "read-only IDE task & ADR view",
        "Serve read-only task and ADR summaries for workspace IDE navigation",
        "configure",
        hosted=False,
        flag_env="PB_ENABLE_VSCODE",
        tier="P2",
    ),
    CapabilitySpec(
        "PWA",
        "installable read-only shell & offline viewer",
        "Enable progressive web shell manifest metadata",
        "configure",
        hosted=False,
        flag_env="PB_ENABLE_PWA",
        tier="P2",
    ),
    CapabilitySpec(
        "MCP",
        "read-only local Model Context Protocol bridge",
        "Expose read-only project summaries over stdio MCP",
        "configure",
        hosted=False,
        flag_env="PB_ENABLE_MCP",
        tier="P2",
    ),
    CapabilitySpec(
        "Meeting bot",
        "explicitly joined consented meeting stream",
        "Gated live meeting bot requiring active host consent and P1 checks",
        "meeting",
        hosted=True,
        flag_env="PB_ENABLE_BOT",
        tier="P2",
    ),
)

CATALOG_BY_NAME = {spec.name: spec for spec in CATALOG}


class IntegrationCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["integrations"]
    adapter: str = Field(min_length=1, max_length=60)
    enabled: bool
    scope: str = Field(min_length=1, max_length=240)
    hosted: bool | None = None


def is_available(spec: CapabilitySpec, overrides: dict[str, bool] | None = None) -> bool:
    if overrides and spec.name in overrides:
        return bool(overrides[spec.name])
    if spec.default_available:
        return True
    return bool(spec.flag_env and os.environ.get(spec.flag_env) == "1")


async def toggle_integration(
    db,
    project_id: str,
    actor_id: str,
    cmd: IntegrationCommand,
    overrides: dict[str, bool] | None = None,
) -> dict:
    spec = CATALOG_BY_NAME.get(cmd.adapter)
    if spec is None or not is_available(spec, overrides):
        raise PermissionError("Requested integration capability is unavailable")
    if cmd.scope.strip() != spec.scope:
        raise ValueError("Integration scope mismatch")
    payload = {
        "name": spec.name,
        "enabled": cmd.enabled,
        "scope": spec.scope,
        "stale": False,
        "hosted": spec.hosted,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    row = await db.get(WorkspaceRecord, (project_id, "integration", spec.name))
    if row is None:
        db.add(WorkspaceRecord(
            project_id=project_id,
            kind="integration",
            key=spec.name,
            actor_id=actor_id,
            payload=payload,
        ))
    else:
        row.payload = {**row.payload, **payload}
    await db.flush()
    return payload


async def is_enabled(
    db,
    project_id: str,
    name: str,
    overrides: dict[str, bool] | None = None,
) -> bool:
    spec = CATALOG_BY_NAME.get(name)
    if spec is None or not is_available(spec, overrides):
        return False
    row = await db.get(WorkspaceRecord, (project_id, "integration", name))
    return bool(row and row.payload.get("enabled"))


async def capabilities_view(
    db,
    project_id: str,
    observer: bool,
    overrides: dict[str, bool] | None = None,
    *,
    ws_rows: list[WorkspaceRecord] | None = None,
) -> list[dict]:
    if observer:
        return []
    if ws_rows is None:
        rows = {
            r.key: r.payload
            for r in (await db.scalars(
                select(WorkspaceRecord).where(
                    WorkspaceRecord.project_id == project_id,
                    WorkspaceRecord.kind == "integration",
                )
            )).all()
        }
    else:
        rows = {r.key: r.payload for r in ws_rows if r.kind == "integration"}
    items = []
    for spec in CATALOG:
        available = is_available(spec, overrides)
        saved = rows.get(spec.name, {})
        items.append({
            "name": spec.name,
            "available": available,
            "enabled": bool(available and saved.get("enabled")),
            "scope": spec.scope,
            "description": spec.description,
            "action": spec.action,
            "hosted": spec.hosted,
        })
    return items


async def connections_view(
    db,
    project_id: str,
    observer: bool,
    overrides: dict[str, bool] | None = None,
    *,
    capabilities: list[dict] | None = None,
    ws_rows: list[WorkspaceRecord] | None = None,
) -> list[dict]:
    if observer:
        return []
    if ws_rows is None:
        plane_row = await db.get(WorkspaceRecord, (project_id, "plane_state", "mirror"))
    else:
        plane_row = next((r for r in ws_rows if r.kind == "plane_state" and r.key == "mirror"), None)
    plane_stale = bool(plane_row and plane_row.payload.get("stale"))
    caps = capabilities if capabilities is not None else await capabilities_view(db, project_id, observer=False, overrides=overrides)
    out = []
    for cap in caps:
        if cap["enabled"] or (cap["name"] == "Plane" and plane_row is not None):
            out.append({
                "name": cap["name"],
                "scope": cap["scope"],
                "enabled": cap["enabled"],
                "stale": plane_stale if cap["name"] == "Plane" else False,
                "hosted": bool(cap.get("hosted", False)),
            })
    return out


async def record_upload(db, project_id: str, actor_id: str, filename: str, *, ttl_days: int = 7) -> dict:
    rec_id = str(uuid4())
    expires = (datetime.now(timezone.utc) + timedelta(days=ttl_days)).date().isoformat()
    payload = {"id": rec_id, "name": filename[:120] or "recording.bin", "expires": expires}
    db.add(WorkspaceRecord(
        project_id=project_id,
        kind="recording",
        key=rec_id,
        actor_id=actor_id,
        payload=payload,
    ))
    await db.flush()
    return payload


async def recordings_view(db, project_id: str, observer: bool, *, ws_rows: list[WorkspaceRecord] | None = None) -> list[dict]:
    if observer:
        return []
    if ws_rows is not None:
        rows = sorted((r for r in ws_rows if r.kind == "recording"), key=lambda r: r.key)
        return [dict(r.payload) for r in rows]
    rows = (await db.scalars(
        select(WorkspaceRecord)
        .where(WorkspaceRecord.project_id == project_id, WorkspaceRecord.kind == "recording")
        .order_by(WorkspaceRecord.key)
    )).all()
    return [dict(r.payload) for r in rows]


async def purge_recording(db, project_id: str, recording_id: str) -> bool:
    row = await db.get(WorkspaceRecord, (project_id, "recording", recording_id))
    if row is None:
        return False
    await db.delete(row)
    await db.flush()
    return True
