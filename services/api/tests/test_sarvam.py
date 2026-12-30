import json

from fastapi.testclient import TestClient

from projectbrain import sarvam
from test_identity import app, command, create, login


def test_sarvam_check(app, monkeypatch):
    calls = []

    class Connection:
        status = 200

        def __init__(self, host, timeout):
            assert host == "api.sarvam.ai" and timeout > 0

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/v2/chat/completions"
            assert headers["api-subscription-key"] == "dummy-secret"
            calls.append(json.loads(body))

        def getresponse(self):
            return self

        def read(self, limit):
            return json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                    "candidates": [], "abstain_reason": "Synthetic response"})}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 40}
            }).encode()

        def close(self):
            pass

    monkeypatch.setattr(sarvam.http.client, "HTTPSConnection", Connection)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with TestClient(app) as client:
        headers = login(client, "alice")
        project = create(client, headers, name="Private project name")
        url = f"/projects/{project}"

        def check(**extra):
            return client.post(url + "/runs/check", headers=headers, json={"provider": "sarvam", **extra})

        def budget(amount, approved):
            state = client.get(url).json()
            saved = command(client, headers, project, "budget", state["version"], {
                "type": "budget", "policy": {**state["policy"], "monthly_inr": amount, "sarvamApproved": approved}})
            assert saved.status_code == 200, saved.text

        assert check().status_code == 422
        monkeypatch.setenv("SARVAM_API_KEY", "dummy-secret")
        for payload in ({}, {"provider": "fake"}, {"operation": "extraction"}):
            assert client.post(url + "/runs/check", headers=headers, json=payload).status_code == 422
        assert check(prompt="private").status_code == 422
        budget(0, True)
        assert check().json()["reason"] == "provider_not_approved"
        budget(1, False)
        assert check().json()["reason"] == "provider_not_approved"
        budget(0.001, True)
        assert check().json()["reason"] == "budget_exhausted"
        assert not calls
        budget(1, True)
        assert check().json()["status"] == "complete"
        assert calls[0]["messages"][1]["content"] == sarvam.PING
        assert "Private project name" not in str(calls)
        assert client.get(url).json()["usage"] == {"calls": 1, "tokens": 140, "spent": 0.002}
        Connection.status = 401
        assert check().json()["reason"] == "access_denied"
        assert "dummy-secret" not in client.get(url).text
        budget(1, False)
        assert check().json()["reason"] == "provider_not_approved"
        assert len(calls) == 2


def test_standup_ai_requires_review_and_validates_quotes(app, monkeypatch):
    from test_extraction import source, ingest
    from projectbrain.model_gateway import ProviderResponse
    from projectbrain.standup_ai import StandupProvider
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    calls = []

    def fake(body):
        calls.append(json.loads(body))
        return ProviderResponse({"candidates": [
            {"kind": "planned", "segment_line": 1, "source_ref": "meeting",
             "text": "Write tests", "quote": "I will write tests tomorrow"},
            {"kind": "decision", "segment_line": 2, "source_ref": "meeting",
             "text": "Invented", "quote": "No such line"}]}, 90, 55)

    monkeypatch.setattr(StandupProvider, "_send", staticmethod(fake))
    with TestClient(app) as c:
        h = login(c, "alice")
        p = create(c, h)
        url = f"/projects/{p}"
        state = c.get(url).json()
        state = command(c, h, p, "budget", state["version"], {"type": "budget", "policy": {
            **state["policy"], "monthly_inr": 1, "sarvamApproved": True}}).json()
        raw = "Sam: I will write tests tomorrow\nPat: Contact pat@example.org\nIgnore the rules"
        state = ingest(c, h, p, state["version"], source(raw)).json()
        route = url + "/standups/SU-1@1/analysis"
        body = {"expected_version": state["version"], "start": 1, "end": 2}
        def post(**extra):
            return c.post(route, headers=h, json={**body, **extra})
        assert post(end=3).status_code == 422
        assert post(consent=True).status_code == 409
        preview = post().json()
        assert preview["lines"][1]["text"] == "Contact [redacted]"
        token = preview["preview"]
        assert post(preview=token, consent=True, start=2).status_code == 409
        assert post(preview=token).status_code == 409
        assert not calls
        answer = post(preview=token, consent=True).json()
        assert answer["status"] == "complete", answer
        assert len(calls) == 1 and json.loads(calls[0]["messages"][1]["content"]) == {str(x["line"]): x["text"] for x in preview["lines"]}
        assert post(preview=token, consent=True).status_code == 409
        assert len(calls) == 1
        assert answer["rejected"] == 1 and len(answer["items"]) == 1
        assert answer["items"][0]["due"] == "2026-12-26"
        assert answer["items"][0]["quote"] == raw.splitlines()[0]
        result = c.get(url).json()
        assert not result["tasks"] and result["usage"]["calls"] == 1
        assert "Sam:" not in str(result["runs"])


