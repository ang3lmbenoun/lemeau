from types import SimpleNamespace
from uuid import uuid4

import app.nodes as nodes


def test_flag_forces_refresh_in_sheets_steps_only_when_on(monkeypatch):
    seen = []
    monkeypatch.setattr(nodes, "google_access_token", lambda *a, **k: seen.append(k.get("force_refresh")) or "tok")
    monkeypatch.setattr(nodes, "upsert_row", lambda http, tok, params: {"action": "updated", "row": 1})
    ctx = SimpleNamespace(user_id=uuid4(), credential="cred_google_main", params={})
    for flag in (False, True):
        h = nodes.build_handlers(None, None, SimpleNamespace(lemeau_debug_force_refresh_in_steps=flag), None)
        h["sheets.upsert_row"](ctx)
    assert seen == [False, True]
