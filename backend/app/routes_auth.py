from __future__ import annotations

import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import COOKIE, MIN_PASSWORD, create_session, current_user, end_session, hash_password, throttle, verify_password, _token_from
from app.config import Settings, get_settings
from app.routes_oauth import get_db

router = APIRouter(prefix="/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str


def _email(raw: str) -> str:
    e = raw.strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e):
        raise HTTPException(422, {"code": "auth.bad_email", "message": "That email address does not look right."})
    return e


def _issue(response: Response, db: Engine, cfg: Settings, user_id: UUID, email: str) -> dict:
    token = create_session(db, user_id, cfg.lemeau_session_days)
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=cfg.lemeau_cookie_secure,
                        max_age=cfg.lemeau_session_days * 86400, path="/")
    return {"user": {"id": str(user_id), "email": email}, "token": token}


@router.post("/register")
def register(body: Credentials, response: Response, db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    if not cfg.lemeau_allow_signup:
        raise HTTPException(403, {"code": "auth.signup_closed", "message": "Sign-up is closed on this Lemeau."})
    email = _email(body.email)
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(422, {"code": "auth.weak_password", "message": f"Use at least {MIN_PASSWORD} characters."})
    with db.begin() as c:
        row = c.execute(text("SELECT id, password_hash FROM users WHERE lower(email)=:e FOR UPDATE"), {"e": email}).first()
        if row and row.password_hash:
            raise HTTPException(409, {"code": "auth.email_taken", "message": "That email already has an account."})
        if row:   # owner row created by the Google connect flow before any password existed
            c.execute(text("UPDATE users SET password_hash=:h WHERE id=:i"), {"h": hash_password(body.password), "i": row.id})
            uid = row.id
        else:
            uid = c.execute(text("INSERT INTO users(email, password_hash) VALUES (:e, :h) RETURNING id"),
                            {"e": email, "h": hash_password(body.password)}).scalar()
    return _issue(response, db, cfg, uid, email)


@router.post("/login")
def login(body: Credentials, response: Response, db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    email = body.email.strip().lower()
    wait = throttle.retry_after(email)
    if wait:
        raise HTTPException(429, {"code": "auth.too_many_attempts", "message": "Too many tries. Wait a few minutes."},
                            headers={"Retry-After": str(wait)})
    with db.connect() as c:
        row = c.execute(text("SELECT id, email, password_hash FROM users WHERE lower(email)=:e"), {"e": email}).first()
    if not verify_password(body.password, row.password_hash if row else None):
        throttle.fail(email)
        raise HTTPException(401, {"code": "auth.bad_login", "message": "Email or password is not right."})
    throttle.clear(email)
    return _issue(response, db, cfg, row.id, row.email)


@router.post("/logout")
def logout(request: Request, response: Response, db: Engine = Depends(get_db)):
    token = _token_from(request)
    if token:
        end_session(db, token)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        email = c.execute(text("SELECT email FROM users WHERE id=:i"), {"i": user_id}).scalar()
    return {"id": str(user_id), "email": email}
