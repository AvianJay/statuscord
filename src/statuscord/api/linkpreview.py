"""Discord link previews: Component Embed JSON, oEmbed, and the ``<head>`` tags for profile pages.

Layer A — Open Graph (rendered by the profile page template; required fallback).
Layer B — Component Embed (inline ``<script id="discord:component-embed">`` in the profile page;
          the JSON endpoint below can also be used with ``<link rel="discord:component-embed">``
          when the API host is the site host, a subdomain of it, or its parent domain).
oEmbed  — provides the author line (``author_name``/``author_url``) and provider name.
"""

from __future__ import annotations

import re
from html import escape
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from markupsafe import Markup

from ..discord.components import build_component_embed, component_embed_script
from ..models.snapshot import UserSnapshot
from ..runtime import Runtime
from .deps import ApiError, RateLimit, get_runtime

router = APIRouter(tags=["link-previews"])

_PROFILE_PATH = re.compile(r"^/(?:@(?P<slug>[A-Za-z0-9._-]{2,32})|u/(?P<id>\d{15,21}))/?$")


def component_embed_payload(
    rt: Runtime, snapshot: UserSnapshot, *, diagnostics: dict | None = None
) -> dict | None:
    return build_component_embed(
        snapshot,
        profile_url=rt.profile_url(snapshot.user_id, snapshot.slug),
        emojis=rt.emojis(),
        diagnostics=diagnostics,
        app_emoji=rt.settings.discord_component_embed_app_emoji,
    )


def profile_head_tags(rt: Runtime, snapshot: UserSnapshot) -> Markup:
    """Server-rendered tags for a *public* profile page ``<head>`` (Component Embed + oEmbed link).

    Must never be called for non-public profiles. Open Graph tags are emitted by the page template.
    """
    parts: list[str] = []
    payload = component_embed_payload(rt, snapshot)
    if payload is not None:
        parts.append(component_embed_script(payload))
    page = rt.profile_url(snapshot.user_id, snapshot.slug)
    oembed = f"{rt.settings.public_url}/oembed?url={quote(page, safe='')}"
    parts.append(
        f'<link rel="alternate" type="application/json+oembed" href="{escape(oembed)}" '
        f'title="{escape(snapshot.profile.display_name)}">'
    )
    # JSON is encoded for the script data context, and the two attribute values are HTML escaped.
    return Markup("\n".join(parts))  # noqa: S704


@router.get("/v1/users/{ident}/component-embed", dependencies=[Depends(RateLimit("api"))])
async def component_embed(ident: str, rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    """Raw Component Embed payload (``{"component": {...}}``) — no envelope, as Discord expects."""
    snapshot = await rt.snapshots.public_snapshot(ident)
    if snapshot is None:
        raise ApiError(404, "user_not_monitored", "User is not being monitored by Statuscord.")
    payload = component_embed_payload(rt, snapshot)
    if payload is None:
        raise ApiError(404, "embed_too_large", "No visible components fit this layout; use Open Graph.")
    return JSONResponse(
        payload,
        headers={"Cache-Control": "public, max-age=60"},
        media_type="application/vnd.discord.component-embed+json",
    )


@router.get("/oembed", dependencies=[Depends(RateLimit("api"))])
async def oembed(url: str = Query(max_length=2048), rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    parts = urlsplit(url)
    public = urlsplit(rt.settings.public_url)
    match = _PROFILE_PATH.match(parts.path or "")
    if parts.netloc.lower() != public.netloc.lower() or match is None:
        raise ApiError(404, "not_found", "Not a Statuscord profile URL.")
    snapshot = await rt.snapshots.public_snapshot(match.group("slug") or match.group("id"))
    if snapshot is None:
        raise ApiError(404, "user_not_monitored", "User is not being monitored by Statuscord.")
    profile = snapshot.profile
    data = {
        "version": "1.0",
        "type": "link",
        "title": f"{profile.display_name} (@{profile.username})"[:70],
        "author_name": profile.display_name,
        "author_url": rt.profile_url(snapshot.user_id, snapshot.slug),
        "provider_name": "Statuscord",
        "provider_url": rt.settings.public_url,
        "thumbnail_url": profile.avatar.static_url or profile.avatar.url,
        "thumbnail_width": 256,
        "thumbnail_height": 256,
    }
    return JSONResponse(
        data, headers={"Cache-Control": "public, max-age=300", "Access-Control-Allow-Origin": "*"}
    )
