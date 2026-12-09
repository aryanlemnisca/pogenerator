"""
Shared-password login.

POST /api/login with the team password returns a signed token (valid
TOKEN_DAYS). Every other /api/* call must send it as `Authorization: Bearer
<token>`; plain links (PDF view/download) may pass it as `?token=`.

Config (environment, never committed):
  APP_PASSWORD  the shared password. Unset = auth disabled (local dev/tests).
  AUTH_SECRET   random signing key. The password is mixed into the key, so
                changing APP_PASSWORD signs everyone out.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

TOKEN_DAYS = 30


def auth_enabled() -> bool:
    return bool(os.environ.get("APP_PASSWORD"))


def _key() -> bytes:
    secret = os.environ.get("AUTH_SECRET", "")
    return hashlib.sha256(f"{secret}\0{os.environ.get('APP_PASSWORD', '')}".encode()).digest()


def _sign(payload: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(_key(), payload.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def check_password(candidate: str) -> bool:
    expected = os.environ.get("APP_PASSWORD", "")
    return bool(expected) and hmac.compare_digest(candidate.encode(), expected.encode())


def issue_token() -> str:
    expires = str(int(time.time()) + TOKEN_DAYS * 86400)
    return f"{expires}.{_sign(expires)}"


def verify_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    expires, sig = token.split(".", 1)
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(sig, _sign(expires))
