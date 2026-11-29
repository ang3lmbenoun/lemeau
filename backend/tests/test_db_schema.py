import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def seed(conn):
    uid = conn.execute(text("INSERT INTO users(email) VALUES (:e) RETURNING id"), {"e": f"{uuid.uuid4()}@x.io"}).scalar()
    wid = conn.execute(text("INSERT INTO workflows(user_id, name) VALUES (:u, 'w') RETURNING id"), {"u": uid}).scalar()
    vid = conn.execute(text(
        "INSERT INTO workflow_versions(workflow_id, version, spec, spec_hash) VALUES (:w, 1, '{}', 'h') RETURNING id"),
        {"w": wid}).scalar()
    return uid, wid, vid


def event(conn, wid, key="m1"):
    return conn.execute(text(
        "INSERT INTO trigger_events(workflow_id, event_key, payload) VALUES (:w, :k, '{}') RETURNING id"),
        {"w": wid, "k": key}).scalar()


def run(conn, wid, vid, eid, mode="live"):
    return conn.execute(text(
        "INSERT INTO runs(workflow_id, version_id, trigger_event_id, mode) VALUES (:w, :v, :e, :m) RETURNING id"),
        {"w": wid, "v": vid, "e": eid, "m": mode}).scalar()


def step(conn, rid, step_id, attempt, status, key=None, simulated=False):
    conn.execute(text(
        "INSERT INTO run_steps(run_id, step_id, attempt, status, idempotency_key, simulated) "
        "VALUES (:r, :s, :a, :st, :k, :sim)"),
        {"r": rid, "s": step_id, "a": attempt, "st": status, "k": key, "sim": simulated})


def test_tables_exist(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        names = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))}
    assert {"users", "credentials", "workflows", "workflow_versions", "trigger_events", "runs", "run_steps"} <= names


def test_same_trigger_event_twice_is_rejected(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        _, wid, _ = seed(c)
        event(c, wid, "m1")
        with pytest.raises(IntegrityError):
            event(c, wid, "m1")


def test_one_live_run_per_event_but_rehearsal_may_replay(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        _, wid, vid = seed(c)
        eid = event(c, wid)
        run(c, wid, vid, eid, "live")
        run(c, wid, vid, eid, "rehearsal")
        with pytest.raises(IntegrityError):
            run(c, wid, vid, eid, "live")


def test_effect_idempotency_key_succeeds_once(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        _, wid, vid = seed(c)
        r1 = run(c, wid, vid, event(c, wid, "m1"))
        step(c, r1, "sheet_append", 1, "failed", key="k1")           # failed attempt with same key is fine
        step(c, r1, "sheet_append", 2, "succeeded", key="k1")
        step(c, r1, "sheet_append_rehearsal", 1, "succeeded", key="k1", simulated=True)  # simulated is exempt
        r2 = run(c, wid, vid, event(c, wid, "m2"))
        with pytest.raises(IntegrityError):
            step(c, r2, "sheet_append", 1, "succeeded", key="k1")      # a second real success is blocked


def test_attempt_is_unique_per_step(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        _, wid, vid = seed(c)
        r = run(c, wid, vid, event(c, wid))
        step(c, r, "a", 1, "running")
        with pytest.raises(IntegrityError):
            step(c, r, "a", 1, "running")


def test_status_values_are_checked(migrated):
    engine, _ = migrated
    with engine.connect() as c:
        _, wid, vid = seed(c)
        eid = event(c, wid)
        with pytest.raises(IntegrityError):
            c.execute(text("UPDATE workflows SET status='banana' WHERE id=:w"), {"w": wid})
        c.rollback()


def test_downgrade_and_upgrade_again(migrated):
    engine, cfg = migrated
    command.downgrade(cfg, "base")
    with engine.connect() as c:
        left = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'"))}
    assert left == set()
    command.upgrade(cfg, "head")
