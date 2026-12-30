from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from projectbrain.adapters import recall
from test_identity import app, login, create, command
from test_integrations import _enable


class Fixture(recall.Recall):
    def __init__(self, project):
        super().__init__("unused", "us-east-1", project)
        self.calls = []
        self.bot = {"id": str(uuid4()), "status_changes": [{"code": "in_waiting_room"}]}
        self.timeout = False

    def request(self, method, path, body=None, *, download=None):
        self.calls.append((method, path))
        if download:
            return [{"participant": {"name": "Maya"}, "words": [
                {"start_timestamp": {"relative": 0}, "text": "PB-7 is blocked.",
                 "end_timestamp": {"relative": 4}}]}]
        if method == "POST" and not path:
            assert body["recording_config"]["video_mixed_mp4"] is None
            assert body["recording_config"]["transcript"]["provider"] == {"meeting_captions": {}}
            self.bot["metadata"] = body["metadata"]
            if self.timeout:
                raise TimeoutError
        if path.startswith("?metadata__"):
            return {"results": [self.bot]}
        return self.bot


def provision(client, headers, monkeypatch, app):
    monkeypatch.setenv("PB_ENABLE_BOT", "1")
    monkeypatch.setenv("PB_ENABLE_GITHUB", "1")
    project = create(client, headers)
    base = "/projects/" + project
    for name in ("GitHub App", "Meeting bot"):
        snap = client.get(base).json()
        scope = next(c["scope"] for c in snap["capabilities"] if c["name"] == name)
        assert _enable(client, headers, project, snap["version"], name, scope).status_code == 200
    provider = app.state.recall = Fixture(project)
    return base + "/meeting-sessions", provider


def join():
    return dict(action="join", session=str(uuid4()), url="https://meet.google.com/abc-defg-hij?private=secret",
                consent=True, approve_cost=True)


def test_join_import_cleanup_and_permissions(app, monkeypatch):
    with TestClient(app) as client, TestClient(app) as other:
        headers = login(client, "alice")
        path, provider = provision(client, headers, monkeypatch, app)
        body = join()
        def send(**changes):
            return client.post(path, headers=headers, json={**body, **changes})
        assert other.post(path, headers=login(other, "bob"), json=body).status_code == 404
        assert client.post(path, json=body).status_code == 403
        assert send(consent=False).status_code == send(approve_cost=False).status_code == 403
        assert send(url="https://meet.google.com.example.org/abc-defg-hij").status_code == 422
        assert not provider.calls
        assert send().json()["state"] == "waiting"
        assert send().json()["state"] == "waiting"
        assert send(session=str(uuid4())).status_code == 409
        assert provider.calls == [("POST", "")]
        result = send(action="list")
        assert "secret" not in result.text and provider.bot["id"] not in result.text
        assert send(action="import").status_code == 409
        provider.bot["status_changes"].append({"code": "in_call_recording"})
        assert send(action="status").json()["state"] == "capturing"
        assert send(action="delete").status_code == 409
        assert send(action="leave").json()["state"] == "leaving"
        assert provider.calls[-1][1].endswith("/leave_call/")
        provider.bot["status_changes"].append({"code": "done"})
        provider.bot["recordings"] = [{"media_shortcuts": {"transcript": {"data": {"download_url": "fixture"}}}}]
        result = send(action="import").json()
        assert result["segments"] == [{"speaker": "Maya", "text": "PB-7 is blocked.",
                                      "start": "00:00:00", "end": "00:00:04"}]
        assert client.get(path.rsplit("/", 1)[0]).json()["sources"] == []
        assert send(action="delete", consent=False).status_code == 409
        assert send(action="delete").json()["state"] == "deleted"
        assert provider.calls[-1][1].endswith("/delete_media/")
        assert send(action="list").json()["sessions"] == []


def test_ambiguous_join_disconnected_cleanup(app, monkeypatch):
    with TestClient(app) as client:
        h = login(client, "alice")
        path, provider = provision(client, h, monkeypatch, app)
        provider.timeout = True
        body = join()
        for _ in range(2):
            assert client.post(path, json=body, headers=h).json()["state"] == "unconfirmed"
        assert provider.calls == [("POST", "")]
        monkeypatch.setenv("PB_ENABLE_BOT", "0")
        assert client.post(path, json=join(), headers=h).status_code == 403
        body["action"] = "leave"
        assert client.post(path, json=body, headers=h).json()["state"] == "leaving"
        assert provider.calls[1][1].startswith("?metadata__pb_session=")


def test_provider_request_privacy(monkeypatch):
    calls = []
    class Connection:
        status = 200
        def __init__(self, host, timeout):
            self.host = host
        def request(self, method, path, body, headers):
            calls.append((self.host, headers))
        def getresponse(self):
            return self
        def read(self, size):
            return b"{}"
        def close(self):
            pass
    monkeypatch.setattr(recall.http.client, "HTTPSConnection", Connection)
    provider = recall.Recall("unit", "us-east-1", "p")
    provider.request("GET", "")
    provider.request("GET", "", download="https://data.s3.amazonaws.com/object?signature=x")
    assert calls[0][1]["Authorization"] == "Token unit" and calls[1][1] == {}
    for url in ["http://data.s3.amazonaws.com/path", "https://example.org/path", "https://localhost/"]:
        with pytest.raises(ValueError):
            provider.request("GET", "", download=url)
    assert len(calls) == 2


