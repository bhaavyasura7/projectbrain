"""B33 Read-only stdio MCP server for scoped ProjectBrain project access.

Zero write tools are exposed; every read enforces authenticated project
membership and Observer role redaction via existing ProjectBrain domain helpers.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
from typing import Any

_parents = Path(__file__).resolve().parents
_candidates = ([_parents[2] / "services" / "api"] if len(_parents) > 2 else []) + [Path("/app"), Path.cwd()]
for _base in _candidates:
    if (_base / "projectbrain").is_dir() and str(_base) not in sys.path:
        sys.path.insert(0, str(_base))

from sqlalchemy import select  # noqa: E402

from projectbrain.exports import calendar_ics, digest_text  # noqa: E402
from projectbrain.memory import claims as memory_claims  # noqa: E402
from projectbrain.models import Membership, Project, User  # noqa: E402
from projectbrain.sources import list_sources  # noqa: E402


TOOLS = [
    {
        "name": "list_projects",
        "description": "List active ProjectBrain projects authorized for the current user.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_project_digest",
        "description": "Return the role-scoped plain-text digest (Observer redacted to approved reports).",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_calendar_ics",
        "description": "Return RFC 5545 calendar export for non-Observer project contributors.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_project_memory",
        "description": "Search approved/contested/historical project memory claims (contributor access required).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": ["project_id", "query"],
            "additionalProperties": False,
        },
    },
]


class ReadOnlyMCPServer:
    """Deterministic JSON-RPC 2.0 MCP handler bound to one authenticated local user."""

    def __init__(self, sessions, user_id: str):
        self.sessions = sessions
        self.user_id = user_id

    async def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "projectbrain-readonly-mcp", "version": "0.1.0"},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
        if method == "tools/call":
            params = message.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                text = await self._call_tool(name, args)
                return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": text}]}}
            except PermissionError as exc:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32003, "message": str(exc)}}
            except Exception as exc:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}

    async def _call_tool(self, name: str, args: dict[str, Any]) -> str:
        from projectbrain.routes import snapshot

        async with self.sessions() as db:
            user = await db.get(User, self.user_id)
            if not user or not user.active:
                raise PermissionError("Unauthorized user")

            if name == "list_projects":
                rows = (await db.scalars(
                    select(Project).join(Membership).where(Membership.user_id == user.id, Membership.active.is_(True))
                )).all()
                return json.dumps([{"id": p.id, "name": p.name, "zone": p.zone} for p in rows], indent=2)

            project_id = str(args.get("project_id", ""))
            member = await db.get(Membership, (project_id, user.id))
            project = await db.get(Project, project_id)
            if not project or not member or not member.active:
                raise PermissionError("Project unavailable")

            observer = member.role == "Observer"
            snap = await snapshot(db, project, user)
            if name == "get_project_digest":
                return digest_text(snap, observer=observer)
            if observer:
                raise PermissionError("Contributor role required")
            if name == "get_calendar_ics":
                return calendar_ics(snap)
            if name == "search_project_memory":
                query = str(args.get("query", "")).strip().casefold()
                sources = await list_sources(db, project_id)
                found = await memory_claims(db, project_id, sources)
                filtered = [
                    c for c in found
                    if not query or query in c["subject"].casefold() or query in c["value"].casefold() or query in c["quote"].casefold()
                ]
                return json.dumps({"status": "known" if filtered else "unknown", "claims": filtered}, indent=2)
            raise ValueError(f"Unknown or forbidden write tool: {name}")


async def serve_stdio(sessions, user_id: str) -> None:
    server = ReadOnlyMCPServer(sessions, user_id)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        reply = await server.handle(json.loads(line))
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    import os
    from projectbrain.config import Settings
    from projectbrain.db import database

    if os.environ.get("PB_ENABLE_MCP") != "1":
        raise SystemExit("Set PB_ENABLE_MCP=1 before starting the read-only MCP server.")
    uid = os.environ.get("PB_MCP_USER_ID", "").strip()
    if not uid:
        raise SystemExit("Set PB_MCP_USER_ID to an authorized active user UUID.")
    engine, sessions = database(Settings.from_env().database_url)
    try:
        asyncio.run(serve_stdio(sessions, uid))
    finally:
        asyncio.run(engine.dispose())
