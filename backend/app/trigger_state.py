from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine


def get_state(db: Engine, workflow_id: UUID) -> dict:
    with db.connect() as c:
        row = c.execute(text("SELECT state FROM trigger_state WHERE workflow_id=:w"), {"w": workflow_id}).first()
    return dict(row[0]) if row else {}


def save_state(db: Engine, workflow_id: UUID, patch: dict) -> None:
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO trigger_state(workflow_id, state) VALUES (:w, CAST(:p AS jsonb)) "
            "ON CONFLICT (workflow_id) DO UPDATE SET state = trigger_state.state || EXCLUDED.state, updated_at = now()"),
            {"w": workflow_id, "p": json.dumps(patch)})
