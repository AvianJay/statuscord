"""Current-presence storage.

Presence is *state*, not history: only the latest presence per opted-in user is kept, and it
is never written to the SQL database. ``MemoryPresenceStore`` is the default;
``RedisPresenceStore`` shares state between processes (entries expire so a crashed collector
does not leave users "online" forever).
"""

from __future__ import annotations

import json
from typing import Any

from ..models.presence import Activity, Presence


def presence_to_storage(presence: Presence) -> dict[str, Any]:
    """Serialize a presence *including* the raw provider activities (needed for Lanyard output)."""
    data = presence.model_dump(mode="json")
    data["activities"] = [
        {**activity.model_dump(mode="json"), "_raw": activity.raw} for activity in presence.activities
    ]
    return data


def presence_from_storage(data: dict[str, Any]) -> Presence:
    activities = []
    for item in data.get("activities") or []:
        item = dict(item)
        raw = item.pop("_raw", None)
        activity = Activity.model_validate(item)
        activity.raw = raw
        activities.append(activity)
    presence = Presence.model_validate({**data, "activities": []})
    presence.activities = activities
    return presence


class PresenceStore:
    async def get(self, user_id: str) -> Presence | None:  # pragma: no cover - interface
        raise NotImplementedError

    async def set(self, user_id: str, presence: Presence) -> None:  # pragma: no cover
        raise NotImplementedError

    async def delete(self, user_id: str) -> None:  # pragma: no cover
        raise NotImplementedError

    async def user_ids(self) -> set[str]:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:
        return None


class MemoryPresenceStore(PresenceStore):
    def __init__(self) -> None:
        self._data: dict[str, Presence] = {}

    async def get(self, user_id: str) -> Presence | None:
        return self._data.get(user_id)

    async def set(self, user_id: str, presence: Presence) -> None:
        self._data[user_id] = presence

    async def delete(self, user_id: str) -> None:
        self._data.pop(user_id, None)

    async def user_ids(self) -> set[str]:
        return set(self._data)


class RedisPresenceStore(PresenceStore):
    PREFIX = "statuscord:presence:"

    def __init__(self, url: str, ttl_seconds: int = 6 * 3600) -> None:
        from redis import asyncio as aioredis  # optional dependency

        self._redis = aioredis.from_url(url)
        self._ttl = ttl_seconds

    async def get(self, user_id: str) -> Presence | None:
        raw = await self._redis.get(self.PREFIX + user_id)
        return presence_from_storage(json.loads(raw)) if raw else None

    async def set(self, user_id: str, presence: Presence) -> None:
        await self._redis.set(self.PREFIX + user_id, json.dumps(presence_to_storage(presence)), ex=self._ttl)

    async def delete(self, user_id: str) -> None:
        await self._redis.delete(self.PREFIX + user_id)

    async def user_ids(self) -> set[str]:
        ids: set[str] = set()
        async for key in self._redis.scan_iter(match=self.PREFIX + "*", count=500):
            text = key.decode() if isinstance(key, bytes) else key
            ids.add(text[len(self.PREFIX) :])
        return ids

    async def close(self) -> None:
        await self._redis.aclose()
