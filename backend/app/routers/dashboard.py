from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.database import get_db
from app.models import Concept, Exercise, Mistake, Session, TutorRequest, User
from app.schemas import ConceptStat, DashboardOut, ExerciseOut, MistakeOut
from app.security import get_current_user
from app.services import generate_exercise

router = APIRouter(prefix="/api/learning", tags=["learning"])


def _student(user: User) -> None:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Dashboard is for students")


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _student(user)
    sessions_count = db.query(Session).filter(Session.user_id == user.id).count()
    requests_count = (
        db.query(TutorRequest)
        .join(Session, TutorRequest.session_id == Session.id)
        .filter(Session.user_id == user.id)
        .count()
    )
    mistakes = db.query(Mistake).filter(Mistake.user_id == user.id).all()
    unresolved = sum(1 for m in mistakes if not m.resolved)
    resolved = sum(1 for m in mistakes if m.resolved)

    grouped: dict[str, list[Mistake]] = defaultdict(list)
    for m in mistakes:
        grouped[m.concept.name].append(m)

    by_concept: list[ConceptStat] = []
    weak: list[str] = []
    for name, items in grouped.items():
        open_count = sum(1 for i in items if not i.resolved)
        total = len(items)
        if open_count == 0:
            mastery = "mastered"
        elif open_count <= total / 2:
            mastery = "improving"
        else:
            mastery = "needs-practice"
            weak.append(name)
        by_concept.append(ConceptStat(concept=name, total=total, unresolved=open_count, mastery=mastery))
    by_concept.sort(key=lambda c: c.unresolved, reverse=True)

    start = datetime.utcnow() - timedelta(days=13)
    trend_map: dict[str, int] = defaultdict(int)
    for m in mistakes:
        if m.created_at and m.created_at >= start:
            trend_map[m.created_at.date().isoformat()] += 1
    trend = []
    for i in range(14):
        day = (start + timedelta(days=i)).date().isoformat()
        trend.append({"date": day, "mistakes": trend_map.get(day, 0)})

    return DashboardOut(
        sessions_count=sessions_count,
        requests_count=requests_count,
        unresolved_mistakes=unresolved,
        resolved_mistakes=resolved,
        by_concept=by_concept,
        trend=trend,
        weak_concepts=weak[:5],
    )


@router.get("/mistakes", response_model=list[MistakeOut])
def list_mistakes(db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _student(user)
    rows = db.query(Mistake).filter(Mistake.user_id == user.id).order_by(Mistake.id.desc()).all()
    return [
        MistakeOut(
            id=m.id,
            concept_name=m.concept.name,
            summary=m.summary,
            line_number=m.line_number,
            resolved=m.resolved,
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.get("/exercises", response_model=list[ExerciseOut])
def list_exercises(reveal: bool = False, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _student(user)
    rows = db.query(Exercise).filter(Exercise.user_id == user.id).order_by(Exercise.id.desc()).all()
    return [
        ExerciseOut(
            id=e.id,
            title=e.title,
            description=e.description,
            starter_code=e.starter_code,
            solution=e.solution if reveal or e.status == "done" else None,
            status=e.status,
            concept_name=e.concept.name,
            created_at=e.created_at,
        )
        for e in rows
    ]


@router.post("/exercises/generate", response_model=ExerciseOut)
def create_exercise(
    concept: str | None = None,
    language: str = "python",
    agent_id: int | None = None,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _student(user)
    if not concept:
        open_counts = (
            db.query(Concept.name, func.count(Mistake.id))
            .join(Mistake, Mistake.concept_id == Concept.id)
            .filter(Mistake.user_id == user.id, Mistake.resolved.is_(False))
            .group_by(Concept.name)
            .order_by(func.count(Mistake.id).desc())
            .first()
        )
        concept = open_counts[0] if open_counts else "off-by-one"
    try:
        item = generate_exercise(db, user, concept, language, user.learner_level, agent_id=agent_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ExerciseOut(
        id=item.id,
        title=item.title,
        description=item.description,
        starter_code=item.starter_code,
        solution=None,
        status=item.status,
        concept_name=item.concept.name,
        created_at=item.created_at,
    )


@router.post("/exercises/{exercise_id}/complete", response_model=ExerciseOut)
def complete_exercise(exercise_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _student(user)
    item = db.query(Exercise).filter(Exercise.id == exercise_id, Exercise.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Exercise not found")
    item.status = "done"
    db.commit()
    db.refresh(item)
    return ExerciseOut(
        id=item.id,
        title=item.title,
        description=item.description,
        starter_code=item.starter_code,
        solution=item.solution,
        status=item.status,
        concept_name=item.concept.name,
        created_at=item.created_at,
    )


@router.get("/exercises/{exercise_id}/solution")
def reveal_solution(exercise_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    _student(user)
    item = db.query(Exercise).filter(Exercise.id == exercise_id, Exercise.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Exercise not found")
    return {"solution": item.solution}
