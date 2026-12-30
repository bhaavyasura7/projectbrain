"""Internal B05 text gateway. No provider has write access to project data."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import time
from typing import Annotated, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from sqlalchemy import select

from .model_config import ModelConfig, ModelCandidate, Operation, ProviderKind
from .model_policy import charge, get_policy, lock_project, micro_rupees, periods, totals
from .models import Audit, Membership, ModelAttempt, ModelCache, ModelRun, User


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class ExtractedCandidate(Schema):
    kind: Literal["decision", "commitment", "done", "planned", "blocker", "clarification"]
    text: str = Field(min_length=1, max_length=2000)
    source_ref: str = Field(min_length=1, max_length=160)
    quote: str = Field(min_length=1, max_length=2000)
    segment_line: int | None = Field(default=None, ge=1)
    question: str | None = Field(default=None, max_length=320)


class PlanDraft(Schema):
    title: str = Field(min_length=1, max_length=240)
    criteria: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(min_length=1, max_length=30)
    source_ref: str = Field(min_length=1, max_length=160)
    estimate_hours: float | None = Field(default=None, gt=0, le=100000)


class ExtractionOutput(Schema):
    candidates: list[ExtractedCandidate] = Field(max_length=50)
    abstain_reason: str | None = Field(default=None, max_length=500)


    @model_validator(mode="after")
    def require_abstention(self):
        if not self.candidates and not (self.abstain_reason or "").strip():
            raise ValueError("Empty extraction requires an abstention reason")
        return self


class PlanningOutput(Schema):
    drafts: list[PlanDraft] = Field(max_length=50)
    abstain_reason: str | None = Field(default=None, max_length=500)


    @model_validator(mode="after")
    def require_abstention(self):
        if not self.drafts and not (self.abstain_reason or "").strip():
            raise ValueError("Empty plan requires an abstention reason")
        return self


OUTPUTS = {"extraction": ExtractionOutput, "planning": PlanningOutput}


@dataclass(frozen=True)
class ModelRequest:
    operation: Operation
    prompt_version: str
    data: dict
    # Set only by trusted server callers, never taken from an HTTP prompt.
    synthetic: bool = False
    max_output_tokens: int = 256
    evaluation: bool = False
    use_cache: bool = True
    preview_id: str | None = None

    def canonical(self) -> str:
        return json.dumps({"operation": self.operation, "prompt": self.prompt_version,
                           "data": self.data, "max_output_tokens": self.max_output_tokens,
                           "schema": OUTPUTS[self.operation].model_json_schema()},
                          sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


@dataclass(frozen=True)
class TokenBounds:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ProviderResponse:
    output: object
    input_tokens: int
    output_tokens: int


class ProviderFailure(Exception):
    """Safe, typed transport failure. Provider exception text is never persisted."""
    def __init__(self, code: Literal["timeout", "rate_limit", "unavailable", "no_credit", "retired", "invalid", "access_denied"]):
        super().__init__(code)
        self.code = code


class ModelProvider(Protocol):
    kind: ProviderKind

    def bounds(self, request: ModelRequest, model: str) -> TokenBounds:
        """Pure preflight, conservative upper bounds, no network or secret access."""
        ...

    async def generate(self, request: ModelRequest, model: str, bounds: TokenBounds) -> ProviderResponse:
        """Enforce bounds where supported; report total billable tokens incl. reasoning."""
        ...


@dataclass(frozen=True)
class GatewayResult:
    run_id: str
    status: Literal["complete", "manual", "cached"]
    reason: str
    model: str | None = None
    output: ExtractionOutput | PlanningOutput | None = None


class AlreadyUsed(Exception):
    pass


class GatewayDenied(Exception):
    pass


def authorized(member):
    return member and member.active and member.role in ("Owner", "Lead")


def valid_bounds(bounds, request):
    return (isinstance(bounds, TokenBounds) and type(bounds.input_tokens) is int and
            type(bounds.output_tokens) is int and 0 < bounds.input_tokens <= 1_000_000 and
            0 < bounds.output_tokens <= request.max_output_tokens)


def valid_usage(response):
    return (isinstance(response, ProviderResponse) and type(response.input_tokens) is int and
            type(response.output_tokens) is int and 0 <= response.input_tokens <= 100_000_000 and
            0 <= response.output_tokens <= 100_000_000)


class ModelGateway:
    def __init__(self, sessions, config: ModelConfig, providers: dict[str, ModelProvider] | None = None, *, authorize=None):
        self.authorize = authorize
        self.sessions = sessions
        self.config = config
        self.providers = dict(providers or {})

    async def _start(self, project_id, actor_id, request):
        run_id = request.preview_id or str(uuid4())
        async with self.sessions.begin() as db:
            project = await lock_project(db, project_id)
            member = await db.get(Membership, (project_id, actor_id))
            user = await db.get(User, actor_id)
            if not project or not user or not user.active or not authorized(member):
                raise GatewayDenied("Project unavailable or permission denied")
            if request.preview_id and await db.get(ModelRun, (project_id, run_id)):
                raise AlreadyUsed()
            db.add(ModelRun(project_id=project_id, id=run_id, actor_id=actor_id,
                            operation=request.operation, prompt_version=request.prompt_version,
                            at=datetime.now(timezone.utc).isoformat(), status="running",
                            detail="Awaiting model", elapsed_ms=0))
        return run_id

    async def _finish(self, project_id, run_id, started, status, detail, model=None, output=None, cache_key=None):
        async with self.sessions.begin() as db:
            await lock_project(db, project_id)
            row = await db.get(ModelRun, (project_id, run_id))
            row.status, row.detail = status, detail
            row.chosen_model = model or row.chosen_model
            row.elapsed_ms = min(round((time.monotonic() - started) * 1000), 2**31-1)
            if cache_key and output is not None:
                previous = await db.get(ModelCache, (project_id, cache_key))
                if previous is None:
                    db.add(ModelCache(project_id=project_id, fingerprint=cache_key, output=output.model_dump()))
        return GatewayResult(run_id, status, detail, model, output)

    def _allowed(self, policy, candidate, request):
        config = self.config.providers[candidate.provider]
        provider = self.providers.get(candidate.provider)
        if provider is None or provider.kind != config.kind:
            return "adapter_unavailable"
        if not request.synthetic and not config.approved_for_real_data:
            return "real_data_not_approved"
        if candidate.provider not in policy.approved_providers:
            return "provider_not_approved"
        if not request.synthetic and self.authorize is None:
            return "real_data_disabled"
        if config.kind == "hosted" and not policy.paid_approved:
            return "hosted_not_approved"
        if candidate.paid and (not policy.paid_approved or
                               not policy.monthly_micros or not self.config.limits.monthly_inr):
            return "paid_disabled"
        return None

    async def _reserve(self, project_id, actor_id, run_id, candidate, request, cache_key):
        async with self.sessions.begin() as db:
            project = await lock_project(db, project_id)
            member = await db.get(Membership, (project_id, actor_id))
            user = await db.get(User, actor_id)
            if not project or not user or not user.active or not authorized(member):
                return "permission_revoked", None
            if candidate.provider == "sarvam" and member.role != "Owner":
                return "permission_revoked", None
            policy = await get_policy(db, project_id, create=True)
            if policy.paused:
                return "paused", None
            denied = self._allowed(policy, candidate, request)
            if denied:
                return denied, None
            if not request.synthetic and self.authorize and not await self.authorize(db, project, request):
                return "source_changed", None
            if cache_key:
                cached = await db.get(ModelCache, (project_id, cache_key))
                if cached:
                    return "cached", OUTPUTS[request.operation].model_validate(cached.output)
            # Pure adapter preflight, only after policy checks.
            try:
                bounds = self.providers[candidate.provider].bounds(request, candidate.id)
            except Exception:
                return "invalid_bounds", None
            if not valid_bounds(bounds, request):
                return "invalid_bounds", None
            token_count = bounds.input_tokens + bounds.output_tokens
            cost = charge(bounds.input_tokens, bounds.output_tokens, candidate)
            day, month = periods(project.zone)
            run_calls, run_tokens, _ = await totals(db, project_id, run_id=run_id)
            daily_calls, daily_tokens, _ = await totals(db, project_id, day=day)
            _, _, month_micros = await totals(db, project_id, month=month)
            if (run_calls >= min(policy.run_calls, 3) or run_tokens + token_count > policy.run_tokens or
                    daily_calls >= policy.daily_calls or daily_tokens + token_count > policy.daily_tokens):
                return "budget_exhausted", None
            if candidate.paid and month_micros + cost > min(policy.monthly_micros, micro_rupees(self.config.limits.monthly_inr)):
                return "budget_exhausted", None
            attempt = ModelAttempt(project_id=project_id, run_id=run_id, number=run_calls+1,
                                   model=candidate.id, provider=candidate.provider, day=day, month=month,
                                   outcome="reserved", reserved_input=bounds.input_tokens, reserved_output=bounds.output_tokens,
                                   reserved_micros=cost, input_rate=str(candidate.inr_in), output_rate=str(candidate.inr_out),
                                   accounted_tokens=token_count, accounted_micros=cost, elapsed_ms=0)
            db.add(attempt)
            row = await db.get(ModelRun, (project_id, run_id))
            row.chosen_model = candidate.id
            return "reserved", (attempt.number, bounds)

    async def _settle(self, project_id, run_id, number, candidate, outcome, response, elapsed):
        async with self.sessions.begin() as db:
            await lock_project(db, project_id)
            attempt = await db.get(ModelAttempt, (project_id, run_id, number))
            if attempt.outcome != "reserved":
                raise RuntimeError("Attempt already settled")
            attempt.outcome = outcome
            attempt.elapsed_ms = min(round(elapsed * 1000), 2**31-1)
            if valid_usage(response):
                attempt.input_tokens = response.input_tokens
                attempt.output_tokens = response.output_tokens
                attempt.accounted_tokens = response.input_tokens + response.output_tokens
                attempt.accounted_micros = charge(response.input_tokens, response.output_tokens, candidate)
            # Unknown usage: leave the full reservation in the ledger, even for
            # timeout, process interruption or credit failure. Never assume zero.

    async def run(self, project_id: str, actor_id: str, request: ModelRequest) -> GatewayResult:
        if (request.operation not in OUTPUTS or not 1 <= len(request.prompt_version) <= 100 or
                type(request.max_output_tokens) is not int or not 1 <= request.max_output_tokens <= 4096):
            raise ValueError("Invalid internal model request")
        canonical = request.canonical()
        if len(canonical.encode("utf-8")) > 200_000:
            raise ValueError("Model input exceeds gateway size limit")
        started = time.monotonic()
        run_id = await self._start(project_id, actor_id, request)
        route = self.config.route(request.operation)
        if request.evaluation:
            route = route[:1]
        reason = "no_model_selected"
        last_model = None
        for candidate in route:
            key = None
            # Cache is synthetic-only until source purge/invalidation is implemented.
            # Never cache evaluation or externally produced output in B05.
            if request.synthetic and request.use_cache and not request.evaluation and self.config.providers[candidate.provider].kind == "local" and not candidate.paid:
                key = hashlib.sha256((candidate.provider + "\0" + candidate.id + "\0" + canonical).encode()).hexdigest()
            retries = 0
            while True:
                state, reserved = await self._reserve(project_id, actor_id, run_id, candidate, request, key)
                if state == "cached":
                    return await self._finish(project_id, run_id, started, "cached", "synthetic_cache_hit", candidate.id, reserved)
                if state != "reserved":
                    reason = state
                    if state in ("paused", "permission_revoked", "budget_exhausted", "paid_disabled"):
                        return await self._finish(project_id, run_id, started, "manual", reason, last_model)
                    break
                number, bounds = reserved
                last_model = candidate.id
                response = None
                output = None
                t0 = time.monotonic()
                try:
                    response = await asyncio.wait_for(self.providers[candidate.provider].generate(request, candidate.id, bounds),
                                                      timeout=self.config.limits.timeout_seconds)
                    if not valid_usage(response):
                        outcome = "invalid_usage"
                    elif response.input_tokens > bounds.input_tokens or response.output_tokens > bounds.output_tokens:
                        outcome = "usage_overrun"
                    else:
                        output = OUTPUTS[request.operation].model_validate(response.output)
                        outcome = "complete"
                except ValidationError:
                    outcome = "invalid"
                except TimeoutError:
                    outcome = "timeout"
                except ProviderFailure as exc:
                    outcome = exc.code if exc.code in ("timeout", "rate_limit", "unavailable", "no_credit", "retired", "invalid", "access_denied") else "unavailable"
                except Exception:
                    outcome = "unavailable"
                await self._settle(project_id, run_id, number, candidate, outcome, response, time.monotonic() - t0)
                if outcome == "complete":
                    return await self._finish(project_id, run_id, started, "complete", "validated_output", candidate.id, output, key)
                reason = outcome
                if outcome in ("no_credit", "retired", "usage_overrun", "invalid_usage"):
                    return await self._finish(project_id, run_id, started, "manual", reason, last_model)
                if outcome == "invalid" and retries < self.config.limits.max_retries:
                    retries += 1
                    continue
                # Timeout / 429 / unavailable: go to the next approved candidate.
                # No same-provider retry avoids duplicating an uncertain request.
                if outcome in ("rate_limit", "unavailable"):
                    await asyncio.sleep(min(0.25, self.config.limits.timeout_seconds))
                break
        return await self._finish(project_id, run_id, started, "manual", reason, last_model)


async def reconcile_runs(
    db,
    project_id: str,
    *,
    max_age_seconds: int = 300,
    actor_id: str | None = None,
    reference_time: datetime | None = None,
) -> list[str]:
    """Settle interrupted running ModelRuns past timeout while preserving conservative reserves."""
    project = await lock_project(db, project_id)
    if project is None:
        return []
    now_utc = reference_time or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    runs = (await db.scalars(
        select(ModelRun)
        .where(ModelRun.project_id == project_id, ModelRun.status == "running")
        .order_by(ModelRun.at, ModelRun.id)
    )).all()
    reconciled: list[str] = []
    for run in runs:
        try:
            started_at = datetime.fromisoformat(run.at)
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
        except ValueError:
            started_at = now_utc
        age_seconds = max(0.0, (now_utc - started_at).total_seconds())
        if age_seconds < max_age_seconds:
            continue
        elapsed = min(round(age_seconds * 1000), 2**31 - 1)
        attempts = (await db.scalars(
            select(ModelAttempt).where(
                ModelAttempt.project_id == project_id,
                ModelAttempt.run_id == run.id,
                ModelAttempt.outcome == "reserved",
            )
        )).all()
        for attempt in attempts:
            attempt.outcome = "timeout_reconciled"
            attempt.elapsed_ms = elapsed
        run.status = "manual"
        run.detail = "timeout_reconciled"
        run.elapsed_ms = elapsed
        reconciled.append(run.id)
    if reconciled and actor_id:
        db.add(Audit(
            id=str(uuid4()),
            project_id=project_id,
            actor_id=actor_id,
            at=now_utc.isoformat(),
            action=f"Reconciled {len(reconciled)} timed-out model run reservations",
        ))
    await db.flush()
    return reconciled
