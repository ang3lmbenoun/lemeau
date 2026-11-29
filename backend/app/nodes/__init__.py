from __future__ import annotations

from app.google_oauth import REF, google_access_token
from app.nodes.sheets import upsert_row

# Node types that have a real handler. The API refuses to activate a workflow that uses anything else.
IMPLEMENTED_NODES = {"gmail.new_message", "sheets.upsert_row"}


def build_handlers(db, crypto, cfg, http):
    def sheets_upsert(ctx):
        token = google_access_token(db, crypto, cfg, http, ctx.user_id, ctx.credential or REF)
        return upsert_row(http, token, ctx.params)

    return {"sheets.upsert_row": sheets_upsert}
