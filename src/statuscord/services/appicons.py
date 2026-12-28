"""Application icons for activities that carry no artwork of their own.

A detected game (no Rich Presence integration) arrives with an ``application_id`` but no
``assets``. Discord's client then shows the application's icon, whose hash is only available
from the unauthenticated — and undocumented — ``GET /applications/{id}/rpc`` endpoint. Lookups
are anonymous, cached in memory and never block a snapshot for long: on any failure the activity
simply keeps its placeholder art.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from ..discord.cdn import Cdn
from ..discord.rest import USER_AGENT
from ..models.presence import Activity, Presence

log = logging.getLogger(__name__)
RPC = "https://discord.com/api/v10/applications/{}/rpc"
MAX_BYTES = 64 * 1024
MAX_ENTRIES = 4096
MAX_PER_PRESENCE = 4
REFRESH = 24 * 3600.0
RETRY = 300.0
ICON_SIZE = 160
_HASH = re.compile(r"^(?:a_)?[0-9a-f]{32}$")
_SNOWFLAKE = re.compile(r"^[0-9]{15,21}$")

# Test seam: the suite replaces this so no test ever reaches discord.com.
TRANSPORT: httpx.AsyncBaseTransport | None = None


def _needs_icon(activity: Activity) -> bool:
    if activity.is_custom_status or activity.is_spotify or not activity.application_id:
        return False
    return not (activity.large_image and activity.large_image.url)


class AppIconResolver:
    def __init__(self, cdn: Cdn, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.cdn = cdn
        self._client = httpx.AsyncClient(transport=transport or TRANSPORT, timeout=4, trust_env=False)
        self._slots = asyncio.Semaphore(4)
        # Bounded lock striping: concurrent cold reads of the same application share one fetch.
        self._locks = [asyncio.Lock() for _ in range(64)]
        self._cache: dict[str, tuple[float, str | None]] = {}
        self._rate_limited_until = 0.0

    async def close(self) -> None:
        await self._client.aclose()

    async def _fetch(self, app_id: str) -> tuple[str | None, float]:
        """Return ``(icon_hash, seconds_to_cache)``."""
        loop = asyncio.get_running_loop()
        if loop.time() < self._rate_limited_until:
            return None, RETRY
        # A fresh Request carries no bot/OAuth credentials, cookies or user identifiers.
        request = httpx.Request(
            "GET", RPC.format(app_id), headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        res = await self._client.send(request, stream=True, follow_redirects=False)
        try:
            if res.status_code == 429:
                retry = float(res.headers.get("retry-after", "60"))
                self._rate_limited_until = loop.time() + max(1, min(retry, 3600))
                return None, RETRY
            if res.status_code == 404:
                return None, REFRESH  # not an application Discord knows: stop asking
            if (
                res.status_code != 200
                or res.headers.get("content-type", "").split(";")[0] != "application/json"
            ):
                return None, RETRY
            data = bytearray()
            async for chunk in res.aiter_bytes():
                if len(data) + len(chunk) > MAX_BYTES:
                    return None, RETRY
                data.extend(chunk)
            body: Any = json.loads(data)
        finally:
            await res.aclose()
        icon = body.get("icon") if isinstance(body, dict) else None
        return (icon if isinstance(icon, str) and _HASH.fullmatch(icon) else None), REFRESH

    async def icon_hash(self, app_id: str) -> str | None:
        if not _SNOWFLAKE.fullmatch(app_id):
            return None
        loop = asyncio.get_running_loop()
        async with self._locks[hash(app_id) % len(self._locks)]:
            cached = self._cache.get(app_id)
            if cached and cached[0] > loop.time():
                return cached[1]
            try:
                async with asyncio.timeout(3), self._slots:
                    icon, ttl = await self._fetch(app_id)
            except (TimeoutError, httpx.HTTPError, ValueError, RecursionError):
                icon, ttl = None, RETRY
            if icon is None and cached and cached[1]:
                icon = cached[1]  # keep showing the last known icon through an outage
            if len(self._cache) >= MAX_ENTRIES and app_id not in self._cache:
                self._cache.clear()
            self._cache[app_id] = (loop.time() + ttl, icon)
            return icon

    async def enrich(self, presence: Presence) -> Presence:
        """Fill ``application_icon_url`` on activities that have an application but no artwork."""
        wanted: list[str] = []
        for activity in presence.activities:
            if _needs_icon(activity) and activity.application_id not in wanted:
                wanted.append(activity.application_id)  # type: ignore[arg-type]
        wanted = wanted[:MAX_PER_PRESENCE]
        if not wanted:
            return presence
        hashes = dict(zip(wanted, await asyncio.gather(*(self.icon_hash(a) for a in wanted)), strict=True))
        if not any(hashes.values()):
            return presence
        activities: list[Activity] = []
        for activity in presence.activities:
            icon = hashes.get(activity.application_id or "") if _needs_icon(activity) else None
            if icon:
                url = self.cdn.app_icon(activity.application_id, icon, size=ICON_SIZE)  # type: ignore[arg-type]
                activity = activity.model_copy(update={"application_icon_url": url})
            activities.append(activity)
        return presence.model_copy(update={"activities": activities})
