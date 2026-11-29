import pytest
from sqlalchemy import text

from app.engine import LostLease, StepError
from tests.engine_helpers import (FakeClock, SimulatedCrash, World, make_engine, payload, run_row, run_until_done,
                                  seed, spec_with, steps)


@pytest.fixture
def env(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    ids = seed(db, wf1)
    engine = make_engine(db, world, clock)
    return type("Env", (), dict(db=db, world=world, clock=clock, ids=ids, engine=engine, wf1=wf1))


def go(env, p=None, **kw):
    rid = env.engine.ingest(env.ids["workflow_id"], p or payload(), **kw)
    return rid


# ---------------------------------------------------------------- happy path and dedupe
def test_happy_path_one_row_one_message(env):
    rid = go(env)
    assert run_until_done(env.engine, env.clock, env.db, rid) == "succeeded"
    assert list(env.world.sheet_rows) == ["m1"]
    assert env.world.sheet_rows["m1"][1] == "sarah@creative.co"
    assert len(env.world.slack_sent) == 1
    assert "Northwind Analytics" in next(iter(env.world.slack_sent.values()))
    assert {s["step_id"]: s["status"] for s in steps(env.db, rid)} == {
        "extract": "succeeded", "sheet_append": "succeeded", "slack_ping": "succeeded"}
    r = run_row(env.db, rid)
    assert r["lease_owner"] is None and r["lease_until"] is None


def test_same_email_twice_is_one_run(env):
    first = go(env)
    assert go(env) is None
    run_until_done(env.engine, env.clock, env.db, first)
    assert go(env) is None                                           # still deduped after it finished
    with env.db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM trigger_events")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM runs")).scalar() == 1
    assert len(env.world.sheet_rows) == 1 and len(env.world.slack_sent) == 1


def test_event_key_comes_from_the_spec(env):
    from app.spec import WorkflowSpec
    assert env.engine.compute_event_key(WorkflowSpec.model_validate(env.wf1), payload("abc")) == "abc"


def test_same_message_under_a_new_event_reuses_step_results(env):
    first = go(env)
    run_until_done(env.engine, env.clock, env.db, first)
    calls = (env.world.sheet_calls, env.world.slack_calls)
    second = go(env, event_key="m1-replayed")                        # a different event for the same email
    assert run_until_done(env.engine, env.clock, env.db, second) == "succeeded"
    assert (env.world.sheet_calls, env.world.slack_calls) == calls   # effects not repeated
    assert [s["status"] for s in steps(env.db, second, "sheet_append")] == ["skipped"]
    assert len(env.world.sheet_rows) == 1 and len(env.world.slack_sent) == 1


# ---------------------------------------------------------------- crash safety
def test_worker_dies_after_sheet_write_run_resumes_without_duplicates(env):
    rid = go(env)
    env.world.sheet_crash_once = True
    with pytest.raises(SimulatedCrash):
        env.engine.work_once("A")
    assert run_row(env.db, rid)["status"] == "running"
    assert env.engine.work_once("B") is None                         # lease still valid: nobody steals it
    env.clock.advance(61)                                            # lease expires
    assert env.engine.work_once("B") == rid
    assert run_row(env.db, rid)["status"] == "succeeded"
    assert list(env.world.sheet_rows) == ["m1"] and len(env.world.slack_sent) == 1
    assert env.world.extract_calls == 1                              # earlier step was not redone
    sheet = steps(env.db, rid, "sheet_append")
    assert [(s["attempt"], s["status"], s["error_code"]) for s in sheet] == [
        (1, "failed", "engine.worker_lost"), (2, "succeeded", None)]
    assert run_row(env.db, rid)["claim_count"] == 2


def test_worker_dies_after_slack_post_no_duplicate_message(env):
    rid = go(env)
    env.world.slack_crash_once = True
    with pytest.raises(SimulatedCrash):
        env.engine.work_once("A")
    env.clock.advance(61)
    env.engine.work_once("B")
    assert run_row(env.db, rid)["status"] == "succeeded"
    assert len(env.world.slack_sent) == 1 and env.world.slack_calls == 2
    assert len(steps(env.db, rid, "sheet_append")) == 1              # sheet had already been recorded


