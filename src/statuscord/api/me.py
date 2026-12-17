"""Dashboard API for the logged-in user (cookie session + CSRF header for writes)."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from ..assets.emoji import guild_tag_emoji_name
from ..discord.components import activity_options
from ..models.customization import MAX_IMPORT, MAX_LAYOUT, EmbedLayout, ProfileImport
from ..models.settings import CONSENT_VERSION, CardConfig, ProfileOverrides, Visibility, validate_slug
from ..presence.bus import Event, EventType
from ..runtime import Runtime
from ..storage.repo import RepoError
from .deps import SESSION_COOKIE, ApiError, RateLimit, SessionUser, get_runtime, require_csrf, require_session
from .lanyard import success
from .linkpreview import component_embed_payload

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
        "profile_import": record.imported.model_dump(mode="json", exclude_defaults=True)
        if record.imported
        else None,
        "component_layout": record.embed_layout.model_dump(mode="json"),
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


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    value = dict(items)
    if len(value) != len(items):
        raise ValueError("duplicate keys")
    return value


async def _limited_json(request: Request, limit: int, versions: tuple[int, ...] = (1,)) -> dict[str, Any]:
    """Bound input *before* decoding, including chunked transfers. Never echo the body."""
    if request.headers.get("content-type", "").partition(";")[0].lower().strip() != "application/json":
        raise ApiError(415, "invalid_format", "Expected application/json.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > limit:
            raise ApiError(413, "too_large", f"Input exceeds {limit // 1024} KiB.")
        raw.extend(chunk)
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if (
            not isinstance(data, dict)
            or type(data.get("version")) is not int
            or data["version"] not in versions
        ):
            raise ValueError
    except (ValueError, RecursionError) as exc:
        raise ApiError(400, "invalid_format", "Expected a supported versioned JSON object.") from exc
    return data


def _private(result: Any) -> JSONResponse:
    return JSONResponse(success(result), headers={"Cache-Control": "no-store"})


@router.put("/profile-import")
async def put_import(
    request: Request, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    """Only selected fields are submitted, never the original Discord response."""
    raw = await _limited_json(request, MAX_IMPORT, (1, 2))
    try:
        imported = ProfileImport.model_validate(raw)
    except (ValidationError, RecursionError) as exc:
        raise ApiError(
            400, "invalid_import", "Invalid profile fields. Review your export and try again."
        ) from exc
    if imported.user_id != user.record.id:
        raise ApiError(400, "wrong_account", "The export must belong to your signed-in Discord account.")
    saved = imported.model_dump(mode="json", exclude_defaults=True)
    if not (set(saved) - {"version", "user_id", "profile", "generated_at", "source"}) and not (
        set(saved.get("profile", {})) - {"id"}
    ):
        raise ApiError(400, "empty_import", "Select at least one field to share.")
    await rt.repo.save_extra(user.record.id, imported)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return _private(saved)


@router.delete("/profile-import")
async def delete_import(
    user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    await rt.repo.save_extra(user.record.id, None)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return _private(None)


async def _layout(request: Request) -> EmbedLayout:
    try:
        return EmbedLayout.model_validate(await _limited_json(request, MAX_LAYOUT))
    except (ValidationError, RecursionError) as exc:
        # Do not reflect values or arbitrary keys from an imported file.
        first = (
            exc.errors(include_input=False, include_url=False)[0] if isinstance(exc, ValidationError) else {}
        )
        location = next(iter(first.get("loc", ())), "")
        field = location if location in EmbedLayout.model_fields else "layout"
        raise ApiError(400, "invalid_layout", f"Check the {field} settings in your layout.") from exc


@router.put("/component-layout")
async def put_layout(
    request: Request, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    layout = await _layout(request)
    await rt.repo.save_extra(user.record.id, layout)
    await rt.bus.publish(Event(EventType.PROFILE, user.record.id))
    return _private(layout.model_dump(mode="json"))


@router.post("/component-preview")
async def preview_layout(
    request: Request, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    """Run the exact public renderer on a private draft. Do not publish or save."""
    layout = await _layout(request)
    snapshot = await rt.snapshots.build(replace(user.record, embed_layout=layout))
    budget: dict[str, Any] = {}
    payload = component_embed_payload(rt, snapshot, diagnostics=budget)
    options = {key: name for key, name, _ in activity_options(snapshot.presence)}
    guild = snapshot.profile.primary_guild
    tag_icon = guild_tag_emoji_name(guild.guild_id, guild.badge) if guild else None
    # Draft previews never enqueue uploads. The dashboard can briefly recheck a
    # published tag while the collector is writing the shared emoji registry.
    pending_tag = bool(
        tag_icon
        and user.record.public
        and "identity" in layout.modules
        and "identity" in user.record.embed_layout.modules
        and rt.settings.emoji_auto_sync
        and rt.settings.discord_component_embed_app_emoji
        and rt.settings.discord_application_id
        and tag_icon not in (rt.emojis() or ())
    )
    return _private(
        {
            "layout": layout.model_dump(mode="json"),
            "pending_tag": pending_tag,
            "payload": payload,
            "budget": budget,
            "badges": [
                {
                    "id": b.id,
                    "name": b.name,
                    "description": "Verified"
                    if b.verified
                    else "Calculated"
                    if b.source == "derived"
                    else "User-provided",
                }
                for b in snapshot.profile.badges
            ],
            "activities": [{"id": k, "name": name, "description": ""} for k, name in options.items()],
        }
    )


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
        "profile_import": record.imported.model_dump(mode="json", exclude_defaults=True)
        if record.imported
        else None,
        "component_layout": record.embed_layout.model_dump(mode="json"),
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
