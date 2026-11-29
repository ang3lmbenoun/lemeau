"""Google OAuth: connect flow, encrypted storage, access-token refresh. Talks to Google only through the injected httpx client."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import urlencode
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.config import Settings
from app.engine.errors import StepError
from app.security import Crypto

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = [
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
]
REF = "cred_google_main"
REFRESH_MARGIN_S = 600
TESTING_REFRESH_LIFETIME = timedelta(days=7)


class OAuthError(Exception):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def build_auth_url(cfg: Settings, state: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "response_type": "code",
        "client_id": cfg.google_client_id,
        "redirect_uri": cfg.google_redirect_uri,
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    })


def exchange_code(http: httpx.Client, cfg: Settings, code: str) -> dict:
    try:
        r = http.post(TOKEN_URL, data={
            "code": code, "client_id": cfg.google_client_id, "client_secret": cfg.google_client_secret,
            "redirect_uri": cfg.google_redirect_uri, "grant_type": "authorization_code"})
    except httpx.TransportError:
        raise OAuthError("Could not reach Google. Check your internet connection and try again.") from None
    if r.status_code != 200:
        err = (r.json().get("error") if r.headers.get("content-type", "").startswith("application/json") else None) or "unknown"
        raise OAuthError(f"Google refused the sign-in ({err}).")
    return r.json()


def email_from_id_token(id_token: str | None) -> str | None:
    """Label only. The token came straight from Google's token endpoint over TLS, so its signature is not re-checked here."""
    if not id_token:
        return None
    try:
        body = id_token.split(".")[1]
        body += "=" * (-len(body) % 4)
        return json.loads(base64.urlsafe_b64decode(body)).get("email")
    except Exception:
        return None


def ensure_owner(db: Engine, email: str) -> UUID:
    with db.begin() as c:
        c.execute(text("INSERT INTO users(email) VALUES (:e) ON CONFLICT (email) DO NOTHING"), {"e": email})
        return c.execute(text("SELECT id FROM users WHERE email=:e"), {"e": email}).scalar()


def store_credential(db: Engine, crypto: Crypto, cfg: Settings, user_id: UUID, tokens: dict, *,
                     ref: str = REF, now: datetime | None = None) -> None:
    now = now or _utcnow()
    if not tokens.get("refresh_token"):
        raise OAuthError("Google did not return a long-lived sign-in. Remove Lemeau at myaccount.google.com/permissions, then connect again.")
    blob = crypto.encrypt({
        "refresh_token": tokens["refresh_token"],
        "access_token": tokens.get("access_token"),
        "access_expires_at": (now + timedelta(seconds=int(tokens.get("expires_in", 3600)))).isoformat(),
    })
    expires = now + TESTING_REFRESH_LIFETIME if cfg.google_testing_mode else None
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO credentials(user_id, provider, ref, account_label, scopes, secret_enc, key_id, status, "
            "expires_at, refresh_token_issued_at, last_verified_at, last_error) "
            "VALUES (:u, 'google', :ref, :label, CAST(:scopes AS text[]), :blob, :kid, 'healthy', :exp, :now, :now, NULL) "
            "ON CONFLICT (user_id, ref) DO UPDATE SET account_label=EXCLUDED.account_label, scopes=EXCLUDED.scopes, "
            "secret_enc=EXCLUDED.secret_enc, key_id=EXCLUDED.key_id, status='healthy', expires_at=EXCLUDED.expires_at, "
            "refresh_token_issued_at=EXCLUDED.refresh_token_issued_at, last_verified_at=EXCLUDED.last_verified_at, last_error=NULL"),
            {"u": user_id, "ref": ref, "label": email_from_id_token(tokens.get("id_token")),
             "scopes": "{" + ",".join(f'"{s}"' for s in (tokens.get("scope") or " ".join(SCOPES)).split()) + "}",
             "blob": blob, "kid": crypto.key_id, "exp": expires, "now": now})


