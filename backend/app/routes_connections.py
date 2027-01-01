"""Connect an app by pasting its key. The key is checked against the app, stored encrypted, and never returned."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Engine

from app import connections
from app.auth import current_user
from app.demo import real_account_only
from app.engine.errors import StepError
from app.routes_oauth import get_crypto, get_db, get_http
from app.security import Crypto

router = APIRouter(prefix="/connections")


class KeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, str] = Field(max_length=4)


def _provider(provider: str) -> connections.Provider:
    p = connections.PROVIDERS.get(provider)
    if p is None:
        raise HTTPException(404, {"code": "connection.unknown", "message": "Lemeau cannot connect that app yet."})
    return p


def _values(p: connections.Provider, body: KeyIn) -> dict:
    extra = set(body.values) - {f.key for f in p.fields}
    if extra or any(len(v) > 600 for v in body.values.values()):
        raise HTTPException(422, {"code": "connection.bad_form", "message": "That form does not match this app."})
    return body.values


@router.get("/providers")
def providers(_user=Depends(current_user)):
    """What each app needs and how to get it. Safe to show: it holds no secrets."""
    return {"providers": [connections.public(p) for p in connections.PROVIDERS.values()]}


@router.post("/{provider}/check")
def check(provider: str, body: KeyIn, _user=Depends(real_account_only("Connecting your own apps")),
          http: httpx.Client = Depends(get_http)):
    """Proves the key works with the app. Stores nothing."""
    p = _provider(provider)
    try:
        return {"ok": True, "account_label": connections.check(http, p.id, _values(p, body))}
    except StepError as err:
        raise HTTPException(400, {"code": err.code, "message": err.message})


@router.post("/{provider}")
def save(provider: str, body: KeyIn, user_id=Depends(real_account_only("Connecting your own apps")),
         crypto: Crypto = Depends(get_crypto), db: Engine = Depends(get_db), http: httpx.Client = Depends(get_http)):
    p = _provider(provider)
    values = _values(p, body)
    try:
        label = connections.check(http, p.id, values)
    except StepError as err:
        raise HTTPException(400, {"code": err.code, "message": err.message})
    return connections.save(db, crypto, user_id, p.id, values, label)
