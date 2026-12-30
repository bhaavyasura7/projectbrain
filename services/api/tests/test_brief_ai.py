from fastapi.testclient import TestClient
from projectbrain.model_gateway import ProviderResponse
from projectbrain.brief_ai import AnswerProvider
from test_identity import app, login, create, command, task, write_task


def test_preview_answer_and_replay(app, monkeypatch):
    calls = []
    async def complete(self, system, message, bounds):
        calls.append(message)
        return ProviderResponse({"drafts": [
            {"title": "Review the task", "source_ref": "E1", "criteria": ["Review manually"]},
            {"title": "Invented", "source_ref": "E1", "criteria": ["invented"]},
            {"title": "Foreign", "source_ref": "E2", "criteria": ["Review manually"]},
        ]}, 80, 45)

    monkeypatch.setattr(AnswerProvider, "complete", complete)
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        state = write_task(client, h, p, 1, task("PB-1")).json()
        state = command(client, h, p, "budget", 2, {"type": "budget", "policy": {
            **state["policy"], "monthly_inr": 1, "sarvamApproved": True}}).json()
        url = f"/projects/{p}/brief/answer"
        body = dict(query="What needs review?", expected_version=state["version"],
                    records=[dict(kind="task", key="PB-1", label="Task · r1")])
        def post(**changes):
            return client.post(url, json={**body, **changes}, headers=h)
        assert post(expected_version=1).status_code == 409
        assert post(query="password: test").status_code == 422
        preview = post().json()
        body.update(preview=preview["preview"], consent=True)
        assert post(query="different").status_code == 409
        assert not calls
        answer = post().json()
        assert answer["answers"] == [{"text": "Review the task", "ref": "E1", "quote": "Review manually"}]
        assert post().status_code == 409 and len(calls) == 1


def test_atomic_triage(app):
    with TestClient(app) as client:
        h = login(client, "alice")
        p = create(client, h)
        draft = write_task(client, h, p, 1, task("PB-1"))
        assert draft.status_code == 200
        blocked = write_task(client, h, p, 2, dict(draft.json()["tasks"][0], status="Blocked"))
        assert blocked.status_code == 200, blocked.text
        item = dict(task="PB-1", question="What can clear this?", revision=2)
        def submit(version, *items):
            return command(client, h, p, "triage", version, dict(type="triage", items=items))
        assert submit(3, item, item).status_code == 409
        assert submit(3, item, dict(item, task="PB-2")).status_code == 409
        r = submit(3, item)
        assert r.status_code == 200, r.text
        assert len(r.json()["notes"]) == len(r.json()["reports"]) == 1
        assert not r.json()["reports"][0]["approved"]
        assert submit(3, item).status_code == submit(4, item).status_code == 409


def test_same_line_claims_are_distinct_and_consent_is_current():
    import pytest
    from projectbrain.brief_ai import Question, evidence
    shared = dict(status="Current", subject="Demo", source="SU@1", line=1, quote="Two outcomes")
    source = dict(id="SU", revision=1, consent=True, text="Two outcomes")
    state = dict(tasks=[], artifacts=[], sources=[source], memoryClaims=[
        dict(shared, id="one", value="First"), dict(shared, id="two", value="Second")])
    body = Question(expected_version=1, query="What happened?", records=[
        dict(kind="source", key="SU@1", label="SU@1 · line 1", claim="one")])
    assert evidence(state, body)["records"] == {"E1": "Demo · First · Two outcomes"}
    source["consent"] = False
    with pytest.raises(ValueError):
        evidence(state, body)


def test_member_cannot_use_owner_or_lead_tools(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p = create(alice, ah)
        invite = dict(type="invitations", email="bob@example.test", role="Observer")
        code = command(alice, ah, p, "invitations", 1, invite).json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200
        base = f"/projects/{p}"
        version = bob.get(base).json()["version"]
        item = dict(task="PB-1", revision=1, question="Any updates?")
        assert command(bob, bh, p, "triage", version, dict(type="triage", items=[item])).status_code == 403
        assert bob.post(base + "/brief/answer", headers=bh, json=dict(
            query="What changed?", expected_version=version,
            records=[dict(kind="task", key="PB-1", label="Task · r1")])).status_code == 403
        batch = dict(version=version, documents=["a"*64], query=[1.0]+[0.0]*767)
        assert bob.post(base + "/brief/vectors", headers=bh, json=batch).status_code == 403
        assert alice.post(base + "/brief/vectors", headers=ah, json=batch).status_code == 503
        assert alice.post(base + "/brief/vectors", headers=ah, json=dict(batch, query=[0.0]*768)).status_code == 422
        assert alice.post(base + "/brief/vectors", headers=ah, json=dict(batch, version=1)).status_code == 409