@pytest.mark.parametrize("url", ["https://teams.microsoft.com/l/meetup-join/19%3Aabc/0?context=x",
                                  "https://us02web.zoom.us/j/123456789?pwd=test",
                                  "https://meet.google.com/abc-defg-hij"])
def test_direct_meeting_urls(url):
    assert recall.meeting_host(url) in url


def test_project_allowlist_pause_and_owner_boundary(app, monkeypatch):
    with TestClient(app) as alice, TestClient(app) as bob:
        h = login(alice, "alice")
        path, provider = provision(alice, h, monkeypatch, app)
        project = provider.project
        base = path.rsplit("/", 1)[0]
        provider.project = "other"
        assert alice.post(path, headers=h, json=join()).status_code == 409
        provider.project = project
        version = alice.get(base).json()["version"]
        invited = command(alice, h, project, "invitations", version, {
            "type": "invitations", "role": "Lead", "email": "bob@example.test"})
        code = invited.json()["access"][0]["code"]
        bh = login(bob, "bob")
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        assert bob.post(path, headers=bh, json=join()).status_code == 403
        assert bob.post(path, headers=bh, json={"action": "list"}).status_code == 403
        snap = alice.get(base).json()
        paused = command(alice, h, project, "budget", snap["version"], {
            "type": "budget", "policy": {**snap["policy"], "paused": True}})
        assert paused.status_code == 200
        assert alice.post(path, headers=h, json=join()).status_code == 409
        assert not provider.calls


def test_declined_request_does_not_block_future_joins(app, monkeypatch):
    with TestClient(app) as client:
        headers = login(client, "alice")
        path, provider = provision(client, headers, monkeypatch, app)
        def rejected(*args):
            raise recall.Rejected("No credit")
        monkeypatch.setattr(provider, "join", rejected)
        body = join()
        assert client.post(path, headers=headers, json=body).json()["state"] == "failed"
        assert client.post(path, headers=headers, json=join()).status_code == 200
        assert client.post(path, headers=headers, json={**body, "action": "delete"}).json()["state"] == "deleted"


def finish_call(provider):
    provider.bot["status_changes"].append({"code": "done"})
    provider.bot["recordings"] = [{"media_shortcuts": {"transcript": {"data": {"download_url": "fixture"}}}}]


def test_background_delivery_extracts_once_without_browser(app, monkeypatch):
    from projectbrain.meeting_delivery import poll_meetings
    from test_extraction import drain
    with TestClient(app) as client:
        headers = login(client, "alice")
        path, provider = provision(client, headers, monkeypatch, app)
        cmd = {**join(), "auto_review": True}
        assert client.post(path, json=cmd, headers=headers).json()["delivery"] == "pending"
        finish_call(provider)
        for _ in range(2):
            client.portal.call(poll_meetings, app.state.sessions, provider)
        result = client.post(path, json={"action": "list"}, headers=headers).json()
        row, = result["sessions"]
        assert row["delivery"] == "saved" and "segments" not in row
        assert client.post(path, json={"action":"import", "session":cmd["session"]}, headers=headers).status_code == 409
        drain(app)
        data = client.get(path.rsplit("/",1)[0]).json()
        source, = data["sources"]
        assert row["source"] == source["id"] + "@1"
        assert source["text"] == "00:00:00 – 00:00:04 Maya: PB-7 is blocked."
        assert len(data["extractions"]) == 1
        assert not data["tasks"]
        assert provider.calls.count(("POST", "")) == 1


@pytest.mark.parametrize("mode", ["manual", "cancel", "disconnect"])
def test_no_delivery_without_continuing_consent(app, monkeypatch, mode):
    from projectbrain.meeting_delivery import poll_meetings
    with TestClient(app) as client:
        h = login(client, "alice")
        path, provider = provision(client, h, monkeypatch, app)
        cmd = {**join(), "auto_review": mode != "manual"}
        assert client.post(path, json=cmd, headers=h).status_code == 200
        finish_call(provider)
        if mode == "cancel":
            assert client.post(path, json={"action":"cancel_delivery", "session":cmd["session"]}, headers=h).status_code == 200
        if mode == "disconnect":
            monkeypatch.setenv("PB_ENABLE_BOT", "0")
        client.portal.call(poll_meetings, app.state.sessions, provider)
        assert provider.calls == [("POST", "")]
        assert not client.get(path.rsplit("/",1)[0]).json()["sources"]


def test_consent_withdrawn_during_download_discards_result(app, monkeypatch):
    import threading
    from projectbrain.meeting_delivery import poll_meetings

    with TestClient(app) as client:
        headers = login(client, "alice")
        path, provider = provision(client, headers, monkeypatch, app)
        cmd = {**join(), "auto_review": True}
        client.post(path, json=cmd, headers=headers).raise_for_status()
        finish_call(provider)
        entered, resume = threading.Event(), threading.Event()
        original = provider.transcript

        def delayed(bot):
            entered.set()
            assert resume.wait(5)
            return original(bot)

        monkeypatch.setattr(provider, "transcript", delayed)
        future = client.portal.start_task_soon(poll_meetings, app.state.sessions, provider)
        try:
            assert entered.wait(5)
            cancel = {"action": "cancel_delivery", "session": cmd["session"]}
            assert client.post(path, json=cancel, headers=headers).json()["delivery"] == "manual"
        finally:
            resume.set()
        future.result(timeout=5)
        assert not client.get(path.rsplit("/", 1)[0]).json()["sources"]
