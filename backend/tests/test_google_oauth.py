import base64
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.google_oauth import ensure_owner
from tests.auth_helpers import login
from sqlalchemy import text

from app import google_oauth as g
from app.config import Settings, get_settings
from app.engine.errors import StepError
from app.main import app
from app.routes_oauth import get_db, get_http
from app.security import Crypto

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
KEY = Fernet.generate_key().decode()


def id_token(email="angel@example.com"):
    body = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"h.{body}.s"


class FakeGoogle:
    def __init__(self):
        self.calls = []
        self.token_response = None     # (status, json) override

    def handler(self, request: httpx.Request) -> httpx.Response:
        data = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.calls.append(data)
        if self.token_response:
            status, body = self.token_response
            return httpx.Response(status, json=body)
        if data["grant_type"] == "authorization_code":
            return httpx.Response(200, json={"access_token": "at1", "refresh_token": "rt1", "expires_in": 3600,
                                             "id_token": id_token(), "scope": " ".join(g.SCOPES)})
        return httpx.Response(200, json={"access_token": "at2", "expires_in": 3600})

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def cfg():
    return Settings(secret_enc_key=KEY, google_client_id="cid", google_client_secret="csecret",
                    lemeau_owner_email="angel@example.com", google_testing_mode=True, _env_file=None)


@pytest.fixture
def crypto(cfg):
    return Crypto(cfg.secret_enc_key, cfg.secret_enc_key_id)


@pytest.fixture
def web(migrated, cfg):
    db, _ = migrated
    fake = FakeGoogle()
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_http] = lambda: fake.client()
    client = TestClient(app)
    client.headers.update(login(db, ensure_owner(db, "angel@example.com")))
    yield client, fake, db
    app.dependency_overrides.clear()


# ---------------------------------------------------------------- crypto and state
def test_encryption_round_trip_and_wrong_key(crypto):
    blob = crypto.encrypt({"refresh_token": "super-secret"})
    assert b"super-secret" not in blob
    assert crypto.decrypt(blob) == {"refresh_token": "super-secret"}
    with pytest.raises(ValueError):
        Crypto(Fernet.generate_key().decode()).decrypt(blob)


def test_missing_key_is_an_error():
    with pytest.raises(RuntimeError):
        Crypto("")


def test_state_signature_tamper_and_expiry(crypto):
    s = crypto.make_state(now=1000)
    assert crypto.verify_state(s, now=1100)
    assert not crypto.verify_state(s, now=1000 + 601)
    assert not crypto.verify_state(s[:-2] + "00", now=1100)
    assert not crypto.verify_state("garbage", now=1100)
    assert not Crypto(Fernet.generate_key().decode()).verify_state(s, now=1100)


# ---------------------------------------------------------------- connect flow
def test_start_redirects_to_google_with_the_right_request(web):
    client, _, _ = web
    r = client.get("/oauth/google/start", follow_redirects=False)
    assert r.status_code == 302
    url = urlparse(r.headers["location"])
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert url.netloc == "accounts.google.com"
    assert q["client_id"] == "cid" and q["redirect_uri"] == "http://localhost:8000/oauth/google/callback"
    assert q["access_type"] == "offline" and q["prompt"] == "consent" and q["response_type"] == "code"
    assert "https://www.googleapis.com/auth/gmail.readonly" in q["scope"]
    assert "https://www.googleapis.com/auth/spreadsheets" in q["scope"]
    assert "gmail.send" not in q["scope"] and "gmail.modify" not in q["scope"]


def test_callback_stores_an_encrypted_healthy_credential(web, crypto):
    client, fake, db = web
    state = crypto.make_state()
    r = client.get("/oauth/google/callback", params={"code": "abc", "state": state})
    assert r.status_code == 200 and "Google connected" in r.text and "angel@example.com" in r.text
    with db.connect() as c:
        row = c.execute(text("SELECT status, account_label, secret_enc, key_id, expires_at, refresh_token_issued_at, scopes "
                             "FROM credentials WHERE ref='cred_google_main'")).mappings().one()
    assert row["status"] == "healthy" and row["account_label"] == "angel@example.com" and row["key_id"] == "k1"
    assert b"rt1" not in bytes(row["secret_enc"]) and crypto.decrypt(row["secret_enc"])["refresh_token"] == "rt1"
    assert (row["expires_at"] - row["refresh_token_issued_at"]) == timedelta(days=7)
    assert "https://www.googleapis.com/auth/spreadsheets" in row["scopes"]
    assert fake.calls[0]["client_secret"] == "csecret" and fake.calls[0]["code"] == "abc"


def test_reconnect_replaces_the_credential_and_clears_the_error(web, crypto):
    client, _, db = web
    client.get("/oauth/google/callback", params={"code": "abc", "state": crypto.make_state()})
    with db.begin() as c:
        c.execute(text("UPDATE credentials SET status='needs_reconnect', last_error='{\"code\":\"x\"}'"))
    client.get("/oauth/google/callback", params={"code": "def", "state": crypto.make_state()})
    with db.connect() as c:
        rows = c.execute(text("SELECT status, last_error FROM credentials")).all()
    assert rows == [("healthy", None)]


