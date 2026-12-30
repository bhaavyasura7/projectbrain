"""Synthetic development tests only. Adapters never perform network I/O."""
import json
import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from projectbrain.db import Base, database
from projectbrain.model_config import ModelConfig, load_model_config
from projectbrain.model_gateway import (
    GatewayDenied, ModelGateway, ModelRequest,
    ProviderFailure, ProviderResponse, TokenBounds,
)
from projectbrain.model_policy import default_policy, usage_dto
from projectbrain.models import Membership, ModelAttempt, ModelCache, ModelRun, Project, User
from test_identity import app, command, create, login


def accounting_config():
    return ModelConfig.model_validate({
        "providers": {"test": {"kind": "local"}},
        "llm": {"candidates": [{"id": "accounting-test", "provider": "test", "inr_in": 0, "inr_out": 0}],
                "extraction": {"primary": "accounting-test"}, "planning": {"primary": "accounting-test"}},
        "limits": {"monthly_inr": 0, "max_retries": 1, "timeout_seconds": 5},
    })


def test_runtime_rejects_simulated_provider(tmp_path):
    import yaml
    path = tmp_path / "unsupported.yaml"
    data = accounting_config().model_dump(mode="json")
    data["providers"]["test"]["kind"] = "fake"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="local"):
        load_model_config(path)


async def approve_test_provider(app, project):
    from projectbrain.model_policy import get_policy
    async with app.state.sessions.begin() as db:
        policy = await get_policy(db, project, create=True)
        policy.approved_providers = ["test"]


class FakeProvider:
    kind: str = "local"

    def bounds(self, request, model):
        # Byte count is a deterministic simulated measure, not actual LLM tokenization.
        return TokenBounds(len(request.canonical().encode("utf-8")), request.max_output_tokens)

    async def generate(self, request, model, bounds):
        output = ({"candidates": [], "abstain_reason": "Fake provider: manual review"}
                  if request.operation == "extraction" else
                  {"drafts": [], "abstain_reason": "Fake provider: manual review"})
        # Simulated token accounting, explicitly no model inference.
        count = len(json.dumps(output, separators=(",", ":")).encode())
        if count > bounds.output_tokens:
            raise ProviderFailure("invalid")
        return ProviderResponse(output, bounds.input_tokens, count)


def config(*, kind="local", paid=False, fallback=True, timeout=0.03, real=False):
    price = 100 if paid else 0
    return ModelConfig.model_validate({
        "providers": {"primary": {"kind": kind, "approved_for_real_data": real},
                      "fallback": {"kind": kind, "approved_for_real_data": False}},
        "llm": {"candidates": [{"id": "primary-fixture", "provider": "primary", "inr_in": price, "inr_out": price},
                               {"id": "fallback-fixture", "provider": "fallback", "inr_in": price, "inr_out": price}],
                "extraction": {"primary": "primary-fixture", "fallbacks": ["fallback-fixture"] if fallback else []},
                "planning": {"primary": "primary-fixture", "fallbacks": ["fallback-fixture"] if fallback else []}},
        "limits": {"monthly_inr": 1 if paid else 0, "max_retries": 1, "timeout_seconds": timeout},
    })


class StubProvider:
    def __init__(self, *effects, kind="local"):
        self.kind = kind
        self.effects = list(effects)
        self.calls = 0
        self.preflights = 0

    def bounds(self, request, model):
        self.preflights += 1
        return TokenBounds(20, 10)

    async def generate(self, request, model, bounds):
        self.calls += 1
        effect = self.effects.pop(0) if self.effects else "success"
        if effect == "sleep":
            await asyncio.sleep(0.2)
        if effect == "invalid":
            return ProviderResponse({"arbitrary_update": "not allowed"}, 12, 3)
        if effect == "overrun":
            return ProviderResponse({"candidates": []}, 21, 10)
        if effect in ("rate_limit", "no_credit", "unavailable", "retired"):
            raise ProviderFailure(effect)
        return ProviderResponse({"candidates": [], "abstain_reason": "fixture"}, 12, 5)


