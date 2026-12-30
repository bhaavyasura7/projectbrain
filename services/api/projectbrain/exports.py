"""B28 RFC 5545 calendar export and role-scoped plain-text digest."""
from __future__ import annotations

from datetime import datetime, timezone
import re

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def safe_ics_text(value: str) -> str:
    """Escape backslash, newlines, commas, and semicolons per RFC 5545."""
    text = value.replace("\\", "\\\\")
    text = re.sub(r"[\r\n]+", r"\\n", text)
    return text.replace(",", "\\,").replace(";", "\\;")


def fold_ics_line(line: str, limit: int = 75) -> str:
    """Fold an iCalendar content line at <= 75 UTF-8 octets without splitting code points."""
    out: list[str] = []
    size = 0
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if size + ch_bytes > limit:
            out.append("\r\n ")
            size = 1
        out.append(ch)
        size += ch_bytes
    return "".join(out)


def _latest_approved_milestones(artifacts: list[dict]) -> list[dict]:
    latest: dict[str, dict] = {}
    for artifact in artifacts:
        if artifact.get("kind") != "Milestone" or not artifact.get("approved"):
            continue
        key = artifact["id"]
        if key not in latest or artifact.get("revision", 0) > latest[key].get("revision", 0):
            latest[key] = artifact
    return list(latest.values())


def calendar_ics(project_snapshot: dict, *, stamp: str | None = None) -> str:
    """Render tasks, approved milestones, and open commitments as RFC 5545 VCALENDAR."""
    dtstamp = stamp or (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    project_id = project_snapshot["id"]
    items = [
        *[
            {
                "id": task["id"],
                "title": task["title"],
                "date": task.get("date") or "",
                "status": task.get("status") or "Task",
                "criteria": task.get("criteria") or task["id"],
            }
            for task in project_snapshot.get("tasks", [])
        ],
        *[
            {
                "id": f"milestone-{m['id']}",
                "title": m["title"],
                "date": m.get("due") or "",
                "status": "Milestone",
                "criteria": m["id"],
            }
            for m in _latest_approved_milestones(project_snapshot.get("artifacts", []))
        ],
        *[
            {
                "id": f"commitment-{c['id']}",
                "title": "Standup commitment",
                "date": c.get("due") or "",
                "status": c.get("status") or "Open",
                "criteria": c.get("source") or c["id"],
            }
            for c in project_snapshot.get("commitments", [])
            if c.get("status") == "Open"
        ],
    ]

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ProjectBrain//Calendar//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{safe_ics_text(project_snapshot.get('name', 'ProjectBrain'))}",
    ]
    for item in items:
        due = item["date"]
        if not DATE_RE.fullmatch(due):
            continue
        uid_part = f"{item['id']}-{project_id}"
        summary = f"{item['id']} {item['title']}"
        description = f"{item['status']} · {item['criteria']}"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{safe_ics_text(uid_part)}@projectbrain.local",
            f"DTSTAMP:{dtstamp}",
            f"DTSTART;VALUE=DATE:{due.replace('-', '')}",
            f"SUMMARY:{safe_ics_text(summary)}",
            f"DESCRIPTION:{safe_ics_text(description)}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_ics_line(line) for line in lines) + "\r\n"


def digest_text(project_snapshot: dict, *, observer: bool) -> str:
    """Render a concise role-scoped digest; observers see approved reports only."""
    name = project_snapshot.get("name", "Project")
    zone = project_snapshot.get("zone", "UTC")
    reports = [r for r in project_snapshot.get("reports", []) if r.get("approved")]
    if observer:
        lines = [f"ProjectBrain Digest · {name} ({zone})", "Visibility: Approved observer summary"]
        if not reports:
            lines.append("Approved report: none published yet.")
            return "\n".join(lines) + "\n"
        latest = reports[-1]
        lines.extend(["", f"Latest approved report ({latest.get('at', 'unknown')}):", latest.get("text", "").strip()])
        return "\n".join(lines) + "\n"

    lines = [f"ProjectBrain Digest · {name} ({zone}) · revision {project_snapshot.get('version', 1)}"]
    current = (project_snapshot.get("currentReport") or "").strip()
    if current:
        lines.extend(["", "Status summary:", current])

    milestones = _latest_approved_milestones(project_snapshot.get("artifacts", []))
    if milestones:
        lines.extend(["", "Approved milestones:"])
        for m in sorted(milestones, key=lambda x: (x.get("due") or "9999-12-31", x["id"])):
            lines.append(f"- {m['id']} · {m['title']} · due {m.get('due') or 'unscheduled'}")

    open_commitments = [c for c in project_snapshot.get("commitments", []) if c.get("status") == "Open"]
    if open_commitments:
        lines.extend(["", "Open commitments (source references only):"])
        for c in sorted(open_commitments, key=lambda x: (x.get("due") or "9999-12-31", x["id"])):
            lines.append(f"- {c['id']} · source {c.get('source', 'unknown')} · due {c.get('due') or 'unknown'}")

    if reports:
        latest = reports[-1]
        lines.extend(["", f"Latest approved snapshot ({latest.get('at', 'unknown')}):", latest.get("text", "").strip()])
    return "\n".join(lines) + "\n"
