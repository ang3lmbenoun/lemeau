from __future__ import annotations

from functools import lru_cache

import httpx
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app import google_oauth as g
from app.config import Settings, get_settings
from app.db_url import database_url
from app.security import Crypto

router = APIRouter()


@lru_cache
def _engine() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True)


def get_db() -> Engine:
    return _engine()


def _user(request: Request, db: Engine = Depends(get_db)) -> UUID:
    from app.auth import current_user       # imported here: app.auth imports get_db from this module
    return current_user(request, db)


def _signed_in(request: Request, db: Engine) -> UUID | None:
    try:
        return _user(request, db)
    except HTTPException:
        return None


def get_http():
    with httpx.Client(timeout=15) as client:
        yield client


def get_crypto(cfg: Settings = Depends(get_settings)) -> Crypto:
    return Crypto(cfg.secret_enc_key, cfg.secret_enc_key_id)


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    html = (f"<!doctype html><meta charset=utf-8><title>{title}</title>"
            "<body style='font-family:system-ui;max-width:34rem;margin:4rem auto;line-height:1.5'>"
            f"<h1 style='font-size:1.4rem'>{title}</h1><p>{body}</p></body>")
    return HTMLResponse(html, status_code=status)


def _guest_blocked(request: Request, db: Engine = Depends(get_db)) -> UUID:
    from app.demo import is_guest
    uid = _user(request, db)
    if is_guest(db, uid):
        raise HTTPException(403, {"code": "demo.not_in_demo", "message": "Connecting apps is switched off in the demo. Create a free account to connect your own."})
    return uid


@router.get("/oauth/google/start")
def google_start(request: Request, cfg: Settings = Depends(get_settings), crypto: Crypto = Depends(get_crypto), db: Engine = Depends(get_db)):
    uid = _signed_in(request, db)
    if uid is None:
        return _page("Sign in to Lemeau first", "Open Lemeau, sign in, then use Connections to connect Google.", 401)
    from app.demo import is_guest
    if is_guest(db, uid):
        return _page("Not in the demo", "Connecting Google is switched off in the demo. Create a free account to connect your own.", 403)
    if not cfg.google_client_id or not cfg.google_client_secret:
        return _page("Google is not set up", "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to your .env file, then restart the API.", 500)
    return RedirectResponse(g.build_auth_url(cfg, crypto.make_state()), status_code=302)


@router.get("/oauth/google/callback")
def google_callback(request: Request, code: str | None = Query(None), state: str | None = Query(None), error: str | None = Query(None),
                    cfg: Settings = Depends(get_settings), crypto: Crypto = Depends(get_crypto),
                    db: Engine = Depends(get_db), http: httpx.Client = Depends(get_http)):
    user_id = _signed_in(request, db)
    if user_id is None:
        return _page("Sign in to Lemeau first", "Open Lemeau, sign in, then connect Google again.", 401)
    if error:
        return _page("Google was not connected", "You cancelled, or Google declined the request. Open /oauth/google/start to try again.", 400)
    if not state or not crypto.verify_state(state):
        return _page("That sign-in link expired", "Open /oauth/google/start to begin again.", 400)
    if not code:
        return _page("Google did not send a code", "Open /oauth/google/start to try again.", 400)
    try:
        tokens = g.exchange_code(http, cfg, code)
        g.store_credential(db, crypto, cfg, user_id, tokens)
    except g.OAuthError as exc:
        return _page("Google was not connected", str(exc), 400)
    label = g.email_from_id_token(tokens.get("id_token")) or "your Google account"
    return _page("Google connected", f"Lemeau can now read mail and use sheets for {label}. You can close this tab.")


@router.get("/credentials")
def list_credentials(user_id: UUID = Depends(_user), db: Engine = Depends(get_db)):
    """Connection health only. Secrets are never returned."""
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT ref, provider, account_label, status, expires_at, refresh_token_issued_at, last_verified_at "
            "FROM credentials WHERE user_id=:u ORDER BY ref"), {"u": user_id}).mappings().all()
    return [dict(r) for r in rows]


@router.post("/credentials/slack/connect")
def slack_connect(user_id: UUID = Depends(_guest_blocked), cfg: Settings = Depends(get_settings), crypto: Crypto = Depends(get_crypto),
                  db: Engine = Depends(get_db), http: httpx.Client = Depends(get_http)):
    """Check SLACK_BOT_TOKEN from .env against Slack and store it encrypted."""
    from fastapi import HTTPException
    from app.engine.errors import StepError
    from app.nodes.slack import connect_from_env
    try:
        return connect_from_env(db, crypto, cfg, http, user_id)
    except StepError as err:
        raise HTTPException(400, {"code": err.code, "message": err.message})