def test_run_that_keeps_killing_workers_fails_instead_of_hanging(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    world.sheet_always_crash = True
    ids = seed(db, wf1)
    engine = make_engine(db, world, clock, max_claims=3)
    rid = engine.ingest(ids["workflow_id"], payload())
    for worker in ("A", "B", "C"):
        with pytest.raises(SimulatedCrash):
            engine.work_once(worker)
        clock.advance(61)
    assert engine.work_once("D") is None
    r = run_row(db, rid)
    assert r["status"] == "failed" and r["error_code"] == "engine.crash_loop"


def test_worker_that_lost_its_lease_cannot_write(env):
    rid = go(env)
    assert env.engine.claim("A") == rid
    with env.db.begin() as c:
        c.execute(text("UPDATE runs SET lease_owner='B' WHERE id=:r"), {"r": rid})
    with pytest.raises(LostLease):
        env.engine._execute(rid, "A")
    assert steps(env.db, rid) == []


def test_slow_worker_is_fenced_out_after_another_worker_takes_over(env):
    rid = go(env)

    def takeover():
        env.clock.advance(61)                      # worker A's lease expires while its handler is still running
        assert env.engine.work_once("B") == rid    # worker B claims the run and finishes it

    env.world.slack_hook = takeover
    env.engine.work_once("A")                      # A's late write must be rejected, not applied
    assert run_row(env.db, rid)["status"] == "succeeded"
    assert run_row(env.db, rid)["claim_count"] == 2
    slack = steps(env.db, rid, "slack_ping")
    assert [(s["attempt"], s["status"]) for s in slack] == [(1, "failed"), (2, "succeeded")]
    assert slack[0]["error_code"] == "engine.worker_lost"
    assert len(env.world.slack_sent) == 1 and len(env.world.sheet_rows) == 1


# ---------------------------------------------------------------- retries by error class
def test_429_retries_with_backoff_and_attempts_are_visible(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("http.429", "transient", "slow down", retry_after=3),
                              StepError("http.429", "transient", "slow down", retry_after=3)]
    env.engine.work_once("w1")
    assert run_row(env.db, rid)["status"] == "queued"
    assert env.engine.work_once("w1") is None                        # not due yet
    env.clock.advance(3)
    env.engine.work_once("w1")
    env.clock.advance(3)
    env.engine.work_once("w1")
    assert run_row(env.db, rid)["status"] == "succeeded"
    sheet = steps(env.db, rid, "sheet_append")
    assert [(s["attempt"], s["status"], s["error_code"]) for s in sheet] == [
        (1, "retrying", "http.429"), (2, "retrying", "http.429"), (3, "succeeded", None)]
    assert len(env.world.sheet_rows) == 1 and len(env.world.slack_sent) == 1


def test_429_forever_ends_failed_not_looping(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("http.429", "transient") for _ in range(20)]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "failed"
    r = run_row(env.db, rid)
    assert r["error_code"] == "http.429" and r["error_facts"]["retried"] is True
    assert len(steps(env.db, rid, "sheet_append")) == 6              # first try + max 5 retries
    assert env.world.slack_sent == {}


def test_permanent_error_fails_without_retry(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("sheets.bad_request", "permanent", "bad range")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "failed"
    assert len(steps(env.db, rid, "sheet_append")) == 1


def test_unknown_error_gets_exactly_one_retry(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("weird", "unknown"), StepError("weird", "unknown")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "failed"
    assert len(steps(env.db, rid, "sheet_append")) == 2


def test_unknown_error_then_success(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("weird", "unknown")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "succeeded"


def test_a_bug_in_a_handler_does_not_crash_the_worker(env):
    rid = go(env)
    env.world.sheet_errors = [ValueError("boom"), ValueError("boom")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "failed"
    assert run_row(env.db, rid)["error_code"] == "engine.unexpected"


# ---------------------------------------------------------------- needs the user
def test_revoked_google_access_ends_needs_user_with_no_retry_loop(env):
    rid = go(env)
    env.world.sheet_errors = [StepError("google.invalid_grant", "auth", "Token has been expired or revoked")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "needs_user"
    r = run_row(env.db, rid)
    assert r["error_code"] == "google.invalid_grant" and r["lease_owner"] is None
    assert len(steps(env.db, rid, "sheet_append")) == 1
    assert env.world.slack_sent == {}
    with env.db.connect() as c:
        status = c.execute(text("SELECT status FROM credentials WHERE ref='cred_google_main'")).scalar()
    assert status == "needs_reconnect"
    assert env.engine.work_once("w2") is None                        # never reclaimed, never 'running'


def test_auth_error_recovers_when_refresh_works(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    world.sheet_errors = [StepError("google.401", "auth")]
    ids = seed(db, wf1)
    engine = make_engine(db, world, clock, refresh_credential=lambda user, ref: True)
    rid = engine.ingest(ids["workflow_id"], payload())
    assert run_until_done(engine, clock, db, rid) == "succeeded"
    assert len(steps(db, rid, "sheet_append")) == 2


def test_refresh_is_tried_only_once(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    world.sheet_errors = [StepError("google.401", "auth"), StepError("google.401", "auth")]
    ids = seed(db, wf1)
    engine = make_engine(db, world, clock, refresh_credential=lambda user, ref: True)
    rid = engine.ingest(ids["workflow_id"], payload())
    assert run_until_done(engine, clock, db, rid) == "needs_user"
    assert len(steps(db, rid, "sheet_append")) == 2


def test_permission_error_needs_user(env):
    rid = go(env)
    env.world.slack_errors = [StepError("slack.channel_not_found", "permission", "channel_not_found")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "needs_user"
    assert run_row(env.db, rid)["error_code"] == "slack.channel_not_found"
    assert [s["status"] for s in steps(env.db, rid, "slack_ping")] == ["needs_user"]
    assert list(env.world.sheet_rows) == ["m1"]                      # earlier work is kept, not repeated


# ---------------------------------------------------------------- policies and graph
def test_continue_with_defaults_marks_warning_and_uses_defaults(env):
    rid = go(env)
    env.world.extract_error = StepError("ai.bad_output", "permanent", "model returned junk")
    assert run_until_done(env.engine, env.clock, env.db, rid) == "succeeded_with_warnings"
    assert env.world.sheet_rows["m1"][2] == "(unknown)"
    assert [s["status"] for s in steps(env.db, rid, "extract")] == ["failed"]


def test_false_condition_skips_the_step(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    spec = spec_with(wf1, lambda d: d["edges"][-1].update({"when": "{{ extract.status == 'offer' }}"}))
    ids = seed(db, spec)
    engine = make_engine(db, world, clock)
    rid = engine.ingest(ids["workflow_id"], payload())
    assert run_until_done(engine, clock, db, rid) == "succeeded"
    assert world.slack_sent == {} and len(world.sheet_rows) == 1
    assert [(s["status"], s["output"]) for s in steps(db, rid, "slack_ping")] == [("skipped", {"reason": "condition_false"})]


def test_paused_workflow_queues_but_does_not_run(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    ids = seed(db, wf1, status="paused")
    engine = make_engine(db, world, clock)
    rid = engine.ingest(ids["workflow_id"], payload())
    assert engine.work_once("w1") is None
    assert run_row(db, rid)["status"] == "queued"
    with db.begin() as c:
        c.execute(text("UPDATE workflows SET status='active' WHERE id=:w"), {"w": ids["workflow_id"]})
    assert run_until_done(engine, clock, db, rid) == "succeeded"


def test_401_then_failed_refresh_reports_the_refresh_reason(env):
    """Real revoked grant: the Sheets call says 401, the refresh then says invalid_grant. The run must record the latter."""
    def refresh(user_id, ref):
        raise StepError("google.invalid_grant", "auth", "Token has been expired or revoked")
    env.engine.refresh_credential = refresh
    rid = go(env)
    env.world.sheet_errors = [StepError("google.401", "auth", "Google rejected the access token")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "needs_user"
    r = run_row(env.db, rid)
    assert r["error_code"] == "google.invalid_grant" and r["lease_owner"] is None
    with env.db.connect() as c:
        assert c.execute(text("SELECT status FROM credentials WHERE ref='cred_google_main'")).scalar() == "needs_reconnect"


def test_401_with_a_transient_refresh_failure_retries_instead_of_giving_up(env):
    calls = []

    def refresh(user_id, ref):
        calls.append(1)
        if len(calls) == 1:
            raise StepError("network.unreachable", "transient", "Could not reach Google")
        return True
    env.engine.refresh_credential = refresh
    rid = go(env)
    env.world.sheet_errors = [StepError("google.401", "auth", "Google rejected the access token")]
    assert run_until_done(env.engine, env.clock, env.db, rid) == "succeeded"
    with env.db.connect() as c:
        assert c.execute(text("SELECT status FROM credentials WHERE ref='cred_google_main'")).scalar() == "healthy"
