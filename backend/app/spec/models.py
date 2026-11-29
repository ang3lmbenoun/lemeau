from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ID_PATTERN = r"^[a-z][a-z0-9_]{0,40}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Meta(_Strict):
    name: str = Field(min_length=1, max_length=120)
    created_by: Literal["user", "companion", "template"] = "user"
    plain_summary: str = Field(default="", max_length=600)


class RetryPolicy(_Strict):
    max: int = Field(default=0, ge=0, le=10)
    backoff: Literal["none", "exp", "exp_jitter"] = "none"
    base_s: float = Field(default=2, gt=0, le=3600)
    honor_retry_after: bool = False


class Risk(_Strict):
    sends_to_third_party: bool = False


class Trigger(_Strict):
    id: str = Field(pattern=ID_PATTERN)
    type: str
    credential: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    event_key: str = Field(min_length=1)


class Step(_Strict):
    id: str = Field(pattern=ID_PATTERN)
    type: str
    credential: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = None
    retry: RetryPolicy = Field(default_factory=RetryPolicy)
    on_error: Literal["fail_run", "continue", "continue_with_defaults", "skip"] = "fail_run"
    risk: Risk | None = None
    approval: Literal["none", "ask_always", "ask_first_time"] | None = None


class Edge(_Strict):
    from_: str = Field(alias="from")
    to: str
    when: str | None = None


class Pos(_Strict):
    x: float
    y: float


class WorkflowSpec(_Strict):
    schema_version: Literal["1.0"]
    meta: Meta
    trigger: Trigger
    steps: list[Step] = Field(min_length=1, max_length=50)
    edges: list[Edge] = Field(default_factory=list, max_length=200)
    ui: dict[str, Pos] = Field(default_factory=dict)


def spec_hash(spec: WorkflowSpec) -> str:
    """Hash of everything that changes behaviour. Canvas positions (ui) are excluded."""
    data = spec.model_dump(by_alias=True, exclude={"ui"})
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
