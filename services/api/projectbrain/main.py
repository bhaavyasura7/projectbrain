from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .sarvam import check_gateway
from . import brief_ai
from .adapters.recall import Recall
from .adapters import plane as plane_adapter, speech as speech_adapter
from .standup_ai import approved_excerpt, StandupProvider
from .config import Settings
from .db import database
from .routes import router
from .security import LoginThrottle


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine, sessions = database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="ProjectBrain API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = sessions
    app.state.login_throttle = LoginThrottle()
    app.state.sarvam_gateway = check_gateway(sessions)
    app.state.answer_gateway = check_gateway(sessions, authorize=brief_ai.approved, adapter=brief_ai.AnswerProvider())
    app.state.standup_gateway = check_gateway(sessions, authorize=approved_excerpt, adapter=StandupProvider())
    app.state.github_webhook_secret = os.environ.get("PB_GITHUB_WEBHOOK_SECRET", "").strip() or None
    app.state.plane_transport = (
        plane_adapter.HttpxPlaneTransport()
        if os.environ.get("PB_PLANE_BASE_URL", "").strip() and os.environ.get("PB_PLANE_API_KEY", "").strip()
        else None
    )
    app.state.recall = Recall.configured()
    app.state.speech_engine = speech_adapter.engine_from_env()

    @app.get("/health/live")
    async def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready():
        try:
            async with sessions() as db:
                await db.execute(text("SELECT 1"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database unavailable")
        return {"status": "ready"}

    app.include_router(router)

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=()"
        return response

    return app
