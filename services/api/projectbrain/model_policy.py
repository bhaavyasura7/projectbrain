"""Project budget policy and usage views shared by API and model gateway."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update

from .models import ModelAttempt, ModelPolicy, ModelRun, Project

MICROS = Decimal(1_000_000)


class PolicyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    calls: int = Field(ge=0, le=100_000)
    tokens: int = Field(ge=0, le=100_000_000)
    runCalls: int = Field(ge=0, le=100)
    runTokens: int = Field(ge=0, le=1_000_000)
    monthly_inr: float = Field(ge=0, le=100_000)
    retention: int = Field(ge=0, le=3650)
    paused: bool
    sarvamApproved: bool = False


def micro_rupees(amount: Decimal | float) -> int:
    # Round down the user's available budget, never round it up.
    return int(Decimal(str(amount)) * MICROS)


def charge(input_tokens: int, output_tokens: int, candidate) -> int:
    # INR per million tokens converts directly to micro-INR per token.
    return int((input_tokens * candidate.inr_in + output_tokens * candidate.inr_out).to_integral_value(rounding=ROUND_CEILING))


def default_policy(project_id: str) -> ModelPolicy:
    return ModelPolicy(project_id=project_id, daily_calls=20, daily_tokens=20000,
                       run_calls=2, run_tokens=2000, monthly_micros=0, retention=30,
                       paused=False, paid_approved=False, approved_providers=[])


async def get_policy(db, project_id: str, create=False) -> ModelPolicy:
    policy = await db.get(ModelPolicy, project_id)
    if policy is None:
        policy = default_policy(project_id)
        if create:
            db.add(policy)
            await db.flush()
    return policy


def policy_dto(policy: ModelPolicy) -> dict:
    return {"calls": policy.daily_calls, "tokens": policy.daily_tokens,
            "runCalls": policy.run_calls, "runTokens": policy.run_tokens,
            "monthly_inr": policy.monthly_micros / 1_000_000,
            "sarvamApproved": policy.paid_approved and "sarvam" in policy.approved_providers,
            "retention": policy.retention, "paused": policy.paused}


def apply_policy(policy: ModelPolicy, change: PolicyInput):
    policy.daily_calls, policy.daily_tokens = change.calls, change.tokens
    policy.run_calls, policy.run_tokens = change.runCalls, change.runTokens
    policy.monthly_micros = micro_rupees(change.monthly_inr)
    policy.retention, policy.paused = change.retention, change.paused
    providers = set(policy.approved_providers)
    if change.sarvamApproved and policy.monthly_micros:
        providers.add("sarvam")
        policy.paid_approved = True
    else:
        providers.discard("sarvam")
    policy.approved_providers = sorted(providers)
    if not policy.monthly_micros or not providers:
        policy.paid_approved = False


def periods(zone: str) -> tuple[str, str]:
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(zone)).date().isoformat()
    return today, today[:7]


async def lock_project(db, project_id: str) -> Project | None:
    # No version bump: gateway accounting isn't a task edit. A write lock also
    # serializes reservations with budget updates and membership revocations.
    result = await db.execute(update(Project).where(Project.id == project_id).values(version=Project.version))
    if not result.rowcount:
        return None
    return await db.get(Project, project_id)


async def totals(db, project_id: str, *, day=None, month=None, run_id=None):
    stmt = select(func.count(ModelAttempt.number),
                  func.coalesce(func.sum(ModelAttempt.accounted_tokens), 0),
                  func.coalesce(func.sum(ModelAttempt.accounted_micros), 0)).where(ModelAttempt.project_id == project_id, ModelAttempt.model != "fake-local")
    if day is not None:
        stmt = stmt.where(ModelAttempt.day == day)
    if month is not None:
        stmt = stmt.where(ModelAttempt.month == month)
    if run_id is not None:
        stmt = stmt.where(ModelAttempt.run_id == run_id)
    return tuple(int(v) for v in (await db.execute(stmt)).one())


async def usage_dto(db, project: Project) -> dict:
    day, month = periods(project.zone)
    rows = (await db.execute(
        select(
            ModelAttempt.day,
            func.count(ModelAttempt.number),
            func.coalesce(func.sum(ModelAttempt.accounted_tokens), 0),
            func.coalesce(func.sum(ModelAttempt.accounted_micros), 0),
        )
        .where(ModelAttempt.project_id == project.id, ModelAttempt.month == month, ModelAttempt.model != "fake-local")
        .group_by(ModelAttempt.day)
    )).all()
    calls = tokens = micros = 0
    for attempt_day, c, tok, mic in rows:
        micros += int(mic)
        if attempt_day == day:
            calls += int(c)
            tokens += int(tok)
    return {"calls": calls, "tokens": tokens, "spent": micros / 1_000_000}


async def runs_dto(db, project_id: str) -> list[dict]:
    rows = (await db.scalars(select(ModelRun).where(
        ModelRun.project_id == project_id,
        ModelRun.chosen_model.is_distinct_from("fake-local"),
    ).order_by(ModelRun.at.desc(), ModelRun.id).limit(100))).all()
    attempts = (await db.execute(select(
        ModelAttempt.run_id, func.count(ModelAttempt.number),
        func.sum(ModelAttempt.accounted_tokens), func.sum(ModelAttempt.elapsed_ms)
    ).where(ModelAttempt.project_id == project_id,
            ModelAttempt.run_id.in_([row.id for row in rows]))
      .group_by(ModelAttempt.run_id))).all()
    counts = {r[0]: r[1:] for r in attempts}
    return [{"at": r.at, "model": r.chosen_model or "None", "prompt": r.prompt_version,
             "tokens": int(counts.get(r.id, (0, 0, 0))[1]), "calls": int(counts.get(r.id, (0, 0, 0))[0]),
             "latency": r.elapsed_ms, "retries": max(int(counts.get(r.id, (0, 0, 0))[0])-1, 0),
             "result": f"{r.status}: {r.detail}"} for r in rows]
