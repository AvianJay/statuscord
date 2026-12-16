"""Shared FastAPI dependencies, errors and helpers."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.responses import JSONResponse

from ..runtime import Runtime
from ..security.ratelimit import RateLimiter, client_ip
from ..storage.repo import UserRecord
from .lanyard import error

SESSION_COOKIE = "statuscord_session"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}


async def api_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(error(exc.code, exc.message), status_code=exc.status, headers=exc.headers)


def get_runtime(request: Request) -> Runtime:
    return request.app.state.runtime


class RateLimit:
    """Dependency factory: ``Depends(RateLimit("api"))``."""

    def __init__(self, bucket: str) -> None:
        self.bucket = bucket

    def __call__(self, request: Request) -> None:
        limiters: dict[str, RateLimiter] = request.app.state.limiters
        rt: Runtime = request.app.state.runtime
        ip = client_ip(request, rt.settings.trust_forwarded_headers)
        if "discordbot" in request.headers.get("user-agent", "").lower() and "crawler" in limiters:
            allowed, retry_after = limiters["crawler"].hit(f"crawler:{ip}")
        else:
            allowed, retry_after = limiters[self.bucket].hit(f"{self.bucket}:{ip}")
        if not allowed:
            raise ApiError(
                429,
                "rate_limited",
                "Too many requests, slow down.",
                {"Retry-After": str(max(1, int(retry_after + 0.5)))},
            )


@dataclass(slots=True)
class SessionUser:
    record: UserRecord
    csrf_token: str
    token: str


async def optional_session(request: Request, rt: Runtime = Depends(get_runtime)) -> SessionUser | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    session = await rt.repo.get_session(token)
    if session is None:
        return None
    record = await rt.repo.get_user(session.user_id)
    if record is None:
        return None
    return SessionUser(record=record, csrf_token=session.csrf_token, token=token)


async def require_session(user: SessionUser | None = Depends(optional_session)) -> SessionUser:
    if user is None:
        raise ApiError(401, "unauthorized", "Log in with Discord first.")
    return user


async def require_csrf(request: Request, user: SessionUser = Depends(require_session)) -> SessionUser:
    """State-changing dashboard requests must echo the session's CSRF token in a header."""
    from ..security.tokens import constant_time_equals

    sent = request.headers.get("x-csrf-token", "")
    if not sent or not constant_time_equals(sent, user.csrf_token):
        raise ApiError(403, "invalid_csrf", "Missing or invalid CSRF token.")
    return user


async def api_key_user(request: Request, rt: Runtime = Depends(get_runtime)) -> str:
    header = request.headers.get("authorization", "").strip()
    if header.lower().startswith("bearer "):
        header = header[7:].strip()
    user_id = await rt.repo.user_for_api_key(header) if header else None
    if user_id is None:
        raise no_permission()
    return user_id


def no_permission() -> ApiError:
    """Lanyard's error for a missing/invalid API key or a key used on another user's resource."""
    return ApiError(401, "no_permission", "You do not have permission to access this resource")
