"""Dashboard API for the logged-in user (cookie session + CSRF header for writes)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from ..models.settings import CONSENT_VERSION, CardConfig, ProfileOverrides, Visibility, validate_slug
from ..presence.bus import Event, EventType
from ..runtime import Runtime
from ..storage.repo import RepoError
from .deps import SESSION_COOKIE, ApiError, RateLimit, SessionUser, get_runtime, require_csrf, require_session
from .lanyard import success

router = APIRouter(prefix="/api/me", tags=["dashboard"], dependencies=[Depends(RateLimit("dashboard"))])


def links_for(rt: Runtime, user_id: str, slug: str | None) -> dict[str, str]:
    pub, api = rt.settings.public_url, rt.settings.effective_api_url
    ws = api.replace("https://", "wss://").replace("http://", "ws://")
    return {
        "profile": f"{pub}/@{slug}" if slug else f"{pub}/u/{user_id}",
        "profile_by_id": f"{pub}/u/{user_id}",
        "embed": f"{pub}/embed/{user_id}",
        "card_svg": f"{pub}/card/{user_id}.svg",
        "card_png": f"{pub}/card/{user_id}.png",
        "badge_svg": f"{pub}/badge/{user_id}.svg",
        "api": f"{api}/v1/users/{user_id}",
        "api_snapshot": f"{api}/v1/users/{user_id}/snapshot",
        "component_embed": f"{api}/v1/users/{user_id}/component-embed",
        "socket": f"{ws}/socket",
    }


async def _me_payload(rt: Runtime, user: SessionUser) -> dict[str, Any]:
    record = user.record
    du = await rt.profiles.discord_user(record)
    profile = rt.profiles.build(du, record)
    return {
        "user": {
            "id": record.id,
            "username": profile.username,
            "display_name": profile.display_name,
            "avatar_url": profile.avatar.url,
        },
        "public": record.public,
        "consented_at": record.consented_at.isoformat() if record.consented_at else None,
        "consent_version": record.consent_version,
        "current_consent_version": CONSENT_VERSION,
        "slug": record.slug,
        "visibility": record.visibility.model_dump(mode="json"),
        "profile": record.overrides.model_dump(mode="json"),
        "card": record.card.model_dump(mode="json"),
        "api_key_prefix": await rt.repo.api_key_prefix(record.id),
        "presence_observed": (await rt.store.get(record.id)) is not None,
        "home_guild_invite": rt.settings.discord_invite_url,
        "auto_join_available": rt.settings.auto_join_available,
        "links": links_for(rt, record.id, record.slug),
        "declarable_badges": rt.badges.declarable_options(),
        "themes": rt.renderer.theme_summaries() if rt.renderer is not None else [],
        "widgets_available": rt.renderer.available_widgets() if rt.renderer is not None else [],
        "png_enabled": rt.settings.png_backend.value != "none",
        "csrf_token": user.csrf_token,
    }


@router.get("")
async def get_me(
    user: SessionUser = Depends(require_session), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    return JSONResponse(success(await _me_payload(rt, user)), headers={"Cache-Control": "no-store"})


class PublicationBody(BaseModel):
    public: bool
    acknowledge: bool = False
    """Must be ``true`` when enabling publication: the user confirms they understand what is published."""


@router.put("/publication")
async def set_publication(
    body: PublicationBody, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    if body.public and not body.acknowledge:
        raise ApiError(400, "consent_required", "Publishing requires explicit acknowledgement.")
    if body.public and not user.record.slug:
        # Default profile URL: the Discord username, if it is free and valid.
        try:
            du = await rt.profiles.discord_user(user.record)
            await rt.repo.set_slug(user.record.id, validate_slug(du.username))
        except (ValueError, RepoError):
            pass
    await rt.set_publication(user.record.id, body.public)
    return JSONResponse({"success": True})


def _parse[M: BaseModel](model: type[M], body: dict[str, Any]) -> M:
    try:
        return model.model_validate(body)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()))
        raise ApiError(400, "invalid_settings", f"{where}: {first.get('msg', 'invalid value')}") from exc


@router.put("/visibility")
async def put_visibility(
    body: dict[str, Any], user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    vis = _parse(Visibility, body)
    await rt.repo.save_settings(user.record.id, visibility=vis)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return JSONResponse(success(vis.model_dump(mode="json")))


@router.put("/profile")
async def put_profile(
    body: dict[str, Any], user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    overrides = _parse(ProfileOverrides, body)
    unknown = [b for b in overrides.declared_badges if b not in rt.badges.declarable]
    if unknown:
        raise ApiError(400, "invalid_badge", f"Unknown badge ids: {', '.join(unknown[:5])}")
    await rt.repo.save_settings(user.record.id, overrides=overrides)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return JSONResponse(success(overrides.model_dump(mode="json")))


@router.put("/card")
async def put_card(
    body: dict[str, Any], user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    card = _parse(CardConfig, body)
    if rt.renderer is not None:
        try:
            card = rt.renderer.validate_card(card)
        except ValueError as exc:
            raise ApiError(400, "invalid_card", str(exc)) from exc
    await rt.repo.save_settings(user.record.id, card=card)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return JSONResponse(success(card.model_dump(mode="json")))


class SlugBody(BaseModel):
    slug: str | None


@router.put("/slug")
async def put_slug(
    body: SlugBody, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    slug = None
    if body.slug:
        try:
            slug = validate_slug(body.slug)
        except ValueError as exc:
            raise ApiError(400, "invalid_slug", str(exc)) from exc
    try:
        await rt.repo.set_slug(user.record.id, slug)
    except RepoError as exc:
        raise ApiError(409, exc.code, exc.message) from exc
    return JSONResponse(success({"slug": slug, "links": links_for(rt, user.record.id, slug)}))


@router.post("/api-key")
async def create_api_key(
    user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    key = await rt.repo.create_api_key(user.record.id)
    return JSONResponse(
        success({"key": key, "note": "Shown once. Creating a new key revokes the old one."}),
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/api-key")
async def delete_api_key(
    user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    await rt.repo.revoke_api_keys(user.record.id)
    return JSONResponse({"success": True})


@router.get("/export")
async def export(
    user: SessionUser = Depends(require_session), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    record = user.record
    data = {
        "id": record.id,
        "public": record.public,
        "consented_at": record.consented_at.isoformat() if record.consented_at else None,
        "consent_version": record.consent_version,
        "slug": record.slug,
        "visibility": record.visibility.model_dump(mode="json"),
        "profile": record.overrides.model_dump(mode="json"),
        "card": record.card.model_dump(mode="json"),
        "discord_user_cache": record.discord_user,
        "premium_type": record.premium_type,
        "kv": await rt.repo.kv_all(record.id),
        "note": "Presence is not stored in the database; only the current presence is held in memory.",
    }
    return JSONResponse(
        success(data),
        headers={
            "Content-Disposition": "attachment; filename=statuscord-export.json",
            "Cache-Control": "no-store",
        },
    )


@router.delete("")
async def delete_me(
    user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    await rt.delete_user(user.record.id)
    response = JSONResponse({"success": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
