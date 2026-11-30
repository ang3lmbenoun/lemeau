"""User profile and companion models. Free text is cleaned on the way in because it is later placed in prompts."""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

TechLevel = Literal["novice", "comfortable", "technical", "expert"]
SCENARIO = {"a": "novice", "b": "comfortable", "c": "technical"}
_CTRL = re.compile(r"[\x00-\x1f\x7f]+")


def clean(s: str) -> str:
    """One line, no control characters, no runs of spaces."""
    return re.sub(r" {2,}", " ", _CTRL.sub(" ", s)).strip()


Short = Annotated[str, StringConstraints(max_length=120)]


class Signals(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asked_what_is: list[str] = Field(default_factory=list, max_length=100)
    used_terms: list[str] = Field(default_factory=list, max_length=100)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preferred_name: str | None = Field(None, max_length=60)
    work_summary: str | None = Field(None, max_length=500)
    domain: str | None = Field(None, max_length=40)
    pain_points: list[Short] = Field(default_factory=list, max_length=10)
    tools: list[Annotated[str, StringConstraints(max_length=40)]] = Field(default_factory=list, max_length=20)
    first_goal: str | None = Field(None, max_length=200)
    send_policy: Literal["ask_always", "ask_first_time", "never_ask"] = "ask_always"
    explain_depth: Literal["short", "steps", "full"] = "short"
    onboarded: bool = False
    signals: Signals = Field(default_factory=Signals)

    @field_validator("preferred_name", "work_summary", "domain", "first_goal")
    @classmethod
    def _one_line(cls, v):
        return clean(v) if v else None

    @field_validator("pain_points", "tools")
    @classmethod
    def _items(cls, v):
        return [c for c in (clean(x) for x in v) if c]


class ProfileUpdate(BaseModel):
    """PATCH body: only the fields you send change."""
    model_config = ConfigDict(extra="forbid")
    preferred_name: str | None = Field(None, max_length=60)
    work_summary: str | None = Field(None, max_length=500)
    domain: str | None = Field(None, max_length=40)
    pain_points: list[Short] | None = Field(None, max_length=10)
    tools: list[Annotated[str, StringConstraints(max_length=40)]] | None = Field(None, max_length=20)
    first_goal: str | None = Field(None, max_length=200)
    send_policy: Literal["ask_always", "ask_first_time", "never_ask"] | None = None
    explain_depth: Literal["short", "steps", "full"] | None = None
    onboarded: bool | None = None
    scenario_answer: Literal["a", "b", "c"] | None = None
    tech_level_declared: TechLevel | None = None
    known_terms: list[Annotated[str, StringConstraints(max_length=40)]] | None = Field(None, max_length=200)


def clean_terms(terms: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for t in terms:
        t = clean(t).lower()
        if t:
            seen.setdefault(t)
    return list(seen)


def effective_level(declared: str | None, observed: str | None) -> str:
    """Observed wins; with no signal at all, assume novice (the safest vocabulary)."""
    return observed or declared or "novice"


class Avatar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    portrait: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class CompanionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=24)
    tone: Literal["plain", "bestie", "funny", "teacher", "direct"] = "plain"
    emoji: Literal["none", "rare", "subtle", "lots"] = "none"
    generation: Literal["plain", "genz", "millennial", "genx"] = "plain"
    tone_notes: str | None = Field(None, max_length=300)
    avatar: Avatar

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = clean(v)
        if not v:
            raise ValueError("name is empty")
        return v

    @field_validator("tone_notes")
    @classmethod
    def _notes(cls, v):
        return clean(v) or None if v else None
