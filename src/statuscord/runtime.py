"""Composition root: builds and wires every component from :class:`Settings`."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from .assets.badges import BadgeCatalog
from .config import Settings
from .discord.cdn import Cdn
from .discord.collector import GatewayClient, PresenceCollector
from .discord.rest import DiscordRest
from .presence.bus import Event, EventBus, EventType, MemoryEventBus, RedisEventBus
from .presence.monitor import MonitoredUsers
from .presence.store import MemoryPresenceStore, PresenceStore, RedisPresenceStore
from .services.profiles import ProfileService
from .services.snapshots import SnapshotService
from .storage.db import Database
from .storage.repo import Repository

log = logging.getLogger(__name__)


@dataclass
class Runtime:
    settings: Settings
    db: Database
    repo: Repository
    store: PresenceStore
    bus: EventBus
    monitored: MonitoredUsers
    cdn: Cdn
    badges: BadgeCatalog
    rest: DiscordRest | None
    profiles: ProfileService
    snapshots: SnapshotService
    collector: PresenceCollector
    gateway: GatewayClient | None = None
    hub: Any = None  # api.socket.SocketHub (set by the app)
    renderer: Any = None  # render.engine.RenderEngine (set by the app)
    commands: Any = None  # discord.commands.CommandHandler
    _tasks: list[asyncio.Task[Any]] = field(default_factory=list)

    @classmethod
    def build(cls, settings: Settings, *, rest: DiscordRest | None = None) -> Runtime:
        db = Database(settings.effective_database_url)
        repo = Repository(db, settings.secret_key.get_secret_value())
        if settings.redis_url:
            store: PresenceStore = RedisPresenceStore(settings.redis_url)
            bus: EventBus = RedisEventBus(settings.redis_url)
        else:
            store, bus = MemoryPresenceStore(), MemoryEventBus()
        cdn = Cdn(settings.discord_cdn_base)
        if settings.icon_set_file:
            from .assets.icons import load_icon_set

            log.info("loaded local icon set", extra={"icons": load_icon_set(settings.icon_set_file)})
        badges = BadgeCatalog.default()
        if rest is None and (settings.collector_configured or settings.oauth_enabled):
            rest = DiscordRest(
                api_base=settings.discord_api_base,
                bot_token=settings.discord_bot_token.get_secret_value()
                if settings.discord_bot_token
                else None,
                application_id=settings.discord_application_id,
                client_secret=(
                    settings.discord_client_secret.get_secret_value()
                    if settings.discord_client_secret
                    else None
                ),
            )
        bot_rest = rest if settings.collector_configured else None
        profiles = ProfileService(
            repo, cdn, badges, bot_rest, timedelta(seconds=settings.profile_cache_ttl_seconds), bus
        )
        snapshots = SnapshotService(repo, store, profiles)
        monitored = MonitoredUsers()
        collector = PresenceCollector(
            store=store, bus=bus, monitored=monitored, cdn=cdn, home_guild_ids=settings.home_guild_ids
        )
        return cls(
            settings=settings,
            db=db,
            repo=repo,
            store=store,
            bus=bus,
            monitored=monitored,
            cdn=cdn,
            badges=badges,
            rest=rest,
            profiles=profiles,
            snapshots=snapshots,
            collector=collector,
        )

    # ------------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        await self.db.create_all()
        self.monitored.replace(await self.repo.public_user_ids())
        log.info("loaded opted-in users", extra={"count": len(self.monitored)})
        self.bus.subscribe(self._on_event)
        if self.hub is not None and self.settings.runs_api:
            self.bus.subscribe(self.hub.on_event)
        await self.bus.start()

        self.collector.on_user_update = self._on_gateway_user
        if self.commands is not None:
            self.collector.on_interaction = self.commands.handle

        if self.settings.runs_collector and self.settings.collector_configured:
            assert self.settings.discord_bot_token is not None
            if self.settings.discord_application_id and self.rest:
                from .services.emojis import EmojiSync

                sync = EmojiSync(self)
                self.bus.subscribe(sync.on_event)
                self._tasks.append(asyncio.create_task(sync.run(), name="emoji-sync"))
            self.gateway = GatewayClient(
                self.collector,
                self.settings.discord_bot_token.get_secret_value(),
                members_intent=self.settings.discord_members_intent,
            )
            await self.gateway.start()
            log.info("discord gateway collector started")
        elif self.settings.runs_collector:
            log.warning("no STATUSCORD_DISCORD_BOT_TOKEN configured: presence collection is disabled")

        self._tasks.append(asyncio.create_task(self._housekeeping(), name="housekeeping"))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self.hub is not None:
            await self.hub.close_all()
        if self.gateway is not None:
            await self.gateway.close()
        if self.renderer is not None and hasattr(self.renderer, "close"):
            await self.renderer.close()
        await self.snapshots.collectibles.close()
        await self.snapshots.app_icons.close()
        await self.bus.close()
        await self.store.close()
        if self.rest is not None:
            await self.rest.close()
        await self.db.close()

    async def _housekeeping(self) -> None:
        while True:
            try:
                await asyncio.sleep(3600)
                purged = await self.repo.purge_expired_sessions()
                await self.repo.purge_collectibles()
                if purged:
                    log.info("purged expired sessions", extra={"count": purged})
            except asyncio.CancelledError:
                return
            except Exception:
                log.exception("housekeeping failed")

    # ------------------------------------------------------------------ event handling
    async def _on_event(self, event: Event) -> None:
        if event.type == EventType.PUBLICATION:
            if event.payload.get("public"):
                self.monitored.add(event.user_id)
                if self.gateway is not None:
                    await self.collector.request_presence(event.user_id)
            else:
                self.monitored.discard(event.user_id)
                await self.store.delete(event.user_id)
        elif event.type == EventType.DELETED:
            self.monitored.discard(event.user_id)
            await self.store.delete(event.user_id)

    async def _on_gateway_user(self, user_id: str, partial: dict[str, Any]) -> None:
        record = await self.repo.get_user(user_id)
        if record is None:
            return
        if await self.profiles.store_gateway_user(record, partial):
            await self.bus.publish(Event(EventType.PROFILE, user_id))

    # ------------------------------------------------------------------ user actions
    async def set_publication(self, user_id: str, public: bool) -> None:
        from .models.settings import CONSENT_VERSION

        await self.repo.set_public(user_id, public, CONSENT_VERSION if public else None)
        await self.bus.publish(Event(EventType.PUBLICATION, user_id, {"public": public}))

    async def delete_user(self, user_id: str) -> None:
        await self.repo.delete_user(user_id)
        await self.bus.publish(Event(EventType.DELETED, user_id))

    def emojis(self) -> Any:
        """Application Emoji registry (lazy; ``None`` when unavailable — callers fall back to Unicode)."""
        if not hasattr(self, "_emoji_registry"):
            try:
                from .assets.emoji import EmojiRegistry

                self._emoji_registry = EmojiRegistry.from_settings(self.settings)
            except Exception:
                log.warning("emoji registry unavailable; using Unicode fallbacks")
                self._emoji_registry = None
        elif self._emoji_registry is not None:
            self._emoji_registry.reload_if_changed()  # pick up `statuscord assets emoji` changes
        app_id = self.settings.discord_application_id
        if self._emoji_registry and app_id and self._emoji_registry.application_id not in (None, app_id):
            return None
        return self._emoji_registry

    def profile_url(self, user_id: str, slug: str | None) -> str:
        base = self.settings.public_url
        return f"{base}/@{slug}" if slug else f"{base}/u/{user_id}"

    def health(self) -> dict[str, Any]:
        gw = self.gateway
        return {
            "role": self.settings.role.value,
            "collector": {
                "enabled": gw is not None,
                "connected": gw.connected if gw else False,
                "latency_ms": gw.latency_ms if gw else None,
                "guilds": len(self.collector.guilds),
                "monitored_users": len(self.monitored),
                **self.collector.stats,
            },
            "websocket_connections": len(self.hub.connections) if self.hub else 0,
        }
