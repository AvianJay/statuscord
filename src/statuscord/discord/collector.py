"""Discord gateway presence collector.

``PresenceCollector`` contains all logic and is driven by raw gateway dispatches, which keeps it
testable without a Discord connection. ``GatewayClient`` is the thin discord.py transport: it
handles connecting, heartbeats, resumes and rate limits, and forwards raw dispatch payloads
(so fields discord.py does not model — e.g. undocumented client_status keys — are preserved).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from ..models.presence import Presence
from ..presence.bus import Event, EventBus, EventType
from ..presence.monitor import MonitoredUsers
from ..presence.store import PresenceStore, presence_to_storage
from .cdn import Cdn
from .normalize import normalize_presence

log = logging.getLogger(__name__)

INTERESTING_EVENTS = frozenset(
    {
        "READY", "RESUMED", "GUILD_CREATE", "GUILD_DELETE", "PRESENCE_UPDATE", "GUILD_MEMBERS_CHUNK",
        "GUILD_MEMBER_ADD", "GUILD_MEMBER_UPDATE", "GUILD_MEMBER_REMOVE", "INTERACTION_CREATE",
    }
)  # fmt: skip

UserUpdateHook = Callable[[str, dict[str, Any]], Awaitable[None]]
InteractionHook = Callable[[dict[str, Any]], Awaitable[None]]
MemberRequest = Callable[[int, list[str]], Awaitable[None]]


def _comparable(presence: Presence) -> dict[str, Any]:
    data = presence_to_storage(presence)
    data.pop("updated_at", None)
    return data


class PresenceCollector:
    def __init__(
        self,
        *,
        store: PresenceStore,
        bus: EventBus,
        monitored: MonitoredUsers,
        cdn: Cdn,
        home_guild_ids: list[int] | None = None,
        on_user_update: UserUpdateHook | None = None,
        on_interaction: InteractionHook | None = None,
    ) -> None:
        self.store = store
        self.bus = bus
        self.monitored = monitored
        self.cdn = cdn
        self.home_guild_ids = set(home_guild_ids or [])
        self.on_user_update = on_user_update
        self.on_interaction = on_interaction
        self.request_members: MemberRequest | None = None
        self.ready = False
        self.guilds: set[int] = set()
        self.stats = {"presence_updates": 0, "dropped_unmonitored": 0, "published": 0}

    def watches(self, guild_id: Any) -> bool:
        if guild_id is None:
            return False
        return not self.home_guild_ids or int(guild_id) in self.home_guild_ids

    # ------------------------------------------------------------------ dispatch
    async def handle_dispatch(self, event: str, data: dict[str, Any]) -> None:
        if event == "READY":
            self.ready = True
            log.info("gateway ready", extra={"guilds": len(data.get("guilds") or [])})
        elif event == "GUILD_CREATE":
            await self._guild_create(data)
        elif event == "GUILD_DELETE":
            if not data.get("unavailable"):
                self.guilds.discard(int(data["id"]))
        elif event == "PRESENCE_UPDATE":
            if self.watches(data.get("guild_id")):
                await self.handle_presence(data)
        elif event == "GUILD_MEMBERS_CHUNK":
            if self.watches(data.get("guild_id")):
                for presence in data.get("presences") or []:
                    await self.handle_presence(presence)
                for member in data.get("members") or []:
                    await self._user_seen(member.get("user"))
        elif event in ("GUILD_MEMBER_ADD", "GUILD_MEMBER_UPDATE"):
            if self.watches(data.get("guild_id")):
                await self._user_seen(data.get("user"))
                uid = str((data.get("user") or {}).get("id", ""))
                if event == "GUILD_MEMBER_ADD" and uid in self.monitored and self.request_members:
                    await self.request_members(int(data["guild_id"]), [uid])
        elif event == "GUILD_MEMBER_REMOVE":
            uid = str((data.get("user") or {}).get("id", ""))
            if self.watches(data.get("guild_id")) and uid in self.monitored:
                # The user left a watched guild: we can no longer observe their presence.
                await self.store.delete(uid)
                await self.bus.publish(Event(EventType.PRESENCE, uid))
        elif event == "INTERACTION_CREATE" and self.on_interaction:
            await self.on_interaction(data)

    async def _guild_create(self, data: dict[str, Any]) -> None:
        guild_id = int(data["id"])
        if not self.watches(guild_id):
            return
        self.guilds.add(guild_id)
        seen: set[str] = set()
        for presence in data.get("presences") or []:
            uid = str((presence.get("user") or {}).get("id", ""))
            seen.add(uid)
            await self.handle_presence(presence)
        for member in data.get("members") or []:
            await self._user_seen(member.get("user"))
        # Large guilds only include online members; ask for opted-in users explicitly.
        missing = [uid for uid in self.monitored.snapshot() if uid not in seen]
        if missing and self.request_members:
            for i in range(0, len(missing), 100):
                await self.request_members(guild_id, missing[i : i + 100])

    async def _user_seen(self, user: Any) -> None:
        if not isinstance(user, dict) or self.on_user_update is None:
            return
        uid = str(user.get("id", ""))
        if uid in self.monitored and len(user) > 1:
            await self.on_user_update(uid, user)

    async def handle_presence(self, raw: dict[str, Any]) -> None:
        self.stats["presence_updates"] += 1
        user = raw.get("user") or {}
        uid = str(user.get("id", ""))
        if uid not in self.monitored:
            self.stats["dropped_unmonitored"] += 1
            return  # not opted in: discard immediately, never stored
        presence = normalize_presence(raw, self.cdn)
        previous = await self.store.get(uid)
        if previous is not None and _comparable(previous) == _comparable(presence):
            return  # same presence relayed by another shared guild
        await self.store.set(uid, presence)
        self.stats["published"] += 1
        await self.bus.publish(Event(EventType.PRESENCE, uid))
        if len(user) > 1:
            await self._user_seen(user)

    async def forget(self, user_id: str) -> None:
        await self.store.delete(user_id)

    async def request_presence(self, user_id: str) -> None:
        if not self.request_members:
            return
        for guild_id in list(self.guilds):
            await self.request_members(guild_id, [user_id])


class GatewayClient:
    """discord.py-backed transport feeding raw dispatches into a :class:`PresenceCollector`."""

    def __init__(self, collector: PresenceCollector, token: str, *, members_intent: bool = False) -> None:
        import discord  # imported lazily so the API process does not need a gateway

        self.collector = collector
        self.token = token
        self._queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue(maxsize=20_000)
        intents = discord.Intents.none()
        intents.guilds = True
        intents.presences = True
        intents.members = members_intent

        outer = self

        class _Client(discord.Client):
            async def on_socket_raw_receive(self, msg: str) -> None:  # noqa: D401
                await outer._on_raw(msg)

        self.client = _Client(
            intents=intents,
            enable_debug_events=True,
            chunk_guilds_at_startup=False,
            member_cache_flags=discord.MemberCacheFlags.none(),
            max_messages=None,
        )
        collector.request_members = self._request_members
        self._worker: asyncio.Task[None] | None = None
        self._runner: asyncio.Task[None] | None = None

    async def _on_raw(self, msg: str | bytes) -> None:
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", "replace")
        # Cheap pre-filter: skip payloads that cannot be interesting before parsing JSON.
        if '"op":0' not in msg and '"op": 0' not in msg:
            return
        try:
            payload = json.loads(msg)
        except ValueError:
            return
        event = payload.get("t")
        if event not in INTERESTING_EVENTS or not isinstance(payload.get("d"), dict):
            return
        try:
            self._queue.put_nowait((event, payload["d"]))
        except asyncio.QueueFull:
            log.error("collector queue full; dropping gateway event", extra={"event": event})

    async def _work(self) -> None:
        while True:
            event, data = await self._queue.get()
            try:
                await self.collector.handle_dispatch(event, data)
            except Exception:
                log.exception("failed to handle gateway event", extra={"event": event})
            finally:
                self._queue.task_done()

    async def _request_members(self, guild_id: int, user_ids: list[str]) -> None:
        guild = self.client.get_guild(guild_id)
        if guild is None:
            return
        try:
            await guild.query_members(
                user_ids=[int(u) for u in user_ids], presences=True, cache=False, limit=100
            )
        except Exception:
            log.warning(
                "member presence request failed", extra={"guild_id": guild_id, "count": len(user_ids)}
            )

    async def start(self) -> None:
        self._worker = asyncio.create_task(self._work(), name="gateway-worker")
        self._runner = asyncio.create_task(self._run(), name="gateway-client")

    async def _run(self) -> None:
        try:
            await self.client.start(self.token)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("discord gateway client stopped")

    async def close(self) -> None:
        await self.client.close()
        for task in (self._runner, self._worker):
            if task:
                task.cancel()
        for task in (self._runner, self._worker):
            if task:
                try:
                    await task
                except (asyncio.CancelledError, Exception):  # noqa: S110 - shutdown
                    pass

    @property
    def latency_ms(self) -> float | None:
        latency = self.client.latency
        return None if latency != latency else round(latency * 1000, 1)  # NaN before connect

    @property
    def connected(self) -> bool:
        return self.client.is_ready() and not self.client.is_closed()
