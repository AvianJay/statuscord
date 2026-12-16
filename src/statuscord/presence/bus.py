"""Event distribution between the presence collector, the API and WebSocket subscribers.

``MemoryEventBus`` is used when everything runs in one process. ``RedisEventBus`` fans events
out through Redis/Valkey pub/sub so collector and API processes can be scaled separately.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

log = logging.getLogger(__name__)


class EventType(StrEnum):
    PRESENCE = "presence"  # presence changed (payload: storage dict, see store.presence_to_storage)
    PROFILE = "profile"  # Discord profile data or user customisation changed
    KV = "kv"  # key/value store changed
    PUBLICATION = "publication"  # user opted in/out (payload: {"public": bool})
    DELETED = "deleted"  # user deleted their Statuscord data


@dataclass(frozen=True, slots=True)
class Event:
    type: EventType
    user_id: str
    payload: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps({"type": self.type.value, "user_id": self.user_id, "payload": self.payload})

    @classmethod
    def from_json(cls, data: str | bytes) -> Event:
        obj = json.loads(data)
        return cls(type=EventType(obj["type"]), user_id=str(obj["user_id"]), payload=obj.get("payload") or {})


Handler = Callable[[Event], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._handlers: list[Handler] = []

    def subscribe(self, handler: Handler) -> Callable[[], None]:
        self._handlers.append(handler)

        def unsubscribe() -> None:
            if handler in self._handlers:
                self._handlers.remove(handler)

        return unsubscribe

    async def _dispatch(self, event: Event) -> None:
        for handler in list(self._handlers):
            try:
                await handler(event)
            except Exception:  # a broken subscriber must not break the collector
                log.exception("event handler failed", extra={"event_type": event.type.value})

    async def publish(self, event: Event) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryEventBus(EventBus):
    async def publish(self, event: Event) -> None:
        await self._dispatch(event)


class RedisEventBus(EventBus):
    CHANNEL = "statuscord:events"

    def __init__(self, url: str) -> None:
        super().__init__()
        from redis import asyncio as aioredis  # optional dependency

        self._redis = aioredis.from_url(url)
        self._task: asyncio.Task[None] | None = None

    async def publish(self, event: Event) -> None:
        await self._redis.publish(self.CHANNEL, event.to_json())

    async def start(self) -> None:
        self._task = asyncio.create_task(self._listen(), name="redis-event-bus")

    async def _listen(self) -> None:
        while True:
            try:
                pubsub = self._redis.pubsub()
                await pubsub.subscribe(self.CHANNEL)
                async for message in pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    try:
                        event = Event.from_json(message["data"])
                    except (ValueError, KeyError):
                        log.warning("dropping malformed bus event")
                        continue
                    await self._dispatch(event)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("redis event bus disconnected; retrying in 2s")
                await asyncio.sleep(2)

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: S110 - shutdown path
                pass
        await self._redis.aclose()
