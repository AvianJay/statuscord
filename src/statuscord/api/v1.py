"""Public REST API (``/v1``)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from ..models.common import is_snowflake
from ..models.snapshot import UserSnapshot
from ..presence.bus import Event, EventType
from ..runtime import Runtime
from ..storage.repo import KV_ERROR, KV_MAX_VALUE_BYTES, RepoError
from .deps import ApiError, RateLimit, api_key_user, get_runtime, no_permission
from .lanyard import lanyard_presence, success

router = APIRouter(prefix="/v1", tags=["v1"])

NO_CACHE = {"Cache-Control": "no-cache, max-age=0"}


def _not_monitored() -> ApiError:
    return ApiError(
        404, "user_not_monitored", "User is not being monitored by Statuscord (not opted in or not public)."
    )


async def _snapshot(rt: Runtime, ident: str) -> UserSnapshot:
    snapshot = await rt.snapshots.public_snapshot(ident)
    if snapshot is None:
        raise _not_monitored()
    return snapshot


@router.get("/users/@me", dependencies=[Depends(RateLimit("api"))])
async def get_me_lanyard(
    authed: str = Depends(api_key_user), rt: Runtime = Depends(get_runtime)
) -> JSONResponse:
    """Lanyard-compatible presence of the API key's owner (``Authorization: <key>``)."""
    snapshot = await _snapshot(rt, authed)
    return JSONResponse(success(lanyard_presence(snapshot)), headers=NO_CACHE)


@router.get("/users/{user_id}", dependencies=[Depends(RateLimit("api"))])
async def get_user_lanyard(user_id: str, rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    """Lanyard-compatible presence (drop-in for ``api.lanyard.rest/v1/users/:id``)."""
    if not is_snowflake(user_id):
        raise ApiError(400, "invalid_user_id", "User ID must be a Discord snowflake.")
    snapshot = await _snapshot(rt, user_id)
    return JSONResponse(success(lanyard_presence(snapshot)), headers=NO_CACHE)


@router.get("/users/{ident}/snapshot", dependencies=[Depends(RateLimit("api"))])
async def get_user_snapshot(ident: str, rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    """Normalized Statuscord snapshot (profile + presence + kv). Accepts an ID or a profile slug."""
    snapshot = await _snapshot(rt, ident)
    return JSONResponse(success(snapshot.model_dump(mode="json")), headers=NO_CACHE)


@router.get("/users/{ident}/presence", dependencies=[Depends(RateLimit("api"))])
async def get_user_presence(ident: str, rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    snapshot = await _snapshot(rt, ident)
    data = snapshot.presence.model_dump(mode="json")
    data["user_id"] = snapshot.user_id
    data["known"] = snapshot.presence_known
    return JSONResponse(success(data), headers=NO_CACHE)


@router.get("/users/{ident}/profile", dependencies=[Depends(RateLimit("api"))])
async def get_user_profile(ident: str, rt: Runtime = Depends(get_runtime)) -> JSONResponse:
    snapshot = await _snapshot(rt, ident)
    return JSONResponse(success(snapshot.profile.model_dump(mode="json")), headers=NO_CACHE)


# ---------------------------------------------------------------------- key/value (Lanyard-compatible)
#
# Same contract as Lanyard: raw ``Authorization: <key>`` header (``Bearer`` also accepted), ``:id`` may be
# ``@me``, success is ``204 No Content``, DELETE never validates. Validation errors use Lanyard's codes and
# messages but HTTP 400 (Lanyard answers 404 there; see docs/api.md).

KV_PATCH_MAX_BYTES = 1024 * 1024


def _own(user_id: str, authed: str) -> str:
    if user_id not in ("@me", authed):
        raise no_permission()
    return authed


async def _read_body(request: Request, limit: int) -> bytes | None:
    """Read at most ``limit`` bytes; ``None`` if the body is larger."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


async def _publish_kv(rt: Runtime, user_id: str) -> None:
    await rt.bus.publish(Event(EventType.KV, user_id))


def _kv_error(exc: RepoError) -> ApiError:
    return ApiError(400, exc.code, str(exc))


@router.put("/users/{user_id}/kv/{key}", status_code=204, dependencies=[Depends(RateLimit("kv"))])
async def kv_put(
    user_id: str,
    key: str,
    request: Request,
    authed: str = Depends(api_key_user),
    rt: Runtime = Depends(get_runtime),
) -> Response:
    user_id = _own(user_id, authed)
    body = await _read_body(request, KV_MAX_VALUE_BYTES)
    try:
        if body is None:
            raise RepoError(KV_ERROR, f"value must be {KV_MAX_VALUE_BYTES} bytes or less")
        try:
            value = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RepoError(KV_ERROR, "value must be a UTF-8 string") from exc
        await rt.repo.kv_set_many(user_id, {key: value})
    except RepoError as exc:
        raise _kv_error(exc) from exc
    await _publish_kv(rt, user_id)
    return Response(status_code=204)


@router.patch("/users/{user_id}/kv", status_code=204, dependencies=[Depends(RateLimit("kv"))])
async def kv_patch(
    user_id: str, request: Request, authed: str = Depends(api_key_user), rt: Runtime = Depends(get_runtime)
) -> Response:
    user_id = _own(user_id, authed)
    body = await _read_body(request, KV_PATCH_MAX_BYTES)
    if body is None:
        raise ApiError(413, "payload_too_large", "Body too large.")
    try:
        items: Any = json.loads(body)
    except ValueError:
        items = None
    if not isinstance(items, dict):
        raise ApiError(400, "invalid_kv_value", "body must be an object")
    try:
        await rt.repo.kv_set_many(user_id, items)
    except RepoError as exc:
        raise _kv_error(exc) from exc
    await _publish_kv(rt, user_id)
    return Response(status_code=204)


@router.delete("/users/{user_id}/kv/{key}", status_code=204, dependencies=[Depends(RateLimit("kv"))])
async def kv_delete(
    user_id: str, key: str, authed: str = Depends(api_key_user), rt: Runtime = Depends(get_runtime)
) -> Response:
    user_id = _own(user_id, authed)
    await rt.repo.kv_delete(user_id, key)
    await _publish_kv(rt, user_id)
    return Response(status_code=204)
