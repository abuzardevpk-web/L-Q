from __future__ import annotations

import json
import time
from html import escape

from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from app.ai_provider import get_provider
from app.analysis import analyze_code
from app.config import settings
from app.models import (
    AIUsageLog,
    ChatMessage,
    CodeSnapshot,
    Concept,
    Exercise,
    Mistake,
    Session,
    TutorRequest,
    User,
    UserAgent,
)
from app.prompts import chat_prompt, debug_prompt, error_prompt, exercise_prompt, explain_prompt
from app.schemas import (
    AnalysisResult,
    ChatOut,
    DebugOut,
    ErrorOut,
    ExerciseOutModel,
    ExplainOut,
)


LANGUAGE_ALIASES = {
    "py": "python",
    "js": "javascript",
    "ts": "typescript",
    "c++": "cpp",
    "c#": "csharp",
    "cs": "csharp",
    "sh": "bash",
    "shell": "bash",
}


def normalize_language(language: str) -> str:
    lang = (language or "").strip().lower()
    return LANGUAGE_ALIASES.get(lang, lang)


def sanitize_text(value: str) -> str:
    return escape(value or "", quote=True)


def validate_code_input(source: str, language: str) -> None:
    lang = normalize_language(language)
    if not lang or len(lang) > 40:
        raise ValueError("Please provide a valid programming language")
    if len(source) > settings.max_code_chars:
        raise ValueError(f"Code exceeds {settings.max_code_chars} characters")
    if "\x00" in source:
        raise ValueError("Code contains disallowed characters")


def ensure_session_owner(db: DBSession, session_id: int, user: User) -> Session:
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise PermissionError("Session not found")
    return session


def save_snapshot(db: DBSession, session: Session, source_code: str) -> CodeSnapshot:
    last = (
        db.query(CodeSnapshot)
        .filter(CodeSnapshot.session_id == session.id)
        .order_by(CodeSnapshot.id.desc())
        .first()
    )
    if last and last.source_code == source_code:
        return last
    snap = CodeSnapshot(session_id=session.id, source_code=source_code)
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return snap


def _concept_ids(db: DBSession, names: list[str]) -> list[Concept]:
    found: list[Concept] = []
    for name in names:
        slug = name.strip().lower().replace(" ", "-")
        concept = db.query(Concept).filter(Concept.name == slug).first()
        if concept:
            found.append(concept)
    return found


def record_mistakes(
    db: DBSession,
    user: User,
    snapshot: CodeSnapshot,
    concepts: list[str],
    summary: str,
    line: int | None = None,
) -> None:
    for concept in _concept_ids(db, concepts):
        existing = (
            db.query(Mistake)
            .filter(
                Mistake.user_id == user.id,
                Mistake.concept_id == concept.id,
                Mistake.resolved.is_(False),
            )
            .first()
        )
        if existing:
            existing.snapshot_id = snapshot.id
            existing.summary = summary[:500]
            existing.line_number = line
        else:
            db.add(
                Mistake(
                    user_id=user.id,
                    snapshot_id=snapshot.id,
                    concept_id=concept.id,
                    line_number=line,
                    summary=summary[:500],
                    resolved=False,
                )
            )
    db.commit()


def maybe_resolve_mistakes(db: DBSession, user: User, analysis: AnalysisResult, current_concepts: list[str]) -> None:
    if analysis.findings or current_concepts:
        return
    open_mistakes = db.query(Mistake).filter(Mistake.user_id == user.id, Mistake.resolved.is_(False)).all()
    for item in open_mistakes:
        item.resolved = True
    db.commit()


def _resolve_provider(
    db: DBSession,
    user: User,
    agent_id: int | None = None,
    provider_type: str | None = None,
    online_base_url: str | None = None,
    online_model: str | None = None,
    online_api_key: str | None = None,
):
    # 1. Explicit ad-hoc override in request
    if online_api_key or online_base_url or provider_type:
        return get_provider(
            provider_type=provider_type,
            online_base_url=online_base_url,
            online_model=online_model,
            online_api_key=online_api_key,
        )

    # 2. Explicit saved agent_id belonging to user
    agent = None
    if agent_id is not None:
        agent = db.query(UserAgent).filter(UserAgent.id == agent_id, UserAgent.user_id == user.id).first()
    else:
        # 3. User's default saved agent (if any)
        agent = db.query(UserAgent).filter(UserAgent.user_id == user.id, UserAgent.is_default.is_(True)).first()

    if agent:
        return get_provider(
            provider_type=agent.provider_type,
            online_base_url=agent.base_url,
            online_model=agent.model,
            online_api_key=agent.api_key,
        )

    # 4. Server-level Online LLM fallback
    return get_provider()