def request(**kw):
    return ModelRequest("extraction", "fixture-v1", {"source": "Synthetic fixture"}, synthetic=True,
                        max_output_tokens=10, use_cache=False, **kw)


async def setup(tmp_path, **policy_fields):
    engine, sessions = database(f"sqlite+aiosqlite:///{tmp_path / 'model.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    project_id, user_id, other_id = [str(uuid4()) for _ in range(3)]
    async with sessions.begin() as db:
        db.add_all([User(id=user_id, email="owner@example.test", name="Owner", password_hash="unused"),
                    User(id=other_id, email="other@example.test", name="Other", password_hash="unused"),
                    Project(id=project_id, name="Synthetic", zone="Asia/Kolkata", version=1)])
        await db.flush()
        db.add(Membership(project_id=project_id, user_id=user_id, role="Owner", active=True, revision=1))
        await db.flush()
        policy = default_policy(project_id)
        policy.approved_providers = ["primary", "fallback"]
        for key, value in policy_fields.items():
            setattr(policy, key, value)
        db.add(policy)
    return engine, sessions, project_id, user_id, other_id


async def attempts(sessions, project_id, run_id):
    async with sessions() as db:
        return (await db.scalars(select(ModelAttempt).where(ModelAttempt.project_id == project_id,
                        ModelAttempt.run_id == run_id).order_by(ModelAttempt.number))).all()


@pytest.mark.parametrize("failure", ["sleep", "rate_limit"])
def test_t23_timeout_or_rate_limit_fallback_and_accounting(tmp_path, failure):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path)
        try:
            a, b = StubProvider(failure), StubProvider()
            result = await ModelGateway(sessions, config(), {"primary": a, "fallback": b}).run(p, actor, request())
            assert result.status == "complete" and result.model == "fallback-fixture"
            rows = await attempts(sessions, p, result.run_id)
            assert [r.outcome for r in rows] == ["timeout" if failure == "sleep" else "rate_limit", "complete"]
            assert rows[0].input_tokens is None and rows[0].accounted_tokens == 30
            assert rows[1].accounted_tokens == 17
            assert a.calls == b.calls == 1
            async with sessions() as db:
                assert (await usage_dto(db, await db.get(Project, p))) == {"calls": 2, "tokens": 47, "spent": 0.0}
                row = await db.get(ModelRun, (p, result.run_id))
                assert row.chosen_model == "fallback-fixture" and row.status == "complete"
        finally:
            await engine.dispose()
    asyncio.run(scenario())


@pytest.mark.parametrize("case", ["zero", "no_credit", "monthly", "approval"])
def test_t24_no_paid_call_or_retry(tmp_path, case):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path,
            paid_approved=case != "approval", approved_providers=["primary", "fallback"],
            monthly_micros={"zero": 0, "monthly": 1}.get(case, 1_000_000))
        try:
            a, b = StubProvider("no_credit", kind="hosted"), StubProvider(kind="hosted")
            result = await ModelGateway(sessions, config(kind="hosted", paid=True),
                                        {"primary": a, "fallback": b}).run(p, actor, request())
            assert result.status == "manual" and b.calls == 0
            assert a.calls == (1 if case == "no_credit" else 0)
            assert len(await attempts(sessions, p, result.run_id)) == a.calls
            if case == "no_credit":
                assert result.reason == "no_credit"
                assert (await attempts(sessions, p, result.run_id))[0].accounted_micros == 3000
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_paid_stub_actual_cost_and_cap(tmp_path):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path, paid_approved=True,
                                                     approved_providers=["primary"], monthly_micros=4000)
        try:
            a = StubProvider(kind="hosted")
            gateway = ModelGateway(sessions, config(kind="hosted", paid=True, fallback=False), {"primary": a})
            first = await gateway.run(p, actor, request())
            assert first.status == "complete"
            rows = await attempts(sessions, p, first.run_id)
            assert rows[0].accounted_micros == 1700
            second = await gateway.run(p, actor, request())
            assert second.status == "manual" and second.reason == "budget_exhausted"
            assert a.calls == 1
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_t25_unapproved_fallback_real_data_not_sent(tmp_path):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path)
        try:
            a, b = StubProvider("rate_limit"), StubProvider(kind="hosted")
            cfg = config(real=True)
            cfg.providers["fallback"].kind = "hosted"
            async def authorize(db, project, req):
                return True
            gateway = ModelGateway(sessions, cfg, {"primary": a, "fallback": b}, authorize=authorize)
            result = await gateway.run(p, actor, ModelRequest("extraction", "fixture-v1", {"source": "private"},
                                                              synthetic=False, max_output_tokens=10))
            assert result.status == "manual" and result.reason == "real_data_not_approved"
            assert a.calls == 1 and b.calls == b.preflights == 0
        finally:
            await engine.dispose()
    asyncio.run(scenario())


