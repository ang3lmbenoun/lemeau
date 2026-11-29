"""Credential encryption (Fernet) and signed OAuth state. Secrets never go in logs or prompts."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken


class Crypto:
    def __init__(self, key: str, key_id: str = "k1"):
        if not key:
            raise RuntimeError("SECRET_ENC_KEY is not set")
        self._fernet = Fernet(key.encode())
        self._state_key = hashlib.sha256(b"lemeau-oauth-state:" + key.encode()).digest()
        self.key_id = key_id

    def encrypt(self, obj: dict) -> bytes:
        return self._fernet.encrypt(json.dumps(obj).encode())

    def decrypt(self, blob: bytes | memoryview) -> dict:
        try:
            return json.loads(self._fernet.decrypt(bytes(blob)))
        except InvalidToken:
            raise ValueError("credential could not be decrypted (wrong SECRET_ENC_KEY?)") from None

    def make_state(self, now: float | None = None) -> str:
        payload = base64.urlsafe_b64encode(json.dumps({"n": secrets.token_hex(8), "t": int(now or time.time())}).encode()).decode()
        sig = hmac.new(self._state_key, payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify_state(self, state: str, max_age_s: int = 600, now: float | None = None) -> bool:
        try:
            payload, sig = state.rsplit(".", 1)
            good = hmac.new(self._state_key, payload.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, good):
                return False
            data = json.loads(base64.urlsafe_b64decode(payload.encode()))
            return 0 <= (now or time.time()) - data["t"] <= max_age_s
        except Exception:
            return False
