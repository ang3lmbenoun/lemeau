from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app import demo
from app.auth import current_user
from app.routes_oauth import get_db

router = APIRouter()


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=3, max_length=2000)
    page: str | None = Field(None, max_length=80)


@router.post("/feedback", status_code=201)
def send_feedback(body: FeedbackIn, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    """One message from a signed-in person (guests included). Stored for the owner to read; nothing is emailed."""
    with db.begin() as c:
        c.execute(text("INSERT INTO feedback(user_id, is_guest, message, page) VALUES (:u, :g, :m, :p)"),
                  {"u": user_id, "g": demo.is_guest(db, user_id), "m": body.message.strip(), "p": body.page})
    return {"ok": True}
