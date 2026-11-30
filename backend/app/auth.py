"""Password login with server-side sessions. Passwords use scrypt (stdlib); tokens are stored only as hashes."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.config import Settings, get_settings
from app.routes_oauth import get_db

COOKIE = "lemeau_session"
MIN_PASSWORD = 10
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: str | None) -> bool:
    """Always does one scrypt run, so an unknown email takes as long as a wrong password."""
    if not stored:
        hashlib.scrypt(password.encode(), salt=b"\0" * 16, n=_N, r=_R, p=_P, dklen=32)
        return False
    try:
        _, n, r, p, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, base64.b64decode(dk))
    except Exception:
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Engine, user_id: UUID, days: int, now: datetime | None = None) -> str:
    token = secrets.token_urlsafe(32)
    now = now or datetime.now(timezone.utc)
    with db.begin() as c:
        c.execute(text("DELETE FROM sessions WHERE expires_at < :n"), {"n": now})
        c.execute(text("INSERT INTO sessions(token_hash, user_id, expires_at) VALUES (:h, :u, :e)"),
                  {"h": token_hash(token), "u": user_id, "e": now + timedelta(days=days)})
    return token


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(COOKIE)


def current_user(request: Request, db: Engine = Depends(get_db)) -> UUID:
    token = _token_from(request)
    if token:
        with db.connect() as c:
            uid = c.execute(text("SELECT user_id FROM sessions WHERE token_hash=:h AND expires_at > now()"),
                            {"h": token_hash(token)}).scalar()
        if uid:
            return uid
    raise HTTPException(401, {"code": "auth.required", "message": "Please sign in."})


def end_session(db: Engine, token: str) -> None:
    with db.begin() as c:
        c.execute(text("DELETE FROM sessions WHERE token_hash=:h"), {"h": token_hash(token)})


class LoginThrottle:
    """In-memory: 5 failures per email in 15 minutes lock that email for the rest of the window. Resets on restart."""

    def __init__(self, limit: int = 5, window_s: int = 900):
        self.limit, self.window_s = limit, window_s
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, email: str, now: float) -> list[float]:
        fresh = [t for t in self._fails.get(email, []) if now - t < self.window_s]
        self._fails[email] = fresh
        return fresh

    def retry_after(self, email: str, now: float | None = None) -> int:
        now = now or time.time()
        with self._lock:
            fresh = self._recent(email, now)
            return int(self.window_s - (now - fresh[0])) + 1 if len(fresh) >= self.limit else 0

    def fail(self, email: str, now: float | None = None) -> None:
        now = now or time.time()
        with self._lock:
            self._recent(email, now).append(now)

    def clear(self, email: str | None = None) -> None:
        with self._lock:
            self._fails.pop(email, None) if email else self._fails.clear()


throttle = LoginThrottle()
