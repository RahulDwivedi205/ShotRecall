"""Passwords, session tokens and signed URLs (HMAC-SHA256, no external deps)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from .config import get_settings


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, dk = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(got, _unb64(dk))
    except ValueError:
        return False


def _sign(msg: bytes, purpose: str) -> str:
    key = hashlib.sha256((get_settings().secret_key + ":" + purpose).encode()).digest()
    return _b64(hmac.new(key, msg, hashlib.sha256).digest())


def issue_token(user_id: str) -> str:
    exp = int(time.time()) + get_settings().token_ttl_hours * 3600
    body = _b64(json.dumps({"sub": user_id, "exp": exp}).encode())
    return f"{body}.{_sign(body.encode(), 'session')}"


def read_token(token: str) -> str | None:
    try:
        body, sig = token.split(".")
    except ValueError:
        return None
    if not hmac.compare_digest(sig, _sign(body.encode(), "session")):
        return None
    data = json.loads(_unb64(body))
    return data["sub"] if data.get("exp", 0) > time.time() else None


def sign(path: str, ttl: int, purpose: str = "media") -> tuple[int, str]:
    """(exp, sig) for ``path``. The web app checks these with the same secret (web/src/lib/signing.ts)."""
    exp = int(time.time()) + ttl
    return exp, _sign(f"{path}|{exp}".encode(), purpose)


def sign_path(path: str, ttl: int, purpose: str = "media") -> str:
    """Return ``path?exp=..&sig=..`` valid for ``ttl`` seconds."""
    exp, sig = sign(path, ttl, purpose)
    return f"{path}?exp={exp}&sig={sig}"


def check_signed(path: str, exp: int, sig: str, purpose: str = "media") -> bool:
    if exp < time.time():
        return False
    return hmac.compare_digest(sig, _sign(f"{path}|{exp}".encode(), purpose))


def new_link_token() -> tuple[str, str]:
    """A review-link token and the hash we store (the token itself is never stored)."""
    token = secrets.token_urlsafe(24)
    return token, hashlib.sha256(token.encode()).hexdigest()


def hash_link_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
