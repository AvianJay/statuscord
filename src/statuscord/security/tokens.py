"""Opaque tokens (API keys, sessions, CSRF) and their server-side hashes."""

from __future__ import annotations

import hashlib
import hmac
import secrets

_DEV_PEPPER = "statuscord-development-pepper-do-not-use-in-production"


def new_token(prefix: str = "", nbytes: int = 32) -> str:
    return prefix + secrets.token_urlsafe(nbytes)


def hash_token(token: str, pepper: str) -> str:
    """HMAC-SHA256 so a leaked database alone cannot be used to forge or verify tokens."""
    key = (pepper or _DEV_PEPPER).encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
