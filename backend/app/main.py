from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.orm import Session as DBSession

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.limiter import limiter
from app.models import Concept, SystemSetting, User
from app.concepts_data import CONCEPTS
from app.routers import admin, agents, auth, dashboard, sessions, tutor
from app.security import hash_password


def seed(db: DBSession) -> None:
    if db.query(Concept).count() == 0:
        for name, desc, lang in CONCEPTS:
            db.add(Concept(name=name, description=desc, language=lang))
    if not db.query(User).filter(User.email == "admin@codetutor.ai").first():
        db.add(
            User(
                name="Admin",
                email="admin@codetutor.ai",
                password_hash=hash_password("Admin1234"),
                role="admin",
                is_active=True,
            )
        )
    if not db.query(User).filter(User.email == "student@codetutor.ai").first():
        db.add(
            User(
                name="Demo Student",
                email="student@codetutor.ai",
                password_hash=hash_password("Student123"),
                role="student",
                is_active=True,
                learner_level="beginner",
            )
        )
    defaults = {
        "ai_provider_type": settings.ai_provider_type,
        "online_ollama_base_url": settings.online_ollama_base_url,
        "online_ollama_model": settings.online_ollama_model,
        "online_ollama_api_key": settings.online_ollama_api_key,
    }
    for key, val in defaults.items():
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value=val))
    db.commit()


def _load_persisted_settings(db: DBSession) -> None:
    rows = {s.key: s.value for s in db.query(SystemSetting).all()}
    if rows.get("ai_provider_type") in ("ollama", "openai", "gemini", "anthropic"):
        settings.ai_provider_type = rows["ai_provider_type"]
    if rows.get("online_ollama_base_url"):
        settings.online_ollama_base_url = rows["online_ollama_base_url"]
    if rows.get("online_ollama_model"):
        settings.online_ollama_model = rows["online_ollama_model"]
    if "online_ollama_api_key" in rows and rows["online_ollama_api_key"]:
        settings.online_ollama_api_key = rows["online_ollama_api_key"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db)
        _load_persisted_settings(db)
    finally:
        db.close()
    yield


app = FastAPI(title="L&Q AI (Learn & Question)", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(sessions.router)
app.include_router(tutor.router)
app.include_router(dashboard.router)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    from app.ai_provider import OnlineAgentProvider

    online = OnlineAgentProvider()
    configured = online.available()
    return {
        "status": "ok",
        "mode": "online",
        "provider_type": online.provider_type,
        "online": {
            "configured": configured,
            "connected": configured,
            "provider_type": online.provider_type,
            "base_url": online.base_url,
            "configured_model": online.model_name,
            "has_api_key": bool(online.api_key),
        },
    }


@app.post("/api/health/check-online")
def check_online_connection(body: dict):
    from app.ai_provider import OnlineAgentProvider, validate_online_url

    provider_type = str(body.get("provider_type") or settings.ai_provider_type).strip().lower()
    base_url = str(body.get("base_url") or settings.online_ollama_base_url).strip()
    try:
        base_url = validate_online_url(base_url)
    except ValueError as exc:
        return {"connected": False, "auth_ok": False, "error": str(exc)}
    model = str(body.get("model") or settings.online_ollama_model).strip()
    api_key = str(body.get("api_key") if body.get("api_key") is not None else settings.online_ollama_api_key).strip()
    provider = OnlineAgentProvider(provider_type=provider_type, base_url=base_url, model=model, api_key=api_key)
    reachable, models, auth_ok, message = provider.probe()
    return {
        "connected": reachable and auth_ok,
        "running": reachable,
        "auth_ok": auth_ok,
        "models": models[:30],
        "active_model": model,
        "error": None if (reachable and auth_ok) else message,
    }


