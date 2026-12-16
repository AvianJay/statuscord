"""HMAC-signed, expiring values for short-lived cookies (e.g. OAuth2 state)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

_DEV_KEY = "statuscord-development-signing-key"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict[str, Any], key: str, *, max_age: int, purpose: str) -> str:
    body = dict(payload, _exp=int(time.time()) + max_age, _p=purpose)
    raw = _b64(json.dumps(body, separators=(",", ":")).encode())
    mac = hmac.new((key or _DEV_KEY).encode(), raw.encode(), hashlib.sha256).digest()
    return f"{raw}.{_b64(mac)}"


def unsign(value: str, key: str, *, purpose: str) -> dict[str, Any] | None:
    try:
        raw, mac = value.split(".", 1)
        expected = hmac.new((key or _DEV_KEY).encode(), raw.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(mac)):
            return None
        body = json.loads(_unb64(raw))
    except (ValueError, TypeError):
        return None
    if not isinstance(body, dict) or body.get("_p") != purpose or int(body.get("_exp", 0)) < time.time():
        return None
    body.pop("_p", None)
    body.pop("_exp", None)
    return body
