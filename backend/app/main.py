from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import create_engine, text

from app.config import settings

app = FastAPI(title="Lemeau API", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/db")
def health_db() -> dict:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "db": "up"}
