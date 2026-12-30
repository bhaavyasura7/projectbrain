from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from projectbrain.agenda import project_agenda
from test_identity import app, create, login, task, write_task


def test_agenda_is_deterministic_and_uses_latest_source_versions():
    tasks = [task("PB-1", status="In progress"), task("PB-2", status="Blocked", date="2026-12-24"),
             task("PB-3", status="Done", date="2026-12-24"), task("PB-4", status="Backlog", date="2026-12-25")]
    sources = [
        {"id": "S", "revision": 1, "date": "2026-12-25", "text": "PB-1 update", "consent": True},
        {"id": "S", "revision": 2, "date": "2026-12-25", "text": "PB-10 update", "consent": True},
    ]
    result = project_agenda(tasks, sources, "Asia/Kolkata", date(2026, 12, 25))
    assert len(result) == 3
    assert result[0]["title"].startswith("PB-2") and "Overdue" in result[0]["detail"]
    assert result[1]["title"].startswith("PB-4") and "Due today" in result[1]["detail"]
    assert result[2]["title"].startswith("PB-1") and "No task reference" in result[2]["detail"]


def test_approved_manual_date_change_reflects_in_snapshot_and_agenda(app):
    with TestClient(app) as client:
        headers = login(client, "alice")
        project = create(client, headers)
        first = write_task(client, headers, project, 1, task("PB-1"))
        assert first.status_code == 200
        current = first.json()["tasks"][0]
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
        changed = write_task(client, headers, project, 2, {**current, "date": today, "status": "Backlog"})
        assert changed.status_code == 200
        snap = client.get(f"/projects/{project}").json()
        assert snap["tasks"][0]["date"] == today
        assert len(snap["agenda"]) == 1 and "Due today" in snap["agenda"][0]["detail"]
        assert snap["history"][0]["date"] == ""
