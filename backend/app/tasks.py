"""Celery entry points. Thin on purpose: all behaviour lives in RunEngine and the node modules."""
from __future__ import annotations

import logging
import os
import socket
from datetime import datetime, timezone
from functools import lru_cache

import httpx
from sqlalchemy import create_engine, text

from app.celery_app import celery_app
from app.config import get_settings
from app.db_url import database_url
from app.engine.errors import StepError
from app.engine.runner import RunEngine
from app.google_oauth import REF, make_refresher
from app.nodes import build_handlers
from app.nodes.gmail import due, poll_gmail
from app.security import Crypto
from app.spec import WorkflowSpec
from app.trigger_state import get_state, save_state

log = logging.getLogger("lemeau.tasks")
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
MAX_RUNS_PER_TICK = 20


@lru_cache
def _ctx():
    cfg = get_settings()
    db = create_engine(database_url(), pool_pre_ping=True)
    transport = httpx.HTTPTransport()
    if cfg.lemeau_debug_sheets_429_count:
        from app.debug_faults import Fail429Transport
        transport = Fail429Transport(transport, "sheets.googleapis.com", cfg.lemeau_debug_sheets_429_count)
    http = httpx.Client(timeout=20, transport=transport)
    crypto = Crypto(cfg.secret_enc_key, cfg.secret_enc_key_id)
    engine = RunEngine(db, build_handlers(db, crypto, cfg, http), refresh_credential=make_refresher(db, crypto, cfg, http),
                       lease_s=cfg.lemeau_lease_s, debug_step_delay_s=cfg.lemeau_debug_step_delay_s,
                       debug_before_step_delay_s=cfg.lemeau_debug_before_step_delay_s)
    return cfg, db, http, crypto, engine


@celery_app.task(name="lemeau.work_runs")
def work_runs() -> int:
    _, _, _, _, engine = _ctx()
    done = 0
    while done < MAX_RUNS_PER_TICK and engine.work_once(WORKER_ID):
        done += 1
    return done


@celery_app.task(name="lemeau.poll_triggers")
def poll_triggers() -> int:
    cfg, db, http, crypto, engine = _ctx()
    now = datetime.now(timezone.utc)
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT w.id, w.user_id, v.spec FROM workflows w JOIN workflow_versions v ON v.id = w.current_version_id "
            "WHERE w.status = 'active'")).all()
    polled = 0
    for wf_id, user_id, spec_json in rows:
        spec = WorkflowSpec.model_validate(spec_json)
        if spec.trigger.type != "gmail.new_message":
            continue
        state = get_state(db, wf_id)
        if not due(spec, state, now):
            continue
        polled += 1
        try:
            try:
                poll_gmail(db, crypto, cfg, http, engine, wf_id, user_id, spec, now=now)
            except StepError as err:
                if err.klass != "auth":
                    raise
                # Google rejected the token: refresh once and try again. A revoked grant fails here with
                # google.invalid_grant and marks the connection needs_reconnect.
                engine.refresh_credential(user_id, spec.trigger.credential or REF)
                poll_gmail(db, crypto, cfg, http, engine, wf_id, user_id, spec, now=now)
        except StepError as err:
            # cursor stays put, so the next poll covers the gap. Record the failure so the UI can say why.
            save_state(db, wf_id, {"last_attempt_at": now.isoformat(),
                                   "last_error": {"code": err.code, "message": err.message, "at": now.isoformat()}})
            log.warning("event=gmail_poll_failed workflow_id=%s code=%s", wf_id, err.code)
        else:
            save_state(db, wf_id, {"last_attempt_at": now.isoformat()})
    return polled


@celery_app.task(name="lemeau.notify_failures")
def notify_failures() -> int:
    from app import notify
    from app.mailer import make_sender
    cfg, db, _, _, _ = _ctx()
    return notify.scan(db, make_sender(cfg))