def test_callback_rejects_bad_state_and_cancel(web):
    client, fake, db = web
    assert client.get("/oauth/google/callback", params={"code": "abc", "state": "forged.sig"}).status_code == 400
    assert client.get("/oauth/google/callback", params={"error": "access_denied"}).status_code == 400
    assert fake.calls == []
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM credentials")).scalar() == 0


def test_callback_without_refresh_token_explains_what_to_do(web, crypto):
    client, fake, db = web
    fake.token_response = (200, {"access_token": "at1", "expires_in": 3600})
    r = client.get("/oauth/google/callback", params={"code": "abc", "state": crypto.make_state()})
    assert r.status_code == 400 and "permissions" in r.text
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM credentials")).scalar() == 0


def test_google_refusing_the_code_is_reported_plainly(web, crypto):
    client, fake, _ = web
    fake.token_response = (400, {"error": "invalid_grant"})
    r = client.get("/oauth/google/callback", params={"code": "abc", "state": crypto.make_state()})
    assert r.status_code == 400 and "invalid_grant" in r.text and "csecret" not in r.text


def test_credentials_endpoint_never_returns_secrets(web, crypto):
    client, _, _ = web
    client.get("/oauth/google/callback", params={"code": "abc", "state": crypto.make_state()})
    body = client.get("/credentials").text
    assert "cred_google_main" in body and "healthy" in body
    assert "rt1" not in body and "secret_enc" not in body and "at1" not in body


def test_unconfigured_start_gives_a_clear_message(migrated):
    db, _ = migrated
    empty = Settings(secret_enc_key=KEY, _env_file=None)
    app.dependency_overrides[get_settings] = lambda: empty
    app.dependency_overrides[get_db] = lambda: db
    try:
        r = TestClient(app).get("/oauth/google/start", follow_redirects=False, headers=login(db, ensure_owner(db, "angel@example.com")))
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 500 and "GOOGLE_CLIENT_ID" in r.text


# ---------------------------------------------------------------- tokens for the engine
@pytest.fixture
def connected(web, crypto, cfg):
    client, fake, db = web
    client.get("/oauth/google/callback", params={"code": "abc", "state": crypto.make_state()})
    with db.connect() as c:
        uid = c.execute(text("SELECT id FROM users")).scalar()
    fake.calls.clear()
    return db, fake, uid


def test_fresh_token_is_reused_without_calling_google(connected, crypto, cfg):
    db, fake, uid = connected
    token = g.google_access_token(db, crypto, cfg, fake.client(), uid)   # stored at connect time, valid ~1h
    assert token == "at1" and fake.calls == []


def test_token_close_to_expiry_is_refreshed_and_saved(connected, crypto, cfg):
    db, fake, uid = connected
    later = datetime.now(timezone.utc) + timedelta(minutes=55)           # inside the 10 minute margin
    assert g.google_access_token(db, crypto, cfg, fake.client(), uid, now=later) == "at2"
    assert fake.calls[0]["grant_type"] == "refresh_token" and fake.calls[0]["refresh_token"] == "rt1"
    assert g.google_access_token(db, crypto, cfg, fake.client(), uid, now=later) == "at2"
    assert len(fake.calls) == 1                                          # second call used the saved token


def test_revoked_refresh_token_marks_needs_reconnect_and_stops(connected, crypto, cfg):
    db, fake, uid = connected
    fake.token_response = (400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
    with pytest.raises(StepError) as e:
        g.google_access_token(db, crypto, cfg, fake.client(), uid, force_refresh=True)
    assert e.value.code == "google.invalid_grant" and e.value.klass == "auth"
    with db.connect() as c:
        assert c.execute(text("SELECT status FROM credentials")).scalar() == "needs_reconnect"
    fake.calls.clear()
    with pytest.raises(StepError):
        g.google_access_token(db, crypto, cfg, fake.client(), uid)       # no further calls to Google
    assert fake.calls == []


def test_google_outage_is_transient_not_a_reconnect(connected, crypto, cfg):
    db, fake, uid = connected
    fake.token_response = (503, {"error": "backend_error"})
    with pytest.raises(StepError) as e:
        g.google_access_token(db, crypto, cfg, fake.client(), uid, force_refresh=True)
    assert e.value.klass == "transient"
    with db.connect() as c:
        assert c.execute(text("SELECT status FROM credentials")).scalar() == "healthy"


def test_missing_credential_needs_the_user(migrated, crypto, cfg):
    db, _ = migrated
    uid = g.ensure_owner(db, "angel@example.com")
    with pytest.raises(StepError) as e:
        g.google_access_token(db, crypto, cfg, FakeGoogle().client(), uid)
    assert e.value.klass == "permission"


def test_engine_refresher_hook(connected, crypto, cfg):
    db, fake, uid = connected
    refresh = g.make_refresher(db, crypto, cfg, fake.client())
    assert refresh(uid, "cred_google_main") is True
    fake.token_response = (400, {"error": "invalid_grant"})
    with pytest.raises(StepError) as e:
        refresh(uid, "cred_google_main")
    assert e.value.code == "google.invalid_grant"
