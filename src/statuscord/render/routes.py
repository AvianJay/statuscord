"""Public rendering routes: profile pages, live embeds, SVG/PNG cards, badges, widgets, static files.

Every profile renderer uses a privacy-filtered snapshot of a *public* user (``public_record`` +
``snapshots.build``); unknown or private users get a 404 that does not distinguish the two cases.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ValidationError

from ..api.deps import ApiError, RateLimit, SessionUser, get_runtime, require_csrf
from ..api.linkpreview import profile_head_tags
from ..models.settings import CardConfig, ProfileOverrides, Visibility
from ..models.snapshot import UserSnapshot
from ..runtime import Runtime
from ..storage.repo import UserRecord
from .badge import BADGE_STYLES
from .engine import STANDALONE_WIDGETS, RenderEngine
from .i18n import Translator, image_language, page_language
from .png import PngUnavailable

router = APIRouter(tags=["rendering"])

_IDENT_RE = re.compile(r"^(?:\d{15,21}|@?[A-Za-z0-9][A-Za-z0-9._-]{0,30}[A-Za-z0-9])$")
CARD_CACHE = "public, max-age=30"
SVG_CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'"
NOT_FOUND = ("user_not_found", "This user is not on Statuscord or their profile is not public.")


def _engine(rt: Runtime) -> RenderEngine:
    engine = rt.renderer
    if not isinstance(engine, RenderEngine):  # pragma: no cover - app always installs the engine
        raise ApiError(503, "renderer_unavailable", "Rendering is not available.")
    return engine


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _html(
    engine: RenderEngine,
    t: Translator,
    body: str,
    *,
    status: int = 200,
    frame: bool = False,
    cache: str = "no-cache",
) -> HTMLResponse:
    return HTMLResponse(
        body,
        status_code=status,
        headers={
            "Content-Security-Policy": engine.csp(frame_ancestors="*" if frame else "'none'"),
            "Cache-Control": cache,
            "Content-Language": t.lang,
            "Vary": "Accept-Language, Cookie",
        },
    )


def _svg(body: str, t: Translator, *, cache: str = CARD_CACHE) -> Response:
    return Response(
        body,
        media_type="image/svg+xml; charset=utf-8",
        headers={"Cache-Control": cache, "Content-Security-Policy": SVG_CSP, "Content-Language": t.lang},
    )


async def _public(rt: Runtime, ident: str) -> tuple[UserRecord, UserSnapshot] | None:
    if not _IDENT_RE.fullmatch(ident or ""):
        return None
    record = await rt.snapshots.public_record(ident)
    if record is None:
        return None
    return record, await rt.snapshots.build(record)


async def _public_or_404(rt: Runtime, ident: str) -> tuple[UserRecord, UserSnapshot]:
    found = await _public(rt, ident)
    if found is None:
        raise ApiError(404, *NOT_FOUND)
    return found


# ---------------------------------------------------------------------------- pages
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing(request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    return _html(engine, t, engine.landing_page(t=t), cache="public, max-age=300")


@router.get("/legal", response_class=HTMLResponse, include_in_schema=False)
async def legal(request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    return _html(engine, t, engine.legal_page(t=t), cache="public, max-age=300")


@router.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
async def privacy(request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    return _html(engine, t, engine.privacy_page(t=t), cache="public, max-age=300")


async def _profile(request: Request, rt: Runtime, ident: str) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    found = await _public(rt, ident)
    if found is None:
        return _html(engine, t, engine.not_found_page(t=t), status=404)
    record, snapshot = found
    opts = engine.options_from_query(record.card, request.query_params, t=t)
    return _html(engine, t, engine.profile_page(snapshot, opts, head_tags=profile_head_tags(rt, snapshot)))


@router.get("/@{slug}", response_class=HTMLResponse, summary="Public profile page by custom URL")
async def profile_by_slug(slug: str, request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    return await _profile(request, rt, slug)


@router.get("/u/{user_id}", response_class=HTMLResponse, summary="Public profile page by Discord ID")
async def profile_by_id(user_id: str, request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    return await _profile(request, rt, user_id)


@router.get("/embed/{user_id}", response_class=HTMLResponse, summary="Live embeddable card (iframe)")
async def embed(user_id: str, request: Request, rt: Runtime = Depends(get_runtime)) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    q = request.query_params
    fragment, full = _truthy(q.get("fragment")), _truthy(q.get("full"))
    found = await _public(rt, user_id)
    if found is None:
        return _html(
            engine, t, "" if fragment else engine.not_found_page(embed=True, t=t), status=404, frame=True
        )
    record, snapshot = found
    opts = engine.options_from_query(record.card, q, t=t)
    if fragment:
        key = engine.cache_key("embed.fragment", snapshot, opts, "full" if full else "")
        body = await engine.cache.get_or_create(
            key, _async(lambda: engine.embed_fragment(snapshot, opts, full=full))
        )
        return _html(engine, t, str(body), frame=True)
    return _html(engine, t, engine.embed_page(snapshot, opts, full=full), frame=True)


def _async(fn: Any) -> Any:
    async def run() -> Any:
        return fn()

    return run


# ---------------------------------------------------------------------------- images
@router.get("/card/{user_id}.svg", dependencies=[Depends(RateLimit("render"))], summary="SVG profile card")
async def card_svg(user_id: str, request: Request, rt: Runtime = Depends(get_runtime)) -> Response:
    engine = _engine(rt)
    record, snapshot = await _public_or_404(rt, user_id)
    t = image_language(request)
    opts = engine.options_from_query(record.card, request.query_params, t=t)
    key = engine.cache_key("card.svg", snapshot, opts)
    body = await engine.cache.get_or_create(key, lambda: engine.card_svg(snapshot, opts))
    return _svg(str(body), t)


@router.get("/card/{user_id}.png", dependencies=[Depends(RateLimit("render"))], summary="PNG profile card")
async def card_png(user_id: str, request: Request, rt: Runtime = Depends(get_runtime)) -> Response:
    engine = _engine(rt)
    if not engine.png_enabled:
        raise ApiError(503, "png_unavailable", "PNG rendering is disabled on this server; use the SVG card.")
    record, snapshot = await _public_or_404(rt, user_id)
    t = image_language(request)
    opts = replace(engine.options_from_query(record.card, request.query_params, t=t), animate=False)
    key = engine.cache_key("card.png", snapshot, opts)
    try:
        body = await engine.cache.get_or_create(key, lambda: engine.card_png(snapshot, opts))
    except PngUnavailable as exc:
        raise ApiError(503, "png_unavailable", str(exc)) from exc
    return Response(
        body, media_type="image/png", headers={"Cache-Control": CARD_CACHE, "Content-Language": t.lang}
    )


@router.get("/badge/{user_id}.svg", dependencies=[Depends(RateLimit("render"))], summary="Status badge (SVG)")
async def badge_svg(
    user_id: str,
    request: Request,
    style: str = "flat",
    label: str | None = None,
    show: str | None = None,
    rt: Runtime = Depends(get_runtime),
) -> Response:
    engine = _engine(rt)
    _record, snapshot = await _public_or_404(rt, user_id)
    t = image_language(request)
    style = style if style in BADGE_STYLES else "flat"
    label = label[:64] if label is not None else None
    show = show[:128] if show else None
    key = engine.cache_key("badge", snapshot, None, json.dumps([style, label, show, t.lang]))
    body = await engine.cache.get_or_create(
        key, _async(lambda: engine.badge_svg(snapshot, style=style, label=label, show=show, t=t))
    )
    return _svg(str(body), t)


@router.get(
    "/widget/{user_id}/{name}.svg", dependencies=[Depends(RateLimit("render"))], summary="Widget (SVG)"
)
async def widget_svg(
    user_id: str, name: str, request: Request, rt: Runtime = Depends(get_runtime)
) -> Response:
    engine = _engine(rt)
    if name not in STANDALONE_WIDGETS:
        raise ApiError(404, "unknown_widget", f"Widgets: {', '.join(STANDALONE_WIDGETS)}")
    record, snapshot = await _public_or_404(rt, user_id)
    t = image_language(request)
    opts = engine.options_from_query(record.card, request.query_params, t=t)
    key = engine.cache_key(f"widget.svg.{name}", snapshot, opts)
    body = await engine.cache.get_or_create(key, lambda: engine.widget_svg(snapshot, name, opts))
    return _svg(str(body), t)


@router.get(
    "/widget/{user_id}/{name}.html", dependencies=[Depends(RateLimit("render"))], summary="Widget (HTML)"
)
async def widget_html(
    user_id: str, name: str, request: Request, rt: Runtime = Depends(get_runtime)
) -> HTMLResponse:
    engine = _engine(rt)
    t = page_language(request)
    if name not in STANDALONE_WIDGETS:
        return _html(engine, t, engine.not_found_page(embed=True, t=t), status=404, frame=True)
    found = await _public(rt, user_id)
    if found is None:
        return _html(engine, t, engine.not_found_page(embed=True, t=t), status=404, frame=True)
    record, snapshot = found
    opts = engine.options_from_query(record.card, request.query_params, t=t)
    if _truthy(request.query_params.get("fragment")):
        return _html(engine, t, engine.widget_html_fragment(snapshot, name, opts), frame=True)
    return _html(engine, t, engine.widget_page(snapshot, name, opts), frame=True)


# ---------------------------------------------------------------------------- static files
@router.get("/static/{name}", include_in_schema=False)
async def static_file(name: str, request: Request, rt: Runtime = Depends(get_runtime)) -> Response:
    engine = _engine(rt)
    asset = engine.static.get(name)
    if asset is None:
        return Response("Not found", status_code=404, media_type="text/plain")
    etag = f'"{asset.etag}"'
    versioned = request.query_params.get("v") == asset.etag
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=31536000, immutable" if versioned else "public, max-age=300",
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(asset.body, media_type=asset.content_type, headers=headers)


# ---------------------------------------------------------------------------- dashboard preview
def _draft[M: BaseModel](model: type[M], value: Any, field: str) -> M:
    try:
        return model.model_validate(value)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in (field, *first.get("loc", ())))
        raise ApiError(400, "invalid_settings", f"{where}: {first.get('msg', 'invalid value')}") from exc


@router.post(
    "/api/me/preview",
    tags=["dashboard"],
    dependencies=[Depends(RateLimit("dashboard"))],
    summary="Render an unsaved preview of your card",
)
async def preview(
    request: Request, user: SessionUser = Depends(require_csrf), rt: Runtime = Depends(get_runtime)
) -> Response:
    engine = _engine(rt)
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ApiError(400, "invalid_json", "Request body must be JSON.") from exc
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
    unknown = set(body) - {"visibility", "profile", "card", "format"}
    if unknown:
        raise ApiError(
            400, "invalid_settings", f"unknown fields: {', '.join(sorted(map(str, unknown)))[:100]}"
        )
    fmt = body.get("format", "html")
    if fmt not in ("html", "svg"):
        raise ApiError(400, "invalid_format", "format must be 'html' or 'svg'.")

    record = user.record
    visibility = (
        _draft(Visibility, body["visibility"], "visibility") if "visibility" in body else record.visibility
    )
    overrides = (
        _draft(ProfileOverrides, body["profile"], "profile") if "profile" in body else record.overrides
    )
    unknown_badges = [b for b in overrides.declared_badges if b not in rt.badges.declarable]
    if unknown_badges:
        raise ApiError(400, "invalid_badge", f"Unknown badge ids: {', '.join(unknown_badges[:5])}")
    card = _draft(CardConfig, body["card"], "card") if "card" in body else record.card
    try:
        card = engine.validate_card(card)
    except ValueError as exc:
        raise ApiError(400, "invalid_card", str(exc)) from exc

    draft = replace(record, visibility=visibility, overrides=overrides, card=card)  # never persisted
    snapshot = await rt.snapshots.build(draft)
    t = page_language(request)
    opts = engine.options(card, t=t)
    if fmt == "svg":
        return _svg(await engine.card_svg(snapshot, opts), t, cache="no-store")
    return HTMLResponse(
        engine.preview_html(snapshot, opts),
        headers={
            "Content-Security-Policy": engine.csp(sandbox=True),
            "Cache-Control": "no-store",
            "Content-Language": t.lang,
        },
    )
