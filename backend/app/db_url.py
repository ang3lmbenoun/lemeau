from __future__ import annotations

import os

from sqlalchemy.engine import URL


def database_url() -> URL | str:
    """Build the Postgres URL from parts so passwords with @ : / % ! never break the URL.

    Uses POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB (+ POSTGRES_HOST, POSTGRES_PORT) when
    POSTGRES_PASSWORD is set. Otherwise falls back to a full DATABASE_URL (used by tests and hosts
    such as Render that hand out a single connection string).
    """
    if os.environ.get("POSTGRES_PASSWORD"):
        return URL.create(
            "postgresql+psycopg",
            username=os.environ.get("POSTGRES_USER", "lemeau"),
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ.get("POSTGRES_HOST", "localhost"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            database=os.environ.get("POSTGRES_DB", "lemeau"),
        )
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Set POSTGRES_PASSWORD (and POSTGRES_USER/POSTGRES_DB) or DATABASE_URL")
    # Render and Heroku hand out postgres:// or postgresql://; SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url