def _mark_needs_reconnect(db: Engine, user_id: UUID, ref: str, code: str, message: str) -> None:
    with db.begin() as c:
        c.execute(text(
            "UPDATE credentials SET status='needs_reconnect', last_error=CAST(:e AS jsonb) WHERE user_id=:u AND ref=:r"),
            {"e": json.dumps({"code": code, "message": message[:300]}), "u": user_id, "r": ref})


def _load(db: Engine, crypto: Crypto, user_id: UUID, ref: str) -> tuple[dict, str]:
    with db.connect() as c:
        row = c.execute(text("SELECT secret_enc, status FROM credentials WHERE user_id=:u AND ref=:r"),
                        {"u": user_id, "r": ref}).first()
    if row is None:
        raise StepError("credential.missing", "permission", "Google is not connected yet")
    return crypto.decrypt(row[0]), row[1]


def _refresh(db: Engine, crypto: Crypto, cfg: Settings, http: httpx.Client, user_id: UUID, ref: str,
             blob: dict, now: datetime) -> dict:
    try:
        r = http.post(TOKEN_URL, data={
            "client_id": cfg.google_client_id, "client_secret": cfg.google_client_secret,
            "refresh_token": blob["refresh_token"], "grant_type": "refresh_token"})
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", "Could not reach Google", raw={"type": type(exc).__name__}) from None
    if r.status_code == 400 and r.json().get("error") == "invalid_grant":
        _mark_needs_reconnect(db, user_id, ref, "google.invalid_grant", r.json().get("error_description", "invalid_grant"))
        raise StepError("google.invalid_grant", "auth", "Google no longer accepts this sign-in")
    if r.status_code >= 500 or r.status_code == 429:
        raise StepError(f"google.{r.status_code}", "transient", "Google had a temporary problem")
    if r.status_code != 200:
        raise StepError(f"google.{r.status_code}", "permanent", "Google rejected the token refresh",
                        raw={"status": r.status_code, "error": r.json().get("error") if r.content else None})
    data = r.json()
    blob = {**blob, "access_token": data["access_token"],
            "access_expires_at": (now + timedelta(seconds=int(data.get("expires_in", 3600)))).isoformat()}
    with db.begin() as c:
        c.execute(text("UPDATE credentials SET secret_enc=:b, key_id=:k, last_verified_at=:now WHERE user_id=:u AND ref=:r"),
                  {"b": crypto.encrypt(blob), "k": crypto.key_id, "now": now, "u": user_id, "r": ref})
    return blob


def google_access_token(db: Engine, crypto: Crypto, cfg: Settings, http: httpx.Client, user_id: UUID,
                        ref: str = REF, *, now: datetime | None = None, force_refresh: bool = False) -> str:
    """A valid access token for this connection, refreshing it when it is close to expiry."""
    now = now or _utcnow()
    blob, status = _load(db, crypto, user_id, ref)
    if status in ("needs_reconnect", "revoked"):
        raise StepError("google.invalid_grant", "auth", "This Google connection needs to be reconnected")
    expires = datetime.fromisoformat(blob["access_expires_at"]) if blob.get("access_expires_at") else None
    if force_refresh or not blob.get("access_token") or expires is None or (expires - now).total_seconds() < REFRESH_MARGIN_S:
        blob = _refresh(db, crypto, cfg, http, user_id, ref, blob, now)
    return blob["access_token"]


def make_refresher(db: Engine, crypto: Crypto, cfg: Settings, http: httpx.Client) -> Callable[[UUID, str], bool]:
    """Hook for the run engine: force one refresh after an auth error. True means try the step again.
    Raises the refresh's own StepError (for example google.invalid_grant) so the run records the real reason."""
    def refresh(user_id: UUID, ref: str) -> bool:
        with db.connect() as c:
            provider = c.execute(text("SELECT provider FROM credentials WHERE user_id=:u AND ref=:r"),
                                 {"u": user_id, "r": ref}).scalar()
        if provider != "google":      # other providers (Slack bot tokens) have nothing to refresh
            return False
        google_access_token(db, crypto, cfg, http, user_id, ref, force_refresh=True)
        return True
    return refresh
