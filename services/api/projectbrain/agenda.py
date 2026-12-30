"""B07 deterministic agenda derived from the authorized project snapshot."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import re


def project_agenda(tasks: list[dict], sources: list[dict], zone: str, today: date | None = None, commitments: list[dict] | None = None) -> list[dict]:
    today = today or datetime.now(timezone.utc).astimezone(ZoneInfo(zone)).date()
    day = today.isoformat()
    latest = {}
    for source in sources:
        previous = latest.get(source["id"])
        if previous is None or source["revision"] > previous["revision"]:
            latest[source["id"]] = source
    recent = [item["text"] for item in latest.values() if item["date"] == day and item["consent"]]
    items = []
    for task in tasks:
        if task["status"] in ("Done", "Draft"):
            continue
        reasons = []
        if task["status"] == "Blocked":
            reasons.append("Blocked")
        if task["date"] and task["date"] < day:
            reasons.append("Overdue · " + task["date"])
        elif task["date"] == day:
            reasons.append("Due today")
        if task["status"] == "In progress":
            pattern = r"(?<![A-Za-z0-9_-])" + re.escape(task["id"]) + r"(?![A-Za-z0-9_-])"
            if not any(re.search(pattern, text, re.IGNORECASE) for text in recent):
                reasons.append("No task reference in today's submitted sources")
        if reasons:
            priority = 0 if task["status"] == "Blocked" else 1 if task["date"] and task["date"] <= day else 2
            items.append((priority, task["date"] or "9999-12-31", task["id"],
                          {"time": "Today", "title": task["id"] + " · " + task["title"], "detail": " · ".join(reasons)}))
    for c in commitments or []:
        if c["status"] != "Open" or not c["due"]:
            continue
        due = c["due"]
        timing = "Target passed" if due < day else "Due today" if due == day else "Upcoming"
        details = [f"Commitment · {c['ownerName']} · {timing} · {due}"]
        if c["condition"]:
            details.append(f"Condition not verified: {c['condition']}")
        items.append((1 if due <= day else 3, due, c["id"],
                      {"time": "Today" if due <= day else due, "title": c["quote"], "detail": " · ".join(details)}))
    return [item[3] for item in sorted(items, key=lambda item: item[:3])]
