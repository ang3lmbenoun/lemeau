from __future__ import annotations

import httpx

from app.engine.errors import StepError

RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded", "RATE_LIMIT_EXCEEDED"}


def _retry_after(r: httpx.Response) -> float | None:
    try:
        return float(r.headers["Retry-After"])
    except (KeyError, ValueError):
        return None


def raise_for_google(r: httpx.Response, app: str) -> None:
    """Map a Google API response to a StepError with the right retry class."""
    s = r.status_code
    if s < 400:
        return
    try:
        err = r.json().get("error", {})
    except Exception:
        err = {}
    if not isinstance(err, dict):
        err = {}
    message = str(err.get("message", ""))[:300]
    errors = err.get("errors") or [{}]
    reason = errors[0].get("reason") if isinstance(errors[0], dict) else None
    raw = {"status": s, "reason": reason, "message": message}
    if s == 401:
        raise StepError("google.401", "auth", "Google rejected the access token", raw=raw)
    if s == 429 or (s == 403 and (reason in RATE_REASONS or err.get("status") == "RESOURCE_EXHAUSTED")):
        raise StepError("http.429", "transient", "Google asked us to slow down", retry_after=_retry_after(r), raw=raw)
    if s == 403:
        raise StepError(f"{app}.permission_denied", "permission", message or "Permission denied", raw=raw)
    if s == 404:
        klass = "permission" if app == "sheets" else "permanent"
        raise StepError(f"{app}.not_found", klass, message or "Not found", raw=raw)
    if s >= 500:
        raise StepError("http.5xx", "transient", "Google had a temporary problem", retry_after=_retry_after(r), raw=raw)
    code = "sheets.bad_range" if "Unable to parse range" in message else f"{app}.bad_request"
    raise StepError(code, "permanent", message or "Google rejected the request", raw=raw)


def call(http: httpx.Client, method: str, url: str, *, token: str, app: str, **kw) -> httpx.Response:
    try:
        r = http.request(method, url, headers={"Authorization": f"Bearer {token}"}, timeout=20, **kw)
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", f"Could not reach {app}", raw={"type": type(exc).__name__}) from None
    raise_for_google(r, app)
    return r
