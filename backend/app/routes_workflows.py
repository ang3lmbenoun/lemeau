from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.config import Settings, get_settings
from app.auth import current_user
from app import demo
from app.explain import explain
from app import rehearsal
from app.nodes import IMPLEMENTED_NODES
from app.routes_oauth import get_db
from app.spec import WorkflowSpec
from app.spec.models import spec_hash
from app.spec.registry import NODE_TYPES
from app.spec.validator import validate_spec
from app.trigger_state import save_state

router = APIRouter()


def _mine(db: Engine, wf_id: UUID, user_id: UUID) -> None:
    """404 for a workflow that is not the signed-in person's, so ids of other people's workflows reveal nothing."""
    with db.connect() as c:
        ok = c.execute(text("SELECT 1 FROM workflows WHERE id=:w AND user_id=:u"), {"w": wf_id, "u": user_id}).first()
    if ok is None:
        raise HTTPException(404, {"code": "workflow.not_found", "message": "No such workflow."})


def _credentials(db: Engine, user_id: UUID) -> dict:
    with db.connect() as c:
        rows = c.execute(text("SELECT ref, provider, status FROM credentials WHERE user_id=:u"), {"u": user_id}).all()
    return {r[0]: {"provider": r[1], "status": r[2]} for r in rows}


def _issues(spec: WorkflowSpec, creds: dict) -> list[dict]:
    out = [{"code": i.code, "path": i.path, "message": i.message, "severity": i.severity}
           for i in validate_spec(spec, credentials=creds)]
    for node in [spec.trigger, *spec.steps]:
        if node.type not in IMPLEMENTED_NODES:
            out.append({"code": "node.not_built_yet", "path": node.id, "severity": "error",
                        "message": f"{node.type} is not built yet, so this workflow cannot run."})
    return out


