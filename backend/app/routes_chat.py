from __future__ import annotations

import json
import threading
import time
from collections import defaultdict, deque
from typing import Callable
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import current_user
from app.demo import real_account_only
from app.chat import MAX_HISTORY, MAX_MESSAGE_CHARS, converse
from app.config import Settings, get_settings
from app.engine.errors import StepError
from app.routes_companion import load_profile
from app.routes_oauth import get_db

router = APIRouter(prefix="/chat")
_lock = threading.Lock()
_sent: dict = defaultdict(deque)
LIMIT, WINDOW_S = 20, 60       # per user; keeps a free AI tier from being burned by one runaway tab


def over_limit(user_id, now: float | None = None) -> bool:
    now = now or time.time()
    with _lock:
        q = _sent[user_id]
        while q and now - q[0] > WINDOW_S:
            q.popleft()
        if len(q) >= LIMIT:
            return True
        q.append(now)
        return False


def get_chat_client() -> Callable[[], httpx.Client]:
    return lambda: httpx.Client(timeout=httpx.Timeout(60, connect=10))


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    thread_id: str = Field("main", pattern=r"^[a-z0-9_-]{1,40}$")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _history(db: Engine, user_id: UUID, thread: str, limit: int) -> list[dict]:
    with db.connect() as c:
        rows = c.execute(text("SELECT role, content FROM (SELECT role, content, created_at FROM messages "
                              "WHERE user_id=:u AND thread_id=:t AND role IN ('user','assistant') "
                              "ORDER BY created_at DESC LIMIT :n) x ORDER BY created_at"),
                         {"u": user_id, "t": thread, "n": limit}).all()
    return [{"role": r.role, "content": r.content} for r in rows]


def _save(db: Engine, user_id: UUID, thread: str, role: str, content: str, payload: dict | None = None) -> None:
    with db.begin() as c:
        c.execute(text("INSERT INTO messages(user_id, thread_id, role, content, payload) VALUES (:u, :t, :r, :c, CAST(:p AS jsonb))"),
                  {"u": user_id, "t": thread, "r": role, "c": content, "p": json.dumps(payload or {})})


@router.post("")
def chat(body: ChatIn, user_id: UUID = Depends(real_account_only("Chatting with Nora")), db: Engine = Depends(get_db),
         cfg: Settings = Depends(get_settings), client_factory: Callable = Depends(get_chat_client)):
    with db.connect() as c:
        row = c.execute(text("SELECT name, tone, emoji, generation, tone_notes FROM companions WHERE user_id=:u"), {"u": user_id}).first()
    if row is None:
        raise HTTPException(409, {"code": "companion.missing", "message": "Create your companion first."})
    if over_limit(user_id):
        raise HTTPException(429, {"code": "chat.slow_down", "message": "That is a lot of messages. Give it a minute."})
    companion = {"name": row.name, "tone": row.tone, "emoji": row.emoji, "generation": row.generation, "tone_notes": row.tone_notes}
    profile = load_profile(db, user_id)
    history = _history(db, user_id, body.thread_id, MAX_HISTORY)
    _save(db, user_id, body.thread_id, "user", body.message)

    def events():
        try:
            with client_factory() as http:
                for ev in converse(http, cfg, companion, profile, history, body.message):
                    if ev["event"] == "done":
                        _save(db, user_id, body.thread_id, "assistant", ev["data"]["text"],
                              {"state": "idle", "model": ev["data"]["model"]})
                        yield _sse("done", {"state": "idle", "model": ev["data"]["model"]})
                    else:
                        yield _sse(ev["event"], ev["data"])
        except StepError as err:
            yield _sse("error", {"code": err.code, "message": err.message, "state": "worried"})
        except Exception:
            yield _sse("error", {"code": "chat.failed", "message": "Something went wrong on my side.", "state": "worried"})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/threads")
def threads(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    """One row per past chat, newest first. The title is the first thing the user said."""
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT thread_id, MAX(created_at) AS last_at, COUNT(*) AS n, "
            "(array_agg(content ORDER BY created_at) FILTER (WHERE role='user'))[1] AS first_msg "
            "FROM messages WHERE user_id=:u AND role IN ('user','assistant') "
            "GROUP BY thread_id ORDER BY MAX(created_at) DESC LIMIT 50"), {"u": user_id}).all()
    return {"threads": [{"id": r.thread_id, "title": (r.first_msg or "New chat")[:60], "last_at": r.last_at.isoformat(), "count": r.n}
                        for r in rows]}


@router.get("/history")
def history(thread_id: str = "main", limit: int = 50, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    return {"messages": _history(db, user_id, thread_id, min(max(limit, 1), 200))}
