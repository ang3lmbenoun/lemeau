from __future__ import annotations

from typing import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Engine

from app import brain
from app.auth import current_user
from app.config import Settings, get_settings
from app.engine.errors import StepError
from app.routes_chat import get_chat_client, over_limit
from app.routes_oauth import get_db
from app.routes_workflows import _credentials, _issues, _owner

router = APIRouter(prefix="/brain")


class ProposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=3, max_length=2000)


@router.post("/propose")
def propose(body: ProposeIn, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db),
            cfg: Settings = Depends(get_settings), client_factory: Callable = Depends(get_chat_client)):
    """Turn a sentence into a validated workflow proposal. Saves nothing: the app shows it, the user confirms,
    then the existing POST /workflows creates it."""
    if over_limit(("brain", user_id)):
        raise HTTPException(429, {"code": "chat.slow_down", "message": "That is a lot of requests. Give it a minute."})
    creds = _credentials(db, _owner(db, cfg))
    try:
        with client_factory() as http:
            result = brain.propose(http, cfg, body.message, creds, lambda spec: _issues(spec, creds))
    except StepError as err:
        status = 503 if err.klass == "transient" else 400
        raise HTTPException(status, {"code": err.code, "message": err.message})
    return result
