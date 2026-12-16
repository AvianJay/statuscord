"""Single collector-side writer for the shared application emoji registry."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import httpx

from ..assets.emoji import EmojiRegistry, badge_emoji_name, canonical_emoji_specs
from ..cli.common import CliError, check_registry_application, ensure_writable_registry
from ..cli.emoji_cmd import (
    apply_restore,
    fetch_app_emojis,
    plan_restore,
    plan_sync,
    render_badge,
    upload_emoji,
)
from ..cli.raster import MAX_EMOJI_BYTES, render_emoji_png
from ..discord.normalize import normalize_user
from ..presence.bus import Event, EventType
from ..privacy.visibility import filter_profile
from ..security.fetch import FetchError, SafeImageFetcher

if TYPE_CHECKING:
    from ..runtime import Runtime

log = logging.getLogger(__name__)


class EmojiSync:
    def __init__(self, runtime: Runtime) -> None:
        self.rt = runtime
        self.pending = set(runtime.monitored.snapshot())
        self.ready = asyncio.Event()
        self.ready.set()

    async def on_event(self, event: Event) -> None:
        if event.type in (EventType.PUBLICATION, EventType.PROFILE) and event.user_id in self.rt.monitored:
            self.pending.add(event.user_id)
            self.ready.set()

    async def missing_icons(self, registry: EmojiRegistry, users: set[str]) -> set[str]:
        icons = set()
        for uid in users:
            record = await self.rt.repo.get_user(uid)
            if not record or not record.public or not record.visibility.badges:
                continue
            # No user lookup or presence fetch: only the current public, privacy-filtered projection.
            user = normalize_user({**(record.discord_user or {}), "id": uid})
            profile = filter_profile(self.rt.profiles.build(user, record), record.visibility)
            layout = record.embed_layout
            if not layout.max_badges or "badges" not in layout.modules:
                continue
            badges = profile.badges
            if layout.badges is not None:
                by_id = {b.id: b for b in badges}
                badges = [by_id[k] for k in layout.badges if k in by_id]
            for badge in badges[:32]:
                if badge.icon_hash and not registry.badge(badge.id, badge.icon_hash, badge.tier):
                    icons.add(badge.icon_hash.lower())
        return icons

    async def reconcile(self, users: set[str], *, restore: bool) -> None:
        rest = self.rt.rest
        assert rest and rest.application_id
        registry = EmojiRegistry.from_settings(self.rt.settings, strict=True)
        check_registry_application(registry, rest.application_id)
        ensure_writable_registry(registry)
        auto = self.rt.settings.emoji_auto_sync
        icons = await self.missing_icons(registry, users) if auto and not restore else set()
        if not restore and not icons:
            return
        inventory = await fetch_app_emojis(rest)
        items, _ = plan_restore(inventory, registry)
        apply_restore(registry, rest.application_id, inventory, items)
        if not auto:
            return
        platforms = [render_emoji_png(spec) for spec in canonical_emoji_specs() if spec.name not in registry]
        for item in plan_sync(platforms, inventory, registry):
            if item.action == "upload":
                await upload_emoji(rest, registry, item.rendered)
        if restore:
            icons = await self.missing_icons(registry, users)
        if icons:
            fetcher = SafeImageFetcher(frozenset({"cdn.discordapp.com"}), max_bytes=MAX_EMOJI_BYTES)
            try:
                # One hash, one fixed Discord CDN path. Never fetch a profile-supplied URL.
                for icon in sorted(icons):
                    if badge_emoji_name("", icon) in registry:
                        continue
                    try:
                        rendered = await render_badge(fetcher, icon)
                    except (CliError, FetchError, ValueError, httpx.HTTPError):
                        log.warning("skipping unavailable badge artwork")
                        continue
                    if plan_sync([rendered], inventory, registry)[0].action == "upload":
                        await upload_emoji(rest, registry, rendered)
            finally:
                await fetcher.close()

    async def run(self) -> None:
        restore = True
        while True:
            await self.ready.wait()
            self.ready.clear()
            users, self.pending = self.pending, set()
            try:
                await self.reconcile(users, restore=restore)
                restore = False
            except Exception as exc:
                # Re-list after ambiguous upload failures; never blindly repeat a POST.
                log.warning("emoji sync failed; retrying (%s)", type(exc).__name__)
                self.pending.update(users)
                self.ready.set()
                restore = True
                await asyncio.sleep(60)
            else:
                await asyncio.sleep(5)