def run_tutor(
    db: DBSession,
    user: User,
    session: Session,
    source_code: str,
    language: str,
    learner_level: str,
    request_type: str,
    schema_model: type[BaseModel],
    prompt: str,
    analysis: AnalysisResult,
    hint_level: int | None = None,
    agent_id: int | None = None,
    provider_type: str | None = None,
    online_base_url: str | None = None,
    online_model: str | None = None,
    online_api_key: str | None = None,
) -> tuple[TutorRequest, dict, AnalysisResult]:
    snapshot = save_snapshot(db, session, source_code)
    provider = _resolve_provider(
        db,
        user,
        agent_id=agent_id,
        provider_type=provider_type,
        online_base_url=online_base_url,
        online_model=online_model,
        online_api_key=online_api_key,
    )
    started = time.perf_counter()
    payload, status = provider.generate_json(prompt, schema_model)
    latency_ms = int((time.perf_counter() - started) * 1000)

    payload = _sanitize_payload(payload)
    request = TutorRequest(
        session_id=session.id,
        snapshot_id=snapshot.id,
        type=request_type,
        learner_level=learner_level,
        hint_level=hint_level,
        response_json=json.dumps(payload),
        model_name=getattr(provider, "model_name", "unknown"),
        latency_ms=latency_ms,
    )
    db.add(request)
    db.commit()
    db.refresh(request)

    db.add(
        AIUsageLog(
            user_id=user.id,
            request_id=request.id,
            model_name=request.model_name,
            tokens_used=max(len(prompt) // 4, 1),
            status=status,
        )
    )
    db.commit()

    concepts = payload.get("concepts") or []
    summary = (
        payload.get("summary")
        or payload.get("hint")
        or payload.get("meaning")
        or payload.get("answer")
        or ""
    )
    line = payload.get("line")
    if isinstance(line, int) or line is None:
        record_mistakes(db, user, snapshot, concepts, str(summary), line if isinstance(line, int) else None)
    maybe_resolve_mistakes(db, user, analysis, concepts)
    return request, payload, analysis


def _sanitize_payload(payload: dict) -> dict:
    clean: dict = {}
    for key, value in payload.items():
        if isinstance(value, str):
            clean[key] = sanitize_text(value)
        elif isinstance(value, list):
            items = []
            for item in value:
                if isinstance(item, str):
                    items.append(sanitize_text(item))
                elif isinstance(item, dict):
                    items.append({k: sanitize_text(v) if isinstance(v, str) else v for k, v in item.items()})
                else:
                    items.append(item)
            clean[key] = items
        else:
            clean[key] = value
    return clean


def explain(db: DBSession, user: User, session: Session, code: str, language: str, level: str, **ai_opts):
    analysis = analyze_code(code, language)
    prompt = explain_prompt(code, language, level, analysis)
    return run_tutor(db, user, session, code, language, level, "explain", ExplainOut, prompt, analysis, **ai_opts)


def explain_error(
    db: DBSession, user: User, session: Session, code: str, language: str, level: str, error_message: str, **ai_opts
):
    analysis = analyze_code(code, language)
    prompt = error_prompt(code, language, level, error_message, analysis)
    return run_tutor(db, user, session, code, language, level, "error", ErrorOut, prompt, analysis, **ai_opts)


def debug_code(
    db: DBSession,
    user: User,
    session: Session,
    code: str,
    language: str,
    level: str,
    hint_level: int,
    error_message: str,
    **ai_opts,
):
    analysis = analyze_code(code, language)
    prompt = debug_prompt(code, language, level, hint_level, error_message, analysis)
    return run_tutor(
        db, user, session, code, language, level, "debug", DebugOut, prompt, analysis, hint_level=hint_level, **ai_opts
    )


def chat(db: DBSession, user: User, session: Session, code: str, language: str, level: str, message: str, **ai_opts):
    analysis = analyze_code(code, language)
    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.desc())
        .limit(8)
        .all()
    )
    history = [(row.role, row.message) for row in reversed(history_rows)]
    prompt = chat_prompt(code, language, level, history, message, analysis)
    request, payload, analysis = run_tutor(
        db, user, session, code, language, level, "chat", ChatOut, prompt, analysis, **ai_opts
    )
    db.add(ChatMessage(session_id=session.id, role="user", message=sanitize_text(message)))
    db.add(ChatMessage(session_id=session.id, role="assistant", message=payload.get("answer", "")))
    db.commit()
    return request, payload, analysis


def generate_exercise(
    db: DBSession, user: User, concept_name: str, language: str, level: str, **ai_opts
) -> Exercise:
    concept = db.query(Concept).filter(Concept.name == concept_name).first()
    if not concept:
        raise ValueError("Unknown concept")
    provider = _resolve_provider(
        db,
        user,
        agent_id=ai_opts.get("agent_id"),
        provider_type=ai_opts.get("provider_type"),
        online_base_url=ai_opts.get("online_base_url"),
        online_model=ai_opts.get("online_model"),
        online_api_key=ai_opts.get("online_api_key"),
    )
    prompt = exercise_prompt(concept_name, language, level)
    payload, status = provider.generate_json(prompt, ExerciseOutModel)
    payload = _sanitize_payload(payload)
    item = Exercise(
        user_id=user.id,
        concept_id=concept.id,
        title=payload.get("title") or f"Practice: {concept_name}",
        description=payload.get("description") or "",
        starter_code=payload.get("starter_code") or "",
        solution=payload.get("solution") or "",
        status="open",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    db.add(
        AIUsageLog(
            user_id=user.id,
            request_id=None,
            model_name=getattr(provider, "model_name", "unknown"),
            tokens_used=max(len(prompt) // 4, 1),
            status=status,
        )
    )
    db.commit()
    return item