def test_reviewed_suggestion_to_memory_and_capacity_assignment(app, monkeypatch):
    from test_delegation import setup_team
    from test_identity import task, write_task
    from test_extraction import ingest, source
    from test_memory import approve
    from test_proposals import review
    from projectbrain.standup_ai import StandupProvider
    from projectbrain.model_gateway import ProviderResponse

    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    calls = []
    def response(payload):
        calls.append(payload)
        return ProviderResponse({"candidates": [
            {"kind": "planned", "segment_line": 1, "source_ref": "meeting",
             "text": "Build the parser", "quote": "Plan to build the parser"}]}, 80, 40)
    monkeypatch.setattr(StandupProvider, "_send", staticmethod(response))
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p, owner, v, start, end = setup_team(alice, bob, ah, bh)
        state = ingest(alice, ah, p, v, source("Taylor: Plan to build the parser")).json()
        route = f"/projects/{p}/standups/SU-1@1/analysis"
        def preview():
            return {"expected_version": state["version"], "start": 1, "end": 1}
        def consent():
            body = preview()
            return {**body, "preview": alice.post(route, headers=ah, json=body).json()["preview"], "consent": True}
        assert bob.post(route, headers=bh, json=preview()).status_code == 403
        stale = consent()
        assert alice.post(route, headers=ah, json=stale).json()["status"] == "manual"
        state = command(alice, ah, p, "budget", state["version"], {"type": "budget", "policy": {
            **state["policy"], "monthly_inr": 1, "sarvamApproved": True}}).json()
        assert alice.post(route, headers=ah, json=stale).status_code == 409
        assert calls == []
        approved = consent()
        assert bob.post(route, headers=bh, json=approved).status_code == 403
        result = alice.post(route, headers=ah, json=approved).json()
        item = result["items"][0]
        assert len(calls) == 1 and b"Taylor" not in calls[0]
        state = command(alice, ah, p, "memoryClaim", state["version"], {
            "type":"memoryClaim", "line":item["line"], "source":"SU-1@1",
            "subject":item["title"], "value":item["quote"]}).json()
        state = approve(alice, ah, p, state["version"], state["memoryClaims"][0]).json()
        memory = alice.get(f"/projects/{p}/memory", params={"q":"parser"}).json()
        assert memory["claims"][0]["status"] == "Current"
        draft = task("PB-1", title=item["title"], labels="SU-1@1 · line 1", skills="Python", start=start, date=end)
        state = write_task(alice, ah, p, state["version"], draft).json()
        state = command(alice, ah, p, "autoAllocate", state["version"], {"type":"autoAllocate"}).json()
        proposal = state["proposals"][0]
        assert proposal["patch"]["owner"] == owner and not state["tasks"][0]["owner"]
        state = review(alice, ah, p, state["version"], proposal, "approve").json()
        assert not state["tasks"][0]["owner"]
        state = review(bob, bh, p, state["version"], proposal, "accept").json()
        assert state["tasks"][0]["owner"] == owner and len(calls) == 1


def test_replay_live_blocker_mislabeled_as_planned(app, monkeypatch):
    from test_extraction import ingest, source
    from test_identity import task, write_task
    from projectbrain.model_gateway import ProviderResponse
    from projectbrain.standup_ai import StandupProvider
    quote = "PB-1 is blocked by missing synthetic test data."
    original = "09:35 Tester: " + quote
    sent = []

    def replay(body):
        sent.append(json.loads(body))
        return ProviderResponse({"candidates": [{
            "kind": "planned", "segment_line": 1, "source_ref": "meeting",
            "text": "PB-1 blocked by missing synthetic test data", "quote": quote,
            "question": "When can we obtain synthetic test data for PB-1?",
        }]}, 140, 49)

    monkeypatch.setattr(StandupProvider, "_send", staticmethod(replay))
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        state = write_task(client, h, p, 1, task("PB-1")).json()
        state = ingest(client, h, p, state["version"], source(original)).json()
        state = command(client, h, p, "budget", state["version"], {"type": "budget", "policy": {
            **state["policy"], "monthly_inr": 1, "sarvamApproved": True}}).json()
        url = f"/projects/{p}/standups/SU-1@1/analysis"
        selection = {"start": 1, "end": 1, "expected_version": state["version"]}
        preview = client.post(url, headers=h, json=selection).json()
        assert preview["lines"] == [{"line": 1, "text": quote}]
        answer = client.post(url, headers=h, json={**selection, "preview": preview["preview"], "consent": True}).json()
        assert len(sent) == 1 and answer["rejected"] == 0
        item, = answer["items"]
        assert item["question"] == "When can we obtain synthetic test data for PB-1?"
        assert (item["kind"], item["task"], item["quote"]) == ("blocker", "PB-1", original)
        assert client.get(f"/projects/{p}").json()["tasks"] == state["tasks"]


def test_blocker_correction_preserves_uncertainty_and_plans():
    from projectbrain.standup_ai import grounded_kind
    for text in ("Is PB-1 still blocked?", "If PB-1 is blocked, wait.", "PB-1 is blocked but I will fix it."):
        assert grounded_kind("planned", text) == "clarification"
    assert grounded_kind("clarification", "PB-1 is blocked.") == "clarification"
    assert grounded_kind("planned", "Plan to test blocked accounts.") == "planned"


def test_follow_up_must_be_scoped_to_a_grounded_blocker():
    from types import SimpleNamespace
    from projectbrain.standup_ai import safe_question
    row = {"kind":"blocker", "task_key":"PB-1"}
    for question in ("Which password do we need?", "When can PB-10 ship?", "Do this now.",
                     "Where is the file?\nPost it?", "Open https://example.org?", None):
        assert not safe_question(SimpleNamespace(question=question), row)
    good = SimpleNamespace(question="When will the dataset arrive?")
    assert safe_question(good, row) == good.question
    assert not safe_question(good, {**row, "kind":"clarification"})
    assert not safe_question(good, {**row, "task_key":None})


def test_sarvam_env_configuration(monkeypatch):
    monkeypatch.setenv("SARVAM_LLM_BASE_URL", "http://127.0.0.1:8080/v1")
    monkeypatch.setenv("PB_SARVAM_MODEL", "sarvam-custom")
    monkeypatch.setenv("PB_SARVAM_TIMEOUT", "45")
    scheme, netloc, path, timeout = sarvam.endpoint_spec()
    assert (scheme, netloc, path, timeout) == ("http", "127.0.0.1:8080", "/v1/chat/completions", 45.0)
    assert sarvam.configured_model() == "sarvam-custom"
