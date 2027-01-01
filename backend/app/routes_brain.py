from __future__ import annotations

import json
from typing import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app import brain
from app.auth import current_user
from app.demo import real_account_only
from app.config import Settings, get_settings
from app.engine.errors import StepError
from app.routes_chat import get_chat_client, over_limit
from app.routes_oauth import get_db
from app import templates as tpl
from app.routes_workflows import _credentials, _issues, create_workflow

router = APIRouter(prefix="/brain")


class ProposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=3, max_length=2000)


@router.post("/propose")
def propose(body: ProposeIn, user_id: UUID = Depends(real_account_only("Nora's live answers")), db: Engine = Depends(get_db),
            cfg: Settings = Depends(get_settings), client_factory: Callable = Depends(get_chat_client)):
    """Turn a sentence into a validated workflow proposal. Saves nothing: the app shows it, the user confirms,
    then the existing POST /workflows creates it."""
    if over_limit(("brain", user_id)):
        raise HTTPException(429, {"code": "chat.slow_down", "message": "That is a lot of requests. Give it a minute."})
    creds = _credentials(db, user_id)
    try:
        with client_factory() as http:
            result = brain.propose(http, cfg, body.message, creds, lambda spec: _issues(spec, creds))
    except StepError as err:
        status = 503 if err.klass == "transient" else 400
        raise HTTPException(status, {"code": err.code, "message": err.message})
    return result


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=2000)
    proposal: dict
    answers: dict[str, str] = Field(default_factory=dict, max_length=40)


@router.put("/draft")
def save_draft(body: DraftIn, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    """Keeps the proposal the person is looking at, with the answers so far, so a refresh or another device picks it up."""
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO brain_drafts(user_id, message, proposal, answers) VALUES (:u, :m, CAST(:p AS jsonb), CAST(:a AS jsonb)) "
            "ON CONFLICT (user_id) DO UPDATE SET message=:m, proposal=CAST(:p AS jsonb), answers=CAST(:a AS jsonb), updated_at=now()"),
            {"u": user_id, "m": body.message, "p": json.dumps(body.proposal), "a": json.dumps(body.answers)})
    return {"ok": True}


@router.get("/draft")
def get_draft(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        row = c.execute(text("SELECT message, proposal, answers FROM brain_drafts WHERE user_id=:u"), {"u": user_id}).first()
    return {"draft": None if row is None else {"message": row.message, "proposal": row.proposal, "answers": row.answers}}


@router.delete("/draft")
def clear_draft(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.begin() as c:
        c.execute(text("DELETE FROM brain_drafts WHERE user_id=:u"), {"u": user_id})
    return {"ok": True}


@router.get("/templates")
def templates():
    """Ready-made workflows, with the choices each one offers (where to save, where to be told) and the follow-up questions."""
    return {"templates": [tpl.public(t) for t in tpl.TEMPLATES], "details": tpl.DETAILS,
            "sinks": list(tpl.SINKS), "notifies": list(tpl.NOTIFIES)}


class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, str] = Field(default_factory=dict, max_length=20)


@router.post("/templates/{template_id}/build")
def build_template(template_id: str, body: TemplateIn, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db),
                   cfg: Settings = Depends(get_settings)):
    """Builds the workflow straight from the template. No AI is asked, so the steps and sheet columns are always the same."""
    if any(len(v) > 600 for v in body.answers.values()):
        raise HTTPException(422, {"code": "template.too_long", "message": "One of the answers is too long."})
    try:
        spec = tpl.build_spec(template_id, body.answers, _credentials(db, user_id))
    except tpl.TemplateError as err:
        raise HTTPException(422, {"code": err.code, "message": err.message, **err.extra})
    return create_workflow(spec, user_id, db, cfg)


class FixIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: dict
    focus: str | None = Field(None, max_length=60)
    note: str | None = Field(None, max_length=600)


@router.post("/fix")
def fix(body: FixIn, user_id: UUID = Depends(real_account_only("Nora's live answers")), db: Engine = Depends(get_db),
        cfg: Settings = Depends(get_settings), client_factory: Callable = Depends(get_chat_client)):
    """Nora looks at the workflow the person is editing and proposes a corrected version. Saves nothing; the person reviews it."""
    if over_limit(("brain", user_id)):
        raise HTTPException(429, {"code": "chat.slow_down", "message": "That is a lot of requests. Give it a minute."})
    shown = json.dumps(body.spec, ensure_ascii=False)
    if len(shown) > 14000:
        raise HTTPException(413, {"code": "spec.too_big", "message": "This workflow is too big for me to fix in one go."})
    creds = _credentials(db, user_id)
    ask = ("Here is a workflow the person is editing, as JSON. Fix what is missing or wrong and return the whole corrected workflow. "
           "Keep everything that already works, and keep every value the person already filled in.\n"
           + (f"The person is stuck on the step with id '{body.focus}'.\n" if body.focus else "")
           + (f"What they said: {body.note}\n" if body.note else "") + f"<workflow>\n{shown}\n</workflow>")
    try:
        with client_factory() as http:
            return brain.propose(http, cfg, ask, creds, lambda spec: _issues(spec, creds))
    except StepError as err:
        raise HTTPException(503 if err.klass == "transient" else 400, {"code": err.code, "message": err.message})
