from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.auth import current_user
from app.profile import SCENARIO, CompanionIn, Profile, ProfileUpdate, clean, clean_terms, effective_level
from app.routes_oauth import get_db

router = APIRouter()


def load_profile(db: Engine, user_id: UUID) -> dict:
    with db.connect() as c:
        row = c.execute(text("SELECT profile, tech_level_declared, tech_level_observed, known_terms, version "
                             "FROM user_profiles WHERE user_id=:u"), {"u": user_id}).first()
    if row is None:
        return {"profile": Profile().model_dump(), "tech_level_declared": None, "tech_level_observed": None,
                "tech_level_effective": "novice", "known_terms": [], "version": 0}
    return {"profile": Profile.model_validate(row.profile).model_dump(), "tech_level_declared": row.tech_level_declared,
            "tech_level_observed": row.tech_level_observed,
            "tech_level_effective": effective_level(row.tech_level_declared, row.tech_level_observed),
            "known_terms": list(row.known_terms), "version": row.version}


@router.get("/profile")
def get_profile(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    return load_profile(db, user_id)


@router.patch("/profile")
def patch_profile(body: ProfileUpdate, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    cur = load_profile(db, user_id)
    sent = body.model_fields_set
    merged = dict(cur["profile"])
    for key in ("preferred_name", "work_summary", "domain", "pain_points", "tools", "first_goal", "send_policy", "explain_depth", "onboarded"):
        if key in sent:
            merged[key] = getattr(body, key)
    try:
        profile = Profile.model_validate(merged)     # re-runs the cleaning and limits on the merged result
    except Exception as exc:
        raise HTTPException(422, {"code": "profile.invalid", "message": str(exc)[:500]})
    declared = cur["tech_level_declared"]
    if "scenario_answer" in sent and body.scenario_answer:
        declared = SCENARIO[body.scenario_answer]
    if "tech_level_declared" in sent and body.tech_level_declared:
        declared = body.tech_level_declared
    terms = clean_terms(body.known_terms) if "known_terms" in sent and body.known_terms is not None else cur["known_terms"]
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO user_profiles(user_id, profile, tech_level_declared, known_terms) "
            "VALUES (:u, CAST(:p AS jsonb), :d, :k) "
            "ON CONFLICT (user_id) DO UPDATE SET profile=EXCLUDED.profile, tech_level_declared=EXCLUDED.tech_level_declared, "
            "known_terms=EXCLUDED.known_terms, version=user_profiles.version+1, updated_at=now()"),
            {"u": user_id, "p": json.dumps(profile.model_dump()), "d": declared, "k": terms})
    return load_profile(db, user_id)


def _companion_row(row) -> dict:
    return {"id": str(row.id), "name": row.name, "tone": row.tone, "emoji": row.emoji, "generation": row.generation, "tone_notes": row.tone_notes, "avatar": row.avatar}


@router.get("/companion")
def get_companion(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.connect() as c:
        row = c.execute(text("SELECT id, name, tone, emoji, generation, tone_notes, avatar FROM companions WHERE user_id=:u"), {"u": user_id}).first()
    if row is None:
        raise HTTPException(404, {"code": "companion.not_found", "message": "You have not created your companion yet."})
    return _companion_row(row)


@router.put("/companion")
def put_companion(body: CompanionIn, user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)):
    with db.begin() as c:
        row = c.execute(text(
            "INSERT INTO companions(user_id, name, tone, emoji, generation, tone_notes, avatar) VALUES (:u, :n, :t, :em, :ge, :tn, CAST(:a AS jsonb)) "
            "ON CONFLICT (user_id) DO UPDATE SET name=EXCLUDED.name, tone=EXCLUDED.tone, emoji=EXCLUDED.emoji, generation=EXCLUDED.generation, tone_notes=EXCLUDED.tone_notes, "
            "avatar=EXCLUDED.avatar, updated_at=now() RETURNING id, name, tone, emoji, generation, tone_notes, avatar"),
            {"u": user_id, "n": body.name, "t": body.tone, "em": body.emoji, "ge": body.generation, "tn": body.tone_notes,
             "a": json.dumps(body.avatar.model_dump(exclude_none=True))}).first()
    return _companion_row(row)
