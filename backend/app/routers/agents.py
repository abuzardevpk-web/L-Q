from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession

from app.ai_provider import OnlineAgentProvider, validate_online_url
from app.database import get_db
from app.models import User, UserAgent
from app.schemas import AgentCreate, AgentOut, AgentTestIn, AgentUpdate
from app.security import get_current_user

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "••••"
    return f"{k[:4]}••••{k[-4:]}"


def _to_out(agent: UserAgent) -> AgentOut:
    return AgentOut(
        id=agent.id,
        name=agent.name,
        provider_type=agent.provider_type,
        base_url=agent.base_url,
        model=agent.model,
        has_api_key=bool(agent.api_key),
        api_key_preview=_mask_key(agent.api_key),
        is_default=agent.is_default,
        created_at=agent.created_at,
    )


@router.get("", response_model=list[AgentOut])
def list_agents(db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.query(UserAgent)
        .filter(UserAgent.user_id == user.id)
        .order_by(UserAgent.is_default.desc(), UserAgent.id.desc())
        .all()
    )
    return [_to_out(r) for r in rows]


@router.post("", response_model=AgentOut)
def create_agent(body: AgentCreate, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        clean_url = validate_online_url(body.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing_count = db.query(UserAgent).filter(UserAgent.user_id == user.id).count()
    make_default = body.is_default or existing_count == 0
    if make_default:
        db.query(UserAgent).filter(UserAgent.user_id == user.id).update({"is_default": False})

    agent = UserAgent(
        user_id=user.id,
        name=body.name.strip(),
        provider_type=body.provider_type,
        base_url=clean_url,
        model=body.model.strip(),
        api_key=body.api_key.strip(),
        is_default=make_default,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return _to_out(agent)


@router.put("/{agent_id}", response_model=AgentOut)
def update_agent(
    agent_id: int,
    body: AgentUpdate,
    db: DBSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = db.query(UserAgent).filter(UserAgent.id == agent_id, UserAgent.user_id == user.id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    if body.name is not None:
        agent.name = body.name.strip()
    if body.provider_type is not None:
        agent.provider_type = body.provider_type
    if body.base_url is not None:
        try:
            agent.base_url = validate_online_url(body.base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if body.model is not None:
        agent.model = body.model.strip()
    if body.api_key is not None and body.api_key.strip():
        agent.api_key = body.api_key.strip()
    if body.is_default:
        db.query(UserAgent).filter(UserAgent.user_id == user.id).update({"is_default": False})
        agent.is_default = True

    db.commit()
    db.refresh(agent)
    return _to_out(agent)


@router.post("/{agent_id}/default", response_model=AgentOut)
def set_default_agent(agent_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    agent = db.query(UserAgent).filter(UserAgent.id == agent_id, UserAgent.user_id == user.id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    db.query(UserAgent).filter(UserAgent.user_id == user.id).update({"is_default": False})
    agent.is_default = True
    db.commit()
    db.refresh(agent)
    return _to_out(agent)


@router.delete("/{agent_id}")
def delete_agent(agent_id: int, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    agent = db.query(UserAgent).filter(UserAgent.id == agent_id, UserAgent.user_id == user.id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    was_default = agent.is_default
    db.delete(agent)
    db.commit()
    if was_default:
        first = db.query(UserAgent).filter(UserAgent.user_id == user.id).order_by(UserAgent.id.desc()).first()
        if first:
            first.is_default = True
            db.commit()
    return {"ok": True}


@router.post("/test")
def test_agent(body: AgentTestIn, db: DBSession = Depends(get_db), user: User = Depends(get_current_user)):
    if body.agent_id is not None:
        agent = db.query(UserAgent).filter(UserAgent.id == body.agent_id, UserAgent.user_id == user.id).first()
        if not agent:
            raise HTTPException(status_code=404, detail="Agent not found")
        provider = OnlineAgentProvider(
            provider_type=agent.provider_type,
            base_url=agent.base_url,
            model=agent.model,
            api_key=agent.api_key,
        )
    else:
        try:
            clean_url = validate_online_url(body.base_url)
        except ValueError as exc:
            return {"connected": False, "auth_ok": False, "models": [], "message": str(exc)}
        provider = OnlineAgentProvider(
            provider_type=body.provider_type,
            base_url=clean_url,
            model=body.model,
            api_key=body.api_key,
        )
    reachable, models, auth_ok, message = provider.probe()
    return {
        "connected": reachable and auth_ok,
        "reachable": reachable,
        "auth_ok": auth_ok,
        "models": models,
        "active_model": provider.model_name,
        "message": message,
    }
