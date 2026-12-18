"""Discord OAuth2 login.

* Scopes: ``identify`` only by default. ``guilds.join`` is requested only when the user explicitly
  asks Statuscord to add them to the presence server (``/auth/login?join=1``).
* The OAuth2 access token is used once (read ``/users/@me``, optionally join the guild) and then
  discarded. Statuscord never stores Discord OAuth2 tokens. It does not revoke them either: revoking
  removes the user's whole authorization, so ``prompt=none`` could never skip the consent screen for
  returning users. The unused token expires on Discord's side.
* Logging in does NOT publish anything: publication is a separate, explicit opt-in.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from ..discord.normalize import sanitize_user
from ..discord.rest import DiscordHTTPError
from ..presence.bus import Event, EventType
from ..runtime import Runtime
from ..security.signing import sign, unsign
from .deps import SESSION_COOKIE, ApiError, RateLimit, SessionUser, get_runtime, require_csrf

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

STATE_COOKIE = "statuscord_oauth"


def _safe_next(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/dashboard"
    return value[:512]


def _redirect_uri(rt: Runtime) -> str:
    return f"{rt.settings.public_url}/auth/callback"


@router.get("/login", dependencies=[Depends(RateLimit("auth"))])
async def login(
    request: Request, join: bool = False, next: str | None = None, rt: Runtime = Depends(get_runtime)
) -> Response:
    if not rt.settings.oauth_enabled or rt.rest is None:
        raise ApiError(503, "oauth_disabled", "Discord login is not configured on this instance.")
    scopes = ["identify"]
    if join and rt.settings.auto_join_available:
        scopes.append("guilds.join")
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = rt.rest.authorize_url(
        redirect_uri=_redirect_uri(rt), scopes=scopes, state=state, code_challenge=challenge
    )
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        STATE_COOKIE,
        sign(
            {"s": state, "v": verifier, "n": _safe_next(next), "j": "guilds.join" in scopes},
            rt.settings.secret_key.get_secret_value(),
            max_age=600,
            purpose="oauth",
        ),
        max_age=600,
        httponly=True,
        secure=rt.settings.secure_cookies,
        samesite="lax",
        path="/auth",
    )
    return response


@router.get("/callback", dependencies=[Depends(RateLimit("auth"))])
async def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    rt: Runtime = Depends(get_runtime),
) -> Response:
    if rt.rest is None:
        raise ApiError(503, "oauth_disabled", "Discord login is not configured on this instance.")
    cookie = request.cookies.get(STATE_COOKIE)
    data = unsign(cookie, rt.settings.secret_key.get_secret_value(), purpose="oauth") if cookie else None
    if error:
        return RedirectResponse("/?login=cancelled", status_code=302)
    if not data or not code or not state or not secrets.compare_digest(str(data.get("s")), state):
        raise ApiError(400, "invalid_oauth_state", "Login session expired or invalid. Please try again.")

    try:
        token = await rt.rest.exchange_code(
            code=code, redirect_uri=_redirect_uri(rt), code_verifier=data["v"]
        )
    except DiscordHTTPError as exc:
        log.warning("oauth code exchange failed", extra={"status": exc.status})
        raise ApiError(400, "oauth_failed", "Discord rejected the login. Please try again.") from exc
    except httpx.HTTPError as exc:
        raise ApiError(502, "oauth_unavailable", "Could not reach Discord. Please try again.") from exc

    access_token = token.get("access_token") if isinstance(token, dict) else None
    if not access_token:
        raise ApiError(502, "oauth_failed", "Discord did not complete login. Please try again.")
    joined: bool | None = None
    try:
        me = await rt.rest.get_current_user(access_token)
    except (DiscordHTTPError, httpx.HTTPError) as exc:
        raise ApiError(502, "oauth_failed", "Could not load your Discord profile.") from exc
    if not isinstance(me, dict) or not me.get("id"):
        raise ApiError(502, "oauth_failed", "Discord returned an incomplete profile.")
    user_id = str(me["id"])
    if data.get("j") and rt.settings.auto_join_available:
        try:
            await rt.rest.add_guild_member(rt.settings.home_guild_ids[0], user_id, access_token)
            joined = True
        except (DiscordHTTPError, httpx.HTTPError):
            log.warning("guild join failed")
            joined = False
    # The access token goes out of scope here: never stored, and left to expire (see module docstring).

    premium_type = me.get("premium_type") if isinstance(me.get("premium_type"), int) else None
    record = await rt.repo.upsert_login(user_id, sanitize_user(me), premium_type)
    if record.public:
        # Reconcile refreshed public flags and subscription artwork for existing publishers only.
        await rt.bus.publish(Event(EventType.PROFILE, user_id))

    session_token, _csrf = await rt.repo.create_session(
        user_id, timedelta(days=rt.settings.session_max_age_days)
    )
    target = _safe_next(data.get("n"))
    if joined is not None:
        target += ("&" if "?" in target else "?") + f"joined={int(joined)}"
    response = RedirectResponse(target, status_code=302)
    response.delete_cookie(STATE_COOKIE, path="/auth")
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=rt.settings.session_max_age_days * 86400,
        httponly=True,
        secure=rt.settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout")
async def logout(user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)) -> Response:
    await rt.repo.delete_session(user.token)
    response = JSONResponse({"success": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