@pytest.mark.parametrize("overrun", [False, True])
def test_schema_retry_and_usage_overrun(tmp_path, overrun):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path)
        try:
            a, b = StubProvider("overrun" if overrun else "invalid"), StubProvider()
            result = await ModelGateway(sessions, config(), {"primary": a, "fallback": b}).run(p, actor, request())
            assert result.status == ("manual" if overrun else "complete")
            rows = await attempts(sessions, p, result.run_id)
            assert [r.outcome for r in rows] == (["usage_overrun"] if overrun else ["invalid", "complete"])
            assert b.calls == 0
        finally:
            await engine.dispose()
    asyncio.run(scenario())


@pytest.mark.parametrize("fields", [{"daily_calls": 0}, {"daily_tokens": 29}, {"run_tokens": 29}, {"run_calls": 0}, {"paused": True}])
def test_budget_and_kill_switch(tmp_path, fields):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path, **fields)
        try:
            a = StubProvider()
            result = await ModelGateway(sessions, config(fallback=False), {"primary": a}).run(p, actor, request())
            assert result.status == "manual" and a.calls == 0
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_concurrent_reservations_cannot_overspend(tmp_path):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path, daily_calls=1)
        try:
            a = StubProvider("sleep")
            gateway = ModelGateway(sessions, config(fallback=False, timeout=1), {"primary": a})
            results = await asyncio.gather(gateway.run(p, actor, request()), gateway.run(p, actor, request()))
            assert sorted(r.status for r in results) == ["complete", "manual"]
            assert a.calls == 1
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_synthetic_cache_and_project_authorization(tmp_path):
    async def scenario():
        engine, sessions, p, actor, other = await setup(tmp_path)
        try:
            a = StubProvider()
            gateway = ModelGateway(sessions, config(fallback=False), {"primary": a})
            r = ModelRequest("extraction", "fixture-v1", {"source": "Synthetic fixture"}, synthetic=True, max_output_tokens=10)
            assert (await gateway.run(p, actor, r)).status == "complete"
            assert (await gateway.run(p, actor, r)).status == "cached"
            assert a.calls == 1
            with pytest.raises(GatewayDenied):
                await gateway.run(p, other, r)
            async with sessions.begin() as db:
                p2 = str(uuid4())
                db.add(Project(id=p2, name="Other", zone="Asia/Kolkata", version=1))
                await db.flush()
                db.add(Membership(project_id=p2, user_id=other, role="Owner", active=True, revision=1))
            denied = await gateway.run(p2, other, r)
            assert denied.status == "manual" and denied.reason == "provider_not_approved"
            assert a.calls == 1
            async with sessions.begin() as db:
                from projectbrain.model_policy import get_policy
                policy = await get_policy(db, p2, create=True)
                policy.approved_providers = ["primary"]
            assert (await gateway.run(p2, other, r)).status == "complete"
            assert a.calls == 2
            # Prompt version participates in cache identity.
            assert (await gateway.run(p, actor, ModelRequest("extraction", "fixture-v2", r.data,
                                                            synthetic=True, max_output_tokens=10))).status == "complete"
            assert a.calls == 3
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_eval_disables_fallback_and_cache(tmp_path):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path)
        try:
            a, b = StubProvider("rate_limit"), StubProvider()
            gateway = ModelGateway(sessions, config(), {"primary": a, "fallback": b})
            r = ModelRequest("extraction", "eval-fixture", {}, synthetic=True, evaluation=True, max_output_tokens=10)
            assert (await gateway.run(p, actor, r)).status == "manual"
            assert b.calls == 0
            assert (await gateway.run(p, actor, r)).status == "complete"
            async with sessions() as db:
                assert not (await db.scalars(select(ModelCache))).all()
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_config_and_api_budget_run_log(app, monkeypatch):
    cfg = accounting_config()
    assert cfg.limits.monthly_inr == Decimal(0)
    # Inject a no-network gateway only inside this accounting test.
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    app.state.sarvam_gateway = ModelGateway(app.state.sessions, cfg, {"test": FakeProvider()})
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p = create(alice, ah)
        alice.portal.call(approve_test_provider, app, p)
        s = alice.get(f"/projects/{p}").json()
        assert s["usage"] == {"spent": 0.0, "calls": 0, "tokens": 0}
        route = f"/projects/{p}/runs/check"
        assert bob.post(route, headers=bh, json={"provider": "sarvam"}).status_code == 404
        assert alice.post(route, headers=ah, json={"provider": "sarvam", "operation": "extraction", "prompt": "untrusted"}).status_code == 422
        response = alice.post(route, headers=ah, json={"provider": "sarvam", "operation": "extraction"})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "complete", response.text
        detail = f"/projects/{p}/model-runs/{response.json()['run_id']}"
        assert alice.get(detail).json()["attempts"][0]["outcome"] == "complete"
        assert bob.get(detail).status_code == 404
        s = alice.get(f"/projects/{p}").json()
        assert s["usage"]["calls"] == 1 and s["usage"]["spent"] == 0
        assert len(s["runs"]) == 1 and s["runs"][0]["model"] == cfg.llm.extraction.primary
        budget = {"type": "budget", "policy": {**s["policy"], "paused": True}}
        assert command(bob, bh, p, "budget", s["version"], budget).status_code == 404
        saved = command(alice, ah, p, "budget", s["version"], budget)
        assert saved.status_code == 200 and saved.json()["policy"]["paused"], saved.text
        blocked = command(alice, ah, p, "autoAllocate", saved.json()["version"], {"type":"autoAllocate"})
        assert blocked.status_code == 409 and "Automation paused" in blocked.text
        paused = alice.post(route, headers=ah, json={"provider": "sarvam"})
        assert paused.status_code == 200 and paused.json()["reason"] == "paused", paused.text
        after = alice.get(f"/projects/{p}").json()
        assert after["usage"]["calls"] == 1 and len(after["runs"]) == 2


