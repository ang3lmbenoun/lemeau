from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.engine import Engine

from app import google_oauth as g
from app.auth import current_user
from app.demo import real_account_only
from app.config import Settings, get_settings
from app.engine.errors import StepError
from app.nodes import llm
from app.routes_oauth import get_crypto, get_db, get_http
from app.security import Crypto

router = APIRouter()


class LlmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(pattern=r"^(claude|chatgpt|gemini|other)$")
    api_key: SecretStr = Field(min_length=8, max_length=400)
    base_url: str | None = Field(None, max_length=300)
    model: str | None = Field(None, max_length=120)


@router.post("/connections/llm/check")
def llm_check(body: LlmIn, _user=Depends(real_account_only("Connecting your own AI model")), http: httpx.Client = Depends(get_http)):
    """Proves the key works by listing the provider's models. Spends no tokens and stores nothing."""
    try:
        return {"ok": True, "models": llm.list_models(http, body.provider, body.api_key.get_secret_value(), body.base_url)}
    except StepError as err:
        raise HTTPException(400, {"code": err.code, "message": err.message})


@router.post("/connections/llm")
def llm_save(body: LlmIn, user_id=Depends(current_user), cfg: Settings = Depends(get_settings), crypto: Crypto = Depends(get_crypto),
             db: Engine = Depends(get_db), http: httpx.Client = Depends(get_http)):
    key = body.api_key.get_secret_value()
    try:
        models = llm.list_models(http, body.provider, key, body.base_url)
        model = body.model or (models[0] if models else "")
        if not model:
            raise StepError("llm.no_model", "permanent", "Pick a model to use.")
        return llm.save(db, crypto, user_id, body.provider, key, model, body.base_url)
    except StepError as err:
        raise HTTPException(400, {"code": err.code, "message": err.message})
