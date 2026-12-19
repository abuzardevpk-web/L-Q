from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.config import settings
from app.database import get_db
from app.models import AIUsageLog, Feedback, Session, SystemSetting, TutorRequest, User
from app.schemas import AdminUserUpdate, SystemStatsOut, UserOut
from app.security import require_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users", response_model=list[UserOut])
def list_users(db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    return db.query(User).order_by(User.id.asc()).all()


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: AdminUserUpdate,
    db: DBSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id and body.is_active is False:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own admin account")
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.role is not None:
        user.role = body.role
    db.commit()
    db.refresh(user)
    return user


@router.get("/stats", response_model=SystemStatsOut)
def stats(db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    users = db.query(User).count()
    sessions = db.query(Session).count()
    requests = db.query(TutorRequest).count()
    failures = db.query(AIUsageLog).filter(AIUsageLog.status == "fallback").count()
    avg_lat = db.query(func.avg(TutorRequest.latency_ms)).scalar() or 0
    total_fb = db.query(Feedback).count()
    helpful_count = db.query(Feedback).filter(Feedback.helpful.is_(True)).count()
    rate = (helpful_count / total_fb) if total_fb else None
    return SystemStatsOut(
        users=users,
        sessions=sessions,
        tutor_requests=requests,
        ai_failures=failures,
        avg_latency_ms=float(avg_lat),
        helpful_rate=rate,
    )


@router.get("/usage")
def usage(db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(AIUsageLog).order_by(AIUsageLog.id.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "request_id": r.request_id,
            "model_name": r.model_name,
            "tokens_used": r.tokens_used,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/feedback")
def feedback(db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(Feedback).order_by(Feedback.id.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "request_id": r.request_id,
            "user_id": r.user_id,
            "helpful": r.helpful,
            "comment": r.comment,
            "created_at": r.created_at,
        }
        for r in rows
    ]


def _settings_map(db: DBSession) -> dict:
    rows = {s.key: s.value for s in db.query(SystemSetting).all()}
    return {
        "ai_provider_type": rows.get("ai_provider_type", settings.ai_provider_type),
        "online_ollama_base_url": rows.get("online_ollama_base_url", settings.online_ollama_base_url),
        "online_ollama_model": rows.get("online_ollama_model", settings.online_ollama_model),
        "has_online_api_key": bool(rows.get("online_ollama_api_key") or settings.online_ollama_api_key),
        "max_code_chars": rows.get("max_code_chars", str(settings.max_code_chars)),
    }


@router.get("/settings")
def get_settings(db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    return _settings_map(db)


@router.put("/settings")
def put_settings(body: dict, db: DBSession = Depends(get_db), _: User = Depends(require_admin)):
    from app.ai_provider import validate_online_url

    allowed = {
        "ai_provider_type",
        "online_ollama_base_url",
        "online_ollama_model",
        "online_ollama_api_key",
        "max_code_chars",
    }
    for key, value in body.items():
        if key not in allowed:
            continue
        if key == "ai_provider_type" and str(value) not in ("ollama", "openai", "gemini", "anthropic"):
            raise HTTPException(status_code=400, detail="Unsupported provider type")
        if key == "online_ollama_base_url":
            try:
                value = validate_online_url(str(value))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if key == "online_ollama_api_key" and str(value).strip() == "" and not body.get("clear_online_api_key"):
            continue
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if row:
            row.value = str(value)
        else:
            db.add(SystemSetting(key=key, value=str(value)))
        if key == "ai_provider_type":
            settings.ai_provider_type = str(value)
        elif key == "online_ollama_base_url":
            settings.online_ollama_base_url = str(value)
        elif key == "online_ollama_model":
            settings.online_ollama_model = str(value)
        elif key == "online_ollama_api_key":
            settings.online_ollama_api_key = str(value)
    db.commit()
    return _settings_map(db)
