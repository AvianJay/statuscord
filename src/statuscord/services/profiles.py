"""Profile data provider: merges official Discord data, derived data and user customisation."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from ..assets.badges import BadgeCatalog
from ..discord.cdn import Cdn
from ..discord.normalize import normalize_user, sanitize_user
from ..discord.rest import DiscordHTTPError, DiscordRest
from ..models.common import FieldSource, ImageRef, snowflake_to_datetime, utcnow
from ..models.customization import Cosmetic, ProfileImport
from ..models.profile import AvatarDecoration, DiscordUser, Nameplate, PrimaryGuild, Profile, ProfileLink
from ..storage.repo import Repository, UserRecord

log = logging.getLogger(__name__)


class ProfileService:
    def __init__(
        self,
        repo: Repository,
        cdn: Cdn,
        badges: BadgeCatalog,
        rest: DiscordRest | None = None,
        cache_ttl: timedelta = timedelta(minutes=10),
    ) -> None:
        self.repo = repo
        self.cdn = cdn
        self.badges = badges
        self.rest = rest
        self.cache_ttl = cache_ttl
        self._refreshing: dict[str, asyncio.Task[None]] = {}

    # ------------------------------------------------------------------ discord user cache
    async def discord_user(self, record: UserRecord) -> DiscordUser:
        if record.discord_user:
            fetched = record.discord_user_fetched_at
            if self.rest and (fetched is None or utcnow() - fetched > self.cache_ttl):
                self.schedule_refresh(record.id)
            return normalize_user({"id": record.id, **record.discord_user})
        if self.rest:
            try:
                raw = sanitize_user(await self.rest.get_user(record.id))
                await self.repo.set_discord_user(record.id, raw)
                return normalize_user(raw)
            except DiscordHTTPError:
                log.warning("could not fetch discord user", extra={"user_id": record.id})
        return DiscordUser(id=record.id, username=record.id)

    def schedule_refresh(self, user_id: str) -> None:
        if user_id in self._refreshing or self.rest is None:
            return
        task = asyncio.create_task(self._refresh(user_id), name=f"profile-refresh-{user_id}")
        self._refreshing[user_id] = task
        task.add_done_callback(lambda _t: self._refreshing.pop(user_id, None))

    async def _refresh(self, user_id: str) -> None:
        assert self.rest is not None
        try:
            raw = sanitize_user(await self.rest.get_user(user_id))
            await self.repo.set_discord_user(user_id, raw)
        except DiscordHTTPError as exc:
            log.warning("profile refresh failed", extra={"user_id": user_id, "status": exc.status})
        except Exception:
            log.exception("profile refresh crashed", extra={"user_id": user_id})

    async def store_gateway_user(self, record: UserRecord, partial: dict[str, Any]) -> bool:
        """Merge user fields seen on the gateway into the cache. Returns True if anything changed."""
        current = dict(record.discord_user or {})
        incoming = sanitize_user(partial)
        merged = {**current, **incoming}
        if merged == current:
            return False
        await self.repo.set_discord_user(record.id, merged)
        return True

    # ------------------------------------------------------------------ profile assembly
    def build(self, du: DiscordUser, record: UserRecord, *, now: datetime | None = None) -> Profile:
        now = now or utcnow()
        ov = record.overrides
        extra = record.imported or ProfileImport(version=1, user_id=record.id)
        sources: dict[str, FieldSource] = {}

        best, static, animated = self.cdn.avatar(du.id, du.avatar, discriminator=du.discriminator)
        avatar = ImageRef(url=best, static_url=static, animated=animated, hash=du.avatar)

        banner = None
        banner_urls = self.cdn.banner(du.id, du.banner)
        if banner_urls:
            banner = ImageRef(
                url=banner_urls[0], static_url=banner_urls[1], animated=banner_urls[2], hash=du.banner
            )
            sources["banner"] = FieldSource.DISCORD

        decoration = None
        deco = du.avatar_decoration_data or {}
        if isinstance(deco, dict) and deco.get("asset"):
            expires = deco.get("expires_at")
            expired = False
            if isinstance(expires, int | float):
                expires_ms = expires if expires > 1e12 else expires * 1000  # seconds or milliseconds
                expired = expires_ms < now.timestamp() * 1000
            if not expired:
                decoration = AvatarDecoration(
                    asset=str(deco["asset"]),
                    sku_id=str(deco["sku_id"]) if deco.get("sku_id") else None,
                    url=self.cdn.avatar_decoration(str(deco["asset"])),
                    expires_at=int(expires) if isinstance(expires, int | float) else None,
                )
                sources["avatar_decoration"] = FieldSource.DISCORD

        nameplate = None
        plate = (
            (du.collectibles or {}).get("nameplate") if isinstance(du.collectibles, dict) else None
        ) or {}
        if isinstance(plate, dict) and plate.get("asset"):
            urls = self.cdn.nameplate(str(plate["asset"]))
            nameplate = Nameplate(
                asset=str(plate["asset"]),
                sku_id=str(plate["sku_id"]) if plate.get("sku_id") else None,
                label=plate.get("label"),
                palette=plate.get("palette"),
                static_url=urls["static"],
                animated_url=urls["animated"],
                video_url=urls["video"],
            )
            sources["nameplate"] = FieldSource.DISCORD

        primary_guild = None
        pg = du.primary_guild or {}
        if isinstance(pg, dict) and pg.get("tag") and pg.get("identity_enabled", True) is not False:
            gid = str(pg.get("identity_guild_id") or "") or None
            badge_hash = pg.get("badge")
            primary_guild = PrimaryGuild(
                guild_id=gid,
                tag=str(pg["tag"])[:8],
                badge=badge_hash,
                badge_url=self.cdn.guild_tag_badge(gid, badge_hash) if gid and badge_hash else None,
                enabled=True,
            )
            sources["primary_guild"] = FieldSource.DISCORD

        created_at = snowflake_to_datetime(du.id)
        badges = self.badges.from_public_flags(du.public_flags)
        premium = self.badges.premium(record.premium_type)
        if premium:
            badges.append(premium)
        if ov.show_account_age_badge:
            age = self.badges.account_age(created_at, now)
            if age:
                badges.append(age)
        badges.extend(self.badges.declared(ov.declared_badges))
        badges = self.badges.with_claims(badges, extra.badges)
        # Never expose arbitrary collectible payloads. Preserve new public cosmetic identifiers.
        cosmetics = []
        for kind, raw in (du.collectibles or {}).items():
            if kind == "nameplate" or not isinstance(raw, dict):
                continue
            try:
                cosmetics.append(
                    Cosmetic(type=kind, id=raw.get("id"), sku_id=raw.get("sku_id"), asset=raw.get("asset"))
                )
            except ValueError:
                continue
        if cosmetics:
            sources["cosmetics"] = FieldSource.DISCORD
        known = {c.type for c in cosmetics}
        if decoration:
            known.add("avatar_decoration")
        if nameplate:
            known.add("nameplate")
        # Mixed groups take the least-privileged provenance, never the most privileged.
        reported = [c for c in extra.cosmetics if c.type not in known]
        if reported:
            sources["cosmetics"] = FieldSource.USER
            cosmetics.extend(reported)

        display_name = du.display_name
        sources["display_name"] = FieldSource.DISCORD
        if ov.display_name:
            display_name = ov.display_name
            sources["display_name"] = FieldSource.USER

        accent = du.accent_color
        if ov.accent_color is not None:
            accent = ov.accent_color
            sources["accent_color"] = FieldSource.USER
        elif accent is not None:
            sources["accent_color"] = FieldSource.DISCORD

        theme_colors = None
        if ov.theme_primary_color is not None:
            theme_colors = [
                ov.theme_primary_color,
                ov.theme_accent_color if ov.theme_accent_color is not None else ov.theme_primary_color,
            ]
            sources["theme_colors"] = FieldSource.USER

        if theme_colors is None and extra.theme_colors:
            theme_colors = extra.theme_colors
            sources["theme_colors"] = FieldSource.USER
        for name in ("bio", "pronouns", "connected_accounts", "nitro", "boost"):
            if getattr(ov, name, None) or getattr(extra, name):
                sources[name] = FieldSource.USER
        if ov.links or extra.links:
            sources["links"] = FieldSource.USER

        return Profile(
            id=du.id,
            username=du.username,
            global_name=du.global_name,
            display_name=display_name,
            discriminator=du.discriminator if du.discriminator not in ("0", "0000") else None,
            bot=du.bot,
            created_at=created_at,
            avatar=avatar,
            banner=banner,
            accent_color=accent,
            avatar_decoration=decoration,
            nameplate=nameplate,
            primary_guild=primary_guild,
            display_name_styles=du.display_name_styles,
            public_flags=du.public_flags,
            badges=badges,
            bio=ov.bio or extra.bio,
            pronouns=ov.pronouns or extra.pronouns,
            nitro=extra.nitro,
            boost=extra.boost,
            cosmetics=cosmetics,
            connected_accounts=extra.connected_accounts,
            theme_colors=theme_colors,
            links=[ProfileLink(**link.model_dump()) for link in (ov.links or extra.links)],
            sources=sources,
            discord_user=du,
        )
