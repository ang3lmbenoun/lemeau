from __future__ import annotations

from typing import Any, Literal

ErrorClass = Literal["transient", "auth", "permission", "permanent", "unknown"]


class StepError(Exception):
    """Raised by node handlers. klass drives the retry policy:
    transient (429/5xx/timeout): retry with backoff. auth (401/invalid_grant): refresh once, then needs_user.
    permission (403/not shared): needs_user. permanent (400/404): fail. unknown: one retry, then fail."""

    def __init__(self, code: str, klass: ErrorClass, message: str = "", *,
                 retry_after: float | None = None, raw: Any = None):
        super().__init__(message or code)
        self.code = code
        self.klass = klass
        self.message = message or code
        self.retry_after = retry_after
        self.raw = raw


class LostLease(Exception):
    """This worker no longer owns the run (lease expired and another worker took it). Stop without writing."""


class RunAbort(Exception):
    """Internal: the run cannot continue (bad spec at runtime, missing handler)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