def test_cancelled_attempt_remains_reserved(tmp_path):
    async def scenario():
        engine, sessions, p, actor, _ = await setup(tmp_path, daily_calls=1)
        started = asyncio.Event()

        class Interrupted(StubProvider):
            async def generate(self, request, model, bounds):
                self.calls += 1
                started.set()
                await asyncio.Event().wait()

        try:
            a = Interrupted()
            gateway = ModelGateway(sessions, config(fallback=False, timeout=1), {"primary": a})
            job = asyncio.create_task(gateway.run(p, actor, request()))
            await asyncio.wait_for(started.wait(), timeout=1)
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
            async with sessions() as db:
                row = (await db.scalars(select(ModelAttempt).where(ModelAttempt.project_id == p))).one()
                assert row.outcome == "reserved" and row.accounted_tokens == 30
                assert (await db.get(ModelRun, (p, row.run_id))).status == "running"
            result = await gateway.run(p, actor, request())
            assert result.status == "manual" and result.reason == "budget_exhausted" and a.calls == 1
        finally:
            await engine.dispose()
    asyncio.run(scenario())


def test_model_configuration_rejects_unrecognized_route_and_provider():
    from pydantic import ValidationError
    raw = config().model_dump()
    raw["llm"]["extraction"]["primary"] = "not-configured"
    with pytest.raises(ValidationError):
        ModelConfig.model_validate(raw)
    raw = config().model_dump()
    raw["llm"]["candidates"][0]["provider"] = "missing"
    with pytest.raises(ValidationError):
        ModelConfig.model_validate(raw)


