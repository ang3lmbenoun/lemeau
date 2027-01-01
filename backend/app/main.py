from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import create_engine, text

from app.db_url import database_url
from app.routes_auth import router as auth_router
from app.routes_chat import router as chat_router
from app.routes_brain import router as brain_router
from app.routes_companion import router as companion_router
from app.routes_llm import router as llm_router
from app.routes_connections import router as connections_router
from app.routes_oauth import router as oauth_router
from app.routes_workflows import router as workflows_router
from app.routes_feedback import router as feedback_router

app = FastAPI(title="Lemeau API", version="0.1.0")
app.include_router(oauth_router)
from app.routes_notify import router as notify_router
app.include_router(notify_router)
app.include_router(auth_router)
app.include_router(companion_router)
app.include_router(chat_router)
app.include_router(brain_router)
app.include_router(llm_router)
app.include_router(connections_router)
app.include_router(workflows_router)
app.include_router(feedback_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/db")
def health_db() -> dict:
    engine = create_engine(database_url(), pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "db": "up"}
