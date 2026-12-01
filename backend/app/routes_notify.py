from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import current_user
from app.config import Settings, get_settings
from app.mailer import make_sender
from app.routes_oauth import get_db

router = APIRouter()


@router.get("/notifications")
def list_notifications(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT id, workflow_id, run_id, title, body, action, app, created_at, read_at FROM notifications "
            "WHERE user_id=:u ORDER BY created_at DESC LIMIT 30"), {"u": user_id}).mappings().all()
    items = [{**r, "id": str(r["id"]), "workflow_id": str(r["workflow_id"]) if r["workflow_id"] else None,
              "run_id": str(r["run_id"]) if r["run_id"] else None} for r in rows]
    return {"items": items, "unread": sum(1 for i in items if i["read_at"] is None), "email_enabled": make_sender(cfg) is not None}


@router.post("/notifications/{nid}/read")
def read_one(nid: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.begin() as c:
        n = c.execute(text("UPDATE notifications SET read_at=COALESCE(read_at, now()) WHERE id=:i AND user_id=:u"), {"i": nid, "u": user_id}).rowcount
    if not n:
        raise HTTPException(404, {"code": "notification.not_found"})
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.begin() as c:
        c.execute(text("UPDATE notifications SET read_at=now() WHERE user_id=:u AND read_at IS NULL"), {"u": user_id})
    return {"ok": True}
