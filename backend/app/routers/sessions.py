from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session as DBSession

from app.config import settings
from app.database import get_db
from app.models import ChatMessage, CodeSnapshot, Session, TutorRequest, User
from app.schemas import SessionCreate, SessionDetail, SessionOut, SessionUpdate, SnapshotCreate, SnapshotOut, TutorRequestOut
from app.security import get_current_user
from app.services import normalize_language, save_snapshot, validate_code_input

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

ALLOWED_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".hpp": "cpp",
    ".java": "java",
    ".php": "php",
    ".cs": "csharp",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".sql": "sql",
    ".sh": "bash",
    ".swift": "swift",
    ".scala": "scala",
    ".lua": "lua",
    ".pl": "perl",
    ".r": "r",
    ".hs": "haskell",
    ".kt": "kotlin",
    ".dart": "dart",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
}


def _require_student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students create and use tutoring sessions")


@router.get("", response_model=list[SessionOut])
def list_sessions(db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _require_student(user)
    return (
        db.query(Session)
        .filter(Session.user_id == user.id)
        .order_by(Session.updated_at.desc())
        .all()
    )


@router.post("", response_model=SessionOut)
def create_session(body: SessionCreate, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _require_student(user)
    try:
        validate_code_input(body.source_code or "", body.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session = Session(
        user_id=user.id,
        title=body.title.strip() or "Untitled session",
        language=normalize_language(body.language),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    if body.source_code:
        save_snapshot(db, session, body.source_code)
    return session


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    snap = (
        db.query(CodeSnapshot)
        .filter(CodeSnapshot.session_id == session.id)
        .order_by(CodeSnapshot.id.desc())
        .first()
    )
    chats = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    reqs = (
        db.query(TutorRequest)
        .filter(TutorRequest.session_id == session.id)
        .order_by(TutorRequest.id.desc())
        .limit(12)
        .all()
    )
    recent = []
    import json

    for row in reqs:
        try:
            payload = json.loads(row.response_json)
        except json.JSONDecodeError:
            payload = {}
        recent.append(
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
    return SessionDetail(
        id=session.id,
        title=session.title,
        language=session.language,
        created_at=session.created_at,
        updated_at=session.updated_at,
        latest_code=snap.source_code if snap else "",
        chat_messages=chats,
        recent_requests=recent,
    )


@router.put("/{session_id}", response_model=SessionOut)
def update_session(
    session_id: int,
    body: SessionUpdate,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if body.title is not None:
        session.title = body.title.strip() or session.title
    if body.language is not None:
        session.language = body.language
    db.commit()
    db.refresh(session)
    return session


@router.delete("/{session_id}")
def delete_session(session_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()
    return {"ok": True}


@router.post("/{session_id}/snapshot", response_model=SnapshotOut)
def add_snapshot(
    session_id: int,
    body: SnapshotCreate,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    try:
        validate_code_input(body.source_code, session.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return save_snapshot(db, session, body.source_code)


@router.post("/{session_id}/upload", response_model=SnapshotOut)
async def upload_file(
    session_id: int,
    file: UploadFile,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.query(Session).filter(Session.id == session_id, Session.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    name = (file.filename or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file extension. Supported: .py, .js, .ts, .c, .cpp, .java, .php, .cs, .go, .rs, .rb, .sql, .html, .css, .sh, etc.",
        )
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=400, detail="File is too large")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="File must be UTF-8 text") from exc
    session.language = ALLOWED_EXT[ext]
    db.commit()
    try:
        validate_code_input(text, session.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return save_snapshot(db, session, text)