@router.post("/workflows")
def create_workflow(body: dict, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    try:
        spec = WorkflowSpec.model_validate(body)
    except Exception as exc:
        raise HTTPException(422, {"code": "spec.invalid", "message": str(exc)[:1500]})
    issues = _issues(spec, _credentials(db, user_id))
    if any(i["severity"] == "error" for i in issues):
        raise HTTPException(422, {"code": "spec.rejected", "issues": issues})
    with db.begin() as c:
        wf = c.execute(text("INSERT INTO workflows(user_id, name) VALUES (:u, :n) RETURNING id"),
                       {"u": user_id, "n": spec.meta.name}).scalar()
        ver = c.execute(text(
            "INSERT INTO workflow_versions(workflow_id, version, spec, plain_summary, spec_hash) "
            "VALUES (:w, 1, CAST(:s AS jsonb), :p, :h) RETURNING id"),
            {"w": wf, "s": json.dumps(body), "p": spec.meta.plain_summary, "h": spec_hash(spec)}).scalar()
        c.execute(text("UPDATE workflows SET current_version_id=:v WHERE id=:w"), {"v": ver, "w": wf})
    return {"id": str(wf), "status": "draft", "warnings": issues}


@router.put("/workflows/{wf_id}")
def update_workflow(wf_id: UUID, body: dict, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    """Saves an edit as a new version. A running workflow must be paused first, and any new version needs a fresh rehearsal."""
    try:
        spec = WorkflowSpec.model_validate(body)
    except Exception as exc:
        raise HTTPException(422, {"code": "spec.invalid", "message": str(exc)[:1500]})
    issues = _issues(spec, _credentials(db, user_id))
    if any(i["severity"] == "error" for i in issues):
        raise HTTPException(422, {"code": "spec.rejected", "issues": issues})
    with db.begin() as c:
        row = c.execute(text("SELECT status FROM workflows WHERE id=:w AND user_id=:u FOR UPDATE"), {"w": wf_id, "u": user_id}).first()
        if row is None:
            raise HTTPException(404, {"code": "workflow.not_found"})
        if row[0] == "active":
            raise HTTPException(409, {"code": "workflow.pause_first", "message": "Pause this workflow before changing it."})
        n = c.execute(text("SELECT COALESCE(MAX(version), 0) + 1 FROM workflow_versions WHERE workflow_id=:w"), {"w": wf_id}).scalar()
        ver = c.execute(text(
            "INSERT INTO workflow_versions(workflow_id, version, spec, plain_summary, spec_hash) "
            "VALUES (:w, :n, CAST(:s AS jsonb), :p, :h) RETURNING id"),
            {"w": wf_id, "n": n, "s": json.dumps(body), "p": spec.meta.plain_summary, "h": spec_hash(spec)}).scalar()
        c.execute(text("UPDATE workflows SET current_version_id=:v, name=:nm WHERE id=:w"), {"v": ver, "nm": spec.meta.name, "w": wf_id})
    return {"id": str(wf_id), "version": n, "warnings": issues}


def _set_status(db: Engine, wf_id: UUID, status: str, frm: tuple[str, ...]) -> None:
    with db.begin() as c:
        n = c.execute(text("UPDATE workflows SET status=:s WHERE id=:w AND status = ANY(:f)"),
                      {"s": status, "w": wf_id, "f": list(frm)}).rowcount
    if not n:
        raise HTTPException(409, {"code": "workflow.bad_state", "message": f"cannot move to {status} from here"})


@router.post("/workflows/{wf_id}/activate")
def activate(wf_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db), cfg: Settings = Depends(get_settings)):
    if demo.is_guest(db, user_id):
        raise HTTPException(403, {"code": "demo.rehearsal_only", "message": "The demo can rehearse a workflow but not run it live. Create a free account to go live."})
    with db.connect() as c:
        row = c.execute(text("SELECT v.spec FROM workflows w JOIN workflow_versions v ON v.id=w.current_version_id "
                             "WHERE w.id=:w AND w.user_id=:u"), {"w": wf_id, "u": user_id}).first()
    if row is None:
        raise HTTPException(404, {"code": "workflow.not_found"})
    issues = _issues(WorkflowSpec.model_validate(row[0]), _credentials(db, user_id))
    if any(i["severity"] == "error" for i in issues):
        raise HTTPException(422, {"code": "spec.rejected", "issues": issues})
    if cfg.lemeau_require_rehearsal and not rehearsal.passed_for_current_version(db, wf_id):
        raise HTTPException(409, {"code": "rehearsal.required",
                                  "message": "Rehearse this workflow first. It goes live after one rehearsal passes."})
    _set_status(db, wf_id, "active", ("draft", "paused", "error"))
    # Start the Gmail cursor at "now" the first time: only mail that arrives after activation is processed.
    from app.trigger_state import get_state
    if not get_state(db, wf_id).get("cursor"):
        now = datetime.now(timezone.utc).isoformat()
        save_state(db, wf_id, {"cursor": now, "last_polled_at": None})
    return {"id": str(wf_id), "status": "active"}


@router.post("/workflows/{wf_id}/rehearse", status_code=202)
def rehearse(wf_id: UUID, background: BackgroundTasks, body: dict | None = None, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    _mine(db, wf_id, user_id)
    payloads = (body or {}).get("payloads")
    if payloads is not None and (not isinstance(payloads, list) or not all(isinstance(p, dict) for p in payloads)):
        raise HTTPException(422, {"code": "rehearsal.bad_payloads", "message": "payloads must be a list of objects"})
    guest = demo.is_guest(db, user_id)
    if guest:
        from app.routes_chat import over_limit
        if over_limit(("rehearse", user_id)):
            raise HTTPException(429, {"code": "demo.slow_down", "message": "That is a lot of rehearsals. Give it a minute."})
    try:
        rid = rehearsal.start(db, wf_id, payloads)
    except rehearsal.RehearsalError as exc:
        raise HTTPException(422 if exc.code != "workflow.not_found" else 404, {"code": exc.code, "message": exc.message})
    if guest:       # the public demo has no separate worker, so the API process runs the rehearsal itself
        background.add_task(demo.run_inline)
    return {"rehearsal_id": str(rid)}


@router.get("/workflows/{wf_id}/sample-emails")
def sample_emails(wf_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    _mine(db, wf_id, user_id)
    from app.templates import samples_for
    with db.connect() as c:
        name = c.execute(text("SELECT name FROM workflows WHERE id=:w"), {"w": wf_id}).scalar() or ""
    return {"samples": samples_for(name)}


@router.get("/workflows/{wf_id}/rehearsal")
def latest_rehearsal(wf_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    _mine(db, wf_id, user_id)
    rep = rehearsal.latest(db, wf_id)
    if rep is None:
        raise HTTPException(404, {"code": "rehearsal.none", "message": "This workflow has not been rehearsed yet."})
    return rep


@router.post("/workflows/{wf_id}/pause")
def pause(wf_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    _mine(db, wf_id, user_id)
    _set_status(db, wf_id, "paused", ("active",))
    return {"id": str(wf_id), "status": "paused"}


@router.get("/workflows")
def list_workflows(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        rows = c.execute(text("SELECT id, name, status, created_at FROM workflows WHERE user_id=:u ORDER BY created_at DESC"), {"u": user_id}).mappings().all()
    return [{**r, "id": str(r["id"])} for r in rows]


@router.get("/workflows/{wf_id}")
def get_workflow(wf_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        row = c.execute(text(
            "SELECT w.id, w.name, w.status, w.created_at, v.version, v.spec, v.plain_summary "
            "FROM workflows w JOIN workflow_versions v ON v.id = w.current_version_id WHERE w.id=:w AND w.user_id=:u"), {"w": wf_id, "u": user_id}).mappings().first()
    if row is None:
        raise HTTPException(404, {"code": "workflow.not_found", "message": "No such workflow."})
    return {**row, "id": str(row["id"])}


@router.get("/nodes")
def node_catalog(_user: UUID = Depends(current_user)):
    """Node types the runner knows, so the UI can show a tool palette."""
    return [{"type": t, "kind": n.kind, "provider": n.provider, "effect": n.effect, "built": t in IMPLEMENTED_NODES}
            for t, n in sorted(NODE_TYPES.items())]


@router.get("/runs")
def list_runs(limit: int = 20, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        rows = c.execute(text("SELECT r.id, r.workflow_id, r.status, r.error_code, r.created_at, r.finished_at FROM runs r "
                              "JOIN workflows w ON w.id = r.workflow_id WHERE w.user_id=:u ORDER BY r.created_at DESC LIMIT :n"),
                         {"u": user_id, "n": min(limit, 100)}).mappings().all()
    return [{**r, "id": str(r["id"]), "workflow_id": str(r["workflow_id"]), "plain": explain(r["error_code"])["title"] if r["error_code"] else None} for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: UUID, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        run = c.execute(text("SELECT r.id, r.workflow_id, r.status, r.error_code, r.error_facts, r.claim_count, r.created_at, r.finished_at "
                             "FROM runs r JOIN workflows w ON w.id = r.workflow_id WHERE r.id=:r AND w.user_id=:u"), {"r": run_id, "u": user_id}).mappings().first()
        if run is None:
            raise HTTPException(404, {"code": "run.not_found"})
        steps = c.execute(text("SELECT step_id, attempt, status, error_code, output FROM run_steps WHERE run_id=:r "
                               "ORDER BY step_id, attempt"), {"r": run_id}).mappings().all()
    return {"run": {**run, "id": str(run["id"]), "workflow_id": str(run["workflow_id"])}, "steps": [dict(s) for s in steps],
            "explain": explain(run["error_code"]) if run["error_code"] else None}