def test_b21_interrupted_run_reconciliation_preserves_conservative_reserve(tmp_path):
    from datetime import timedelta
    from fastapi.testclient import TestClient
    from projectbrain.config import Settings
    from projectbrain.db import Base
    from projectbrain.main import create_app
    from projectbrain.accounts import add_user
    from projectbrain.model_gateway import reconcile_runs
    from test_identity import ORIGIN, create, login

    app = create_app(Settings(f"sqlite+aiosqlite:///{tmp_path / 'reconcile.db'}", False, ORIGIN))

    async def init_db():
        async with app.state.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with app.state.sessions.begin() as db:
            await add_user(db, "alice@example.test", "alice", "synthetic-test-password")
            await add_user(db, "bob@example.test", "bob", "synthetic-test-password")

    asyncio.run(init_db())
    with TestClient(app) as alice, TestClient(app) as bob:
        ah, bh = login(alice, "alice"), login(bob, "bob")
        p = create(alice, ah)
        inv = alice.post(
            f"/projects/{p}/invitations",
            json={"expected_version": 1, "command": {"type": "invitations", "role": "Lead", "email": "bob@example.test"}},
            headers=ah,
        )
        code = inv.json()["access"][0]["code"]
        assert bob.post(f"/auth/invitations/{code}", json={"accept": True}, headers=bh).status_code == 200

        actor_id = alice.get(f"/projects/{p}").json()["me"]

        async def seed_interrupted():
            async with app.state.sessions.begin() as db:
                db.add(ModelRun(
                    project_id=p, id="stale-run", actor_id=actor_id,
                    operation="extraction", prompt_version="v1",
                    at="2026-12-26T00:00:00+00:00", status="running",
                    detail="Awaiting model", chosen_model="stub-model", elapsed_ms=0,
                ))
                await db.flush()
                db.add(ModelAttempt(
                    project_id=p, run_id="stale-run", number=1,
                    model="stub-model", provider="fake", day="2026-12-26", month="2026-12",
                    outcome="reserved", reserved_input=10, reserved_output=20,
                    reserved_micros=500, input_rate="0", output_rate="0",
                    accounted_tokens=30, accounted_micros=500, elapsed_ms=0,
                ))

        alice.portal.call(seed_interrupted)
        # Non-owner Lead cannot reconcile
        assert bob.post(f"/projects/{p}/runs/reconcile", json={"max_age_seconds": 60}, headers=bh).status_code == 403
        # Fresh threshold leaves stale-run untouched if negative/future impossible; normal 60s settles it
        res = alice.post(f"/projects/{p}/runs/reconcile", json={"max_age_seconds": 60}, headers=ah)
        assert res.status_code == 200, res.text
        assert res.json() == {"reconciled": 1, "run_ids": ["stale-run"]}

        detail = alice.get(f"/projects/{p}/model-runs/stale-run").json()
        assert detail["status"] == "manual" and detail["reason"] == "timeout_reconciled"
        assert detail["attempts"][0]["outcome"] == "timeout_reconciled"
        assert detail["attempts"][0]["accounted_tokens"] == 30
        assert detail["attempts"][0]["accounted_inr"] == 0.0005


def test_empty_models_config_env_falls_back_cleanly(monkeypatch):
    monkeypatch.setenv("PB_MODELS_CONFIG", "")
    cfg = load_model_config()
    assert all(provider.kind != "fake" for provider in cfg.providers.values())
