import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession

from app.analysis import analyze_code
from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.models import Feedback, TutorRequest, User
from app.remote_runner import execute_remote
from app.schemas import ChatIn, DebugIn, ErrorExplainIn, ExecuteIn, ExplainIn, FeedbackIn, TutorRequestOut
from app.security import get_current_user
from app.services import chat, debug_code, ensure_session_owner, explain, explain_error, normalize_language, validate_code_input

router = APIRouter(prefix="/api/tutor", tags=["tutor"])


def _student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Tutoring features are for students")


def _pack(request: TutorRequest, payload: dict, analysis) -> dict:
    return {
        "request": TutorRequestOut(
            id=request.id,
            session_id=request.session_id,
            type=request.type,
            learner_level=request.learner_level,
            hint_level=request.hint_level,
            response=payload,
            model_name=request.model_name,
            latency_ms=request.latency_ms,
            created_at=request.created_at,
        ),
        "analysis": analysis.model_dump(),
    }


def _prep(db, user, body):
    _student(user)
    try:
        validate_code_input(body.source_code, body.language)
        session = ensure_session_owner(db, body.session_id, user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    session.language = normalize_language(body.language)
    db.commit()
    return session


@router.post("/execute")
@limiter.limit(settings.ai_rate_limit)
def execute_in_sandbox(
    request: Request,
    body: ExecuteIn,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _ = request
    session = _prep(db, user, body)
    return execute_remote(session.language, body.source_code, body.stdin)


def _ai_opts(body) -> dict:
    return {
        "agent_id": body.agent_id,
        "provider_type": body.provider_type,
        "online_base_url": body.online_base_url,
        "online_model": body.online_model,
        "online_api_key": body.online_api_key,
    }


@router.post("/analyze")
def analyze_only(body: ExplainIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    session = _prep(db, user, body)
    return analyze_code(body.source_code, session.language).model_dump()


@router.post("/explain")
@limiter.limit(settings.ai_rate_limit)
def explain_code(request: Request, body: ExplainIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _ = request
    session = _prep(db, user, body)
    req, payload, analysis = explain(
        db, user, session, body.source_code, session.language, body.learner_level, **_ai_opts(body)
    )
    return _pack(req, payload, analysis)


@router.post("/error")
@limiter.limit(settings.ai_rate_limit)
def explain_err(request: Request, body: ErrorExplainIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _ = request
    session = _prep(db, user, body)
    req, payload, analysis = explain_error(
        db, user, session, body.source_code, session.language, body.learner_level, body.error_message, **_ai_opts(body)
    )
    return _pack(req, payload, analysis)


@router.post("/debug")
@limiter.limit(settings.ai_rate_limit)
def debug(request: Request, body: DebugIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _ = request
    session = _prep(db, user, body)
    req, payload, analysis = debug_code(
        db,
        user,
        session,
        body.source_code,
        session.language,
        body.learner_level,
        body.hint_level,
        body.error_message,
        **_ai_opts(body),
    )
    return _pack(req, payload, analysis)


@router.post("/chat")
@limiter.limit(settings.ai_rate_limit)
def chat_with_code(request: Request, body: ChatIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _ = request
    session = _prep(db, user, body)
    req, payload, analysis = chat(
        db, user, session, body.source_code, session.language, body.learner_level, body.message, **_ai_opts(body)
    )
    return _pack(req, payload, analysis)


@router.post("/{request_id}/feedback")
def add_feedback(
    request_id: int,
    body: FeedbackIn,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _student(user)
    req = (
        db.query(TutorRequest)
        .join(TutorRequest.session)
        .filter(TutorRequest.id == request_id)
        .first()
    )
    if not req or req.session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Request not found")
    existing = db.query(Feedback).filter(Feedback.request_id == request_id, Feedback.user_id == user.id).first()
    if existing:
        existing.helpful = body.helpful
        existing.comment = body.comment
    else:
        db.add(Feedback(request_id=request_id, user_id=user.id, helpful=body.helpful, comment=body.comment))
    db.commit()
    return {"ok": True}


@router.get("/history/{session_id}")
def history(session_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        session = ensure_session_owner(db, session_id, user)
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    rows = (
        db.query(TutorRequest)
        .filter(TutorRequest.session_id == session.id)
        .order_by(TutorRequest.id.desc())
        .all()
    )
    out = []
    for row in rows:
        try:
            payload = json.loads(row.response_json)
        except json.JSONDecodeError:
            payload = {}
        out.append(
            TutorRequestOut(
                id=row.id,
                session_id=row.session_id,
                type=row.type,
                learner_level=row.learner_level,
                hint_level=row.hint_level,
                response=payload,
                model_name=row.model_name,
                latency_ms=row.latency_ms,
                created_at=row.created_at,
            )
        )
    return out
