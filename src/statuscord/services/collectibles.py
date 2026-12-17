"""Anonymous, read-through product catalog shared by all Statuscord profiles."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.exc import SQLAlchemyError

from ..discord.collectibles import KINDS, NumericFrameLayer, parse_product, snowflake
from ..discord.rest import USER_AGENT
from ..models.common import utcnow
from ..models.customization import Cosmetic
from ..models.profile import Profile
from ..storage.repo import Repository

log = logging.getLogger(__name__)
PRODUCTS = "https://discord.com/api/v10/collectibles-products/"
MAX_PRODUCT_BYTES = 256 * 1024
REFRESH = timedelta(days=1)
RETRY = timedelta(minutes=5)
STALE_LIMIT = timedelta(days=7)


class CollectibleResolver:
    def __init__(self, repo: Repository, *, transport: httpx.AsyncBaseTransport | None = None):
        self.repo = repo
        self._client = httpx.AsyncClient(transport=transport, timeout=4, trust_env=False)
        self._slots = asyncio.Semaphore(4)
        # Bounded lock striping: concurrent cold reads of the same SKU share one fetch.
        self._locks = [asyncio.Lock() for _ in range(64)]
        self._rate_limited_until = 0.0

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, sku: str, *, include_bundles: bool = False) -> Any:
        if asyncio.get_running_loop().time() < self._rate_limited_until:
            return None
        # A fresh Request bypasses even client-level cookies. No DiscordRest bot/OAuth
        # headers, query credentials, user IDs, or redirects are involved.
        url = PRODUCTS + sku + ("?include_bundles=true" if include_bundles else "")
        request = httpx.Request("GET", url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        res = await self._client.send(request, stream=True, follow_redirects=False)
        try:
            if res.status_code == 429:
                retry = float(res.headers.get("retry-after", "60"))
                self._rate_limited_until = asyncio.get_running_loop().time() + max(1, min(retry, 3600))
            if (
                res.status_code != 200
                or res.headers.get("content-type", "").split(";")[0] != "application/json"
            ):
                return None
            data = bytearray()
            async for chunk in res.aiter_bytes():
                if len(data) + len(chunk) > MAX_PRODUCT_BYTES:
                    return None
                data.extend(chunk)
            return json.loads(data)
        finally:
            await res.aclose()

    async def _lookup(self, sku: str) -> Cosmetic | None:
        now = utcnow()
        prior = await self.repo.collectible(sku)
        stale = None
        if prior and now - prior.fetched_at < STALE_LIMIT:
            if prior.item is not None:
                try:
                    cached = Cosmetic.model_validate(prior.item)
                    if cached.sku_id == sku and cached.type in KINDS.values():
                        stale = cached
                except ValueError:
                    pass
            if prior.refresh_at > now and (stale or prior.item is None):
                return stale

        try:
            async with asyncio.timeout(5), self._slots:
                raw = await self._get(sku)
                try:
                    product = parse_product(sku, raw, reference=stale)
                except NumericFrameLayer:
                    # Discord Web's product variant can supply the named enums for
                    # these same asset IDs. Never guess how an integer maps to a layer.
                    named = parse_product(sku, await self._get(sku, include_bundles=True))
                    product = parse_product(sku, raw, reference=named)
        except (TimeoutError, httpx.HTTPError, ValueError, RecursionError):
            product = None
        result = product or stale
        fetched_at = prior.fetched_at if prior and stale and not product else now
        try:
            await self.repo.cache_collectible(
                sku,
                result.model_dump(mode="json", exclude_none=True) if result else None,
                fetched_at,
                now + (REFRESH if product else RETRY),
            )
        except SQLAlchemyError:
            # Another worker may have won the insert. Never log response bodies or SQL parameters.
            log.warning("collectible cache write unavailable")
        return result

    async def _enrich(self, item: Cosmetic) -> Cosmetic:
        sku = snowflake(item.sku_id)
        if not sku:
            return item
        try:
            async with self._locks[hash(sku) % len(self._locks)]:
                product = await self._lookup(sku)
        except SQLAlchemyError:
            log.warning("collectible cache read unavailable")
            return item
        if not product or product.type != item.type:
            return item
        if item.item_id and product.item_id and item.item_id != product.item_id:
            return item
        # Keep the wearer's identity, expiry and provenance separate from reusable art.
        return item.model_copy(update={k: v for k, v in product if v is not None})

    async def enrich(self, profile: Profile) -> Profile:
        # Only the first equipped instance per visible slot, never the asset inventory.
        slots: dict[str, int] = {}
        for i, item in enumerate(profile.cosmetics):
            if item.type in KINDS.values() and item.sku_id:
                slots.setdefault(item.type, i)
        if not slots:
            return profile
        items = list(profile.cosmetics)
        results = await asyncio.gather(*(self._enrich(items[i]) for i in slots.values()))
        for i, result in zip(slots.values(), results, strict=True):
            items[i] = result
        return profile.model_copy(update={"cosmetics": items})
