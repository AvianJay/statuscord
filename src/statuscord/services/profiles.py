"""Profile data provider: merges official Discord data, derived data and user customisation."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from ..assets.badges import BadgeCatalog
from ..discord.cdn import Cdn
from ..discord.normalize import normalize_user, sanitize_user
from ..discord.rest import DiscordHTTPError, DiscordRest
from ..models.common import FieldSource, ImageRef, snowflake_to_datetime, utcnow
from ..models.customization import Cosmetic, ImportedProfile, ProfileImport
from ..models.profile import AvatarDecoration, DiscordUser, Nameplate, PrimaryGuild, Profile, ProfileLink
from ..presence.bus import Event, EventBus, EventType
from ..storage.repo import Repository, UserRecord

log = logging.getLogger(__name__)


def _expired(expires: object, now: datetime) -> bool:
    if isinstance(expires, int | float):
        return expires < now.timestamp() * (1000 if expires > 1e12 else 1)
    if isinstance(expires, str):
        try:
            end = datetime.fromisoformat(expires)
        except ValueError:
            return False
        return (end if end.tzinfo else end.replace(tzinfo=UTC)) < (
            now if now.tzinfo else now.replace(tzinfo=UTC)
        )
    return False


def _matches(raw: dict[str, Any], item: Cosmetic) -> bool:
    """Only enrich an official item with a matching identifier and no conflicts."""
    shared = [
        str(raw[key]) == getattr(item, key)
        for key in ("asset", "id", "sku_id", "product_id", "item_id")
        if raw.get(key) and getattr(item, key)
    ]
    return bool(shared) and all(shared)


class ProfileService:
    def __init__(
        self,
        repo: Repository,
        cdn: Cdn,
        badges: BadgeCatalog,
        rest: DiscordRest | None = None,
        cache_ttl: timedelta = timedelta(minutes=10),
        bus: EventBus | None = None,
    ) -> None:
        self.repo = repo
        self.cdn = cdn
        self.badges = badges
        self.rest = rest
        self.cache_ttl = cache_ttl
        self.bus = bus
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
                await self._cache_user(record, raw)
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

    async def _cache_user(self, record: UserRecord, raw: dict[str, Any]) -> None:
        await self.repo.set_discord_user(record.id, raw)
        # A REST refresh can be the first time we see a new guild tag.
        if self.bus and record.public and raw != record.discord_user:
            await self.bus.publish(Event(EventType.PROFILE, record.id))

    async def _refresh(self, user_id: str) -> None:
        assert self.rest is not None
        try:
            raw = sanitize_user(await self.rest.get_user(user_id))
            if record := await self.repo.get_user(user_id):
                await self._cache_user(record, raw)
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
        details = extra.profile or ImportedProfile(
            bio=extra.bio, pronouns=extra.pronouns, theme_colors=extra.theme_colors
        )
        sources: dict[str, FieldSource] = {}

        # Keep official identity authoritative. Rebuild image references exclusively
        # from the authenticated user's ID and hashes, never from submitted URLs.
        avatar_hash = du.avatar or details.avatar
        best, static, animated = self.cdn.avatar(du.id, avatar_hash, discriminator=du.discriminator)
        avatar = ImageRef(url=best, static_url=static, animated=animated, hash=avatar_hash)
        if avatar_hash and not du.avatar:
            sources["avatar"] = FieldSource.USER

        banner = None
        banner_hash = du.banner or details.banner
        banner_urls = self.cdn.banner(du.id, banner_hash)
        if banner_urls:
            banner = ImageRef(
                url=banner_urls[0], static_url=banner_urls[1], animated=banner_urls[2], hash=banner_hash
            )
            sources["banner"] = FieldSource.DISCORD if du.banner else FieldSource.USER

        decoration = None
        deco = du.avatar_decoration_data or {}
        reported_deco = extra.avatar_decoration
        if reported_deco and not deco and re.fullmatch(r"(?:a_)?[a-fA-F0-9]{32}", reported_deco.asset or ""):
            deco = reported_deco.model_dump(exclude_none=True)
        if deco.get("asset") and not _expired(deco.get("expires_at"), now):
            expires = deco.get("expires_at")
            decoration = AvatarDecoration(
                asset=str(deco["asset"]),
                id=str(deco["id"]) if deco.get("id") else None,
                sku_id=str(deco["sku_id"]) if deco.get("sku_id") else None,
                url=self.cdn.avatar_decoration(str(deco["asset"])),
                expires_at=expires if isinstance(expires, str | int | float) else None,
                reported=reported_deco if reported_deco and _matches(deco, reported_deco) else None,
            )
            sources["avatar_decoration"] = (
                FieldSource.DISCORD if du.avatar_decoration_data else FieldSource.USER
            )

        nameplate = None
        plate = (du.collectibles or {}).get("nameplate")
        reported_plate = extra.nameplate
        plate_source = FieldSource.DISCORD
        if not plate and reported_plate:
            plate = reported_plate.model_dump(exclude_none=True)
            plate_source = FieldSource.USER
        if isinstance(plate, dict) and plate and not _expired(plate.get("expires_at"), now):
            asset = str(plate["asset"]) if plate.get("asset") else None
            urls = self.cdn.nameplate(asset) if asset else {}
            nameplate = Nameplate(
                asset=asset,
                id=str(plate["id"]) if plate.get("id") else None,
                name=plate.get("name") if isinstance(plate.get("name"), str) else None,
                sku_id=str(plate["sku_id"]) if plate.get("sku_id") else None,
                label=plate.get("label"),
                palette=plate.get("palette"),
                static_url=urls.get("static"),
                animated_url=urls.get("animated"),
                video_url=urls.get("video"),
                reported=reported_plate if reported_plate and _matches(plate, reported_plate) else None,
            )
            sources["nameplate"] = plate_source

        primary_guild = None
        pg = du.primary_guild or {}
        guild = extra.clan_badge
        if not pg and guild:
            pg = {"identity_guild_id": guild.guild_id, "tag": guild.tag}
        if isinstance(pg, dict) and pg.get("tag") and pg.get("identity_enabled", True) is not False:
            gid = str(pg.get("identity_guild_id") or "") or None
            badge_hash = pg.get("badge")
            if not badge_hash and guild and gid and gid == guild.guild_id:
                # ClanBadge already checked that the path belongs to this guild.
                badge_hash = guild.badge
                if not badge_hash and guild.badge_url:
                    badge_hash = urlsplit(guild.badge_url).path.rsplit("/", 1)[-1].split(".")[0]
            primary_guild = PrimaryGuild(
                guild_id=gid,
                tag=str(pg["tag"])[:8],
                badge=badge_hash,
                badge_url=self.cdn.guild_tag_badge(gid, badge_hash) if gid and badge_hash else None,
                enabled=True,
            )
            sources["primary_guild"] = FieldSource.DISCORD if du.primary_guild else FieldSource.USER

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
        order = extra.badge_directory.displayed_ids if extra.badge_directory else None
        badges = self.badges.with_claims(badges, extra.badges, order=order, follow=extra.version == 2)
        # Never expose arbitrary collectible payloads. Preserve new public cosmetic identifiers.
        cosmetics: list[Cosmetic] = []
        for kind, raw in (du.collectibles or {}).items():
            if kind == "nameplate" or not isinstance(raw, dict):
                continue
            try:
                item = Cosmetic(
                    type=kind,
                    id=raw.get("id"),
                    sku_id=raw.get("sku_id"),
                    asset=raw.get("asset"),
                    product_id=raw.get("product_id"),
                    item_id=raw.get("item_id"),
                )
            except ValueError:
                continue
            cosmetics.append(item)
        known = {c.type for c in cosmetics}
        if decoration or deco:
            known.add("avatar_decoration")
        if nameplate or plate:
            known.add("nameplate")
        # Mixed groups take the least-privileged provenance, never the most privileged.
        reported = [
            *extra.cosmetics,
            *extra.collectibles,
            extra.profile_effect,
            extra.profile_frame,
            reported_deco,
            reported_plate,
        ]
        if cosmetics:
            sources["cosmetics"] = FieldSource.DISCORD
        for item in reported:
            if not item or _expired(item.expires_at, now):
                continue
            if item.type not in known:
                cosmetics.append(item)
            else:
                for i, current in enumerate(cosmetics):
                    official = current.model_dump(exclude_none=True)
                    if current.type == item.type and _matches(official, item):
                        cosmetics[i] = item.model_copy(update=official)
                        break
                else:
                    continue
            sources["cosmetics"] = FieldSource.USER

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
        elif details.accent_color is not None:
            accent = details.accent_color
            sources["accent_color"] = FieldSource.USER

        styles = du.display_name_styles
        if not styles and extra.appearance and extra.appearance.display_name_styles:
            styles = extra.appearance.display_name_styles.model_dump(exclude_none=True)
            sources["display_name_styles"] = FieldSource.USER

        theme_colors = None
        if ov.theme_primary_color is not None:
            theme_colors = [
                ov.theme_primary_color,
                ov.theme_accent_color if ov.theme_accent_color is not None else ov.theme_primary_color,
            ]
            sources["theme_colors"] = FieldSource.USER

        if theme_colors is None and details.theme_colors:
            theme_colors = details.theme_colors
            sources["theme_colors"] = FieldSource.USER
        accounts = extra.connections or extra.connected_accounts
        if accounts:
            sources["connected_accounts"] = FieldSource.USER
        for name in ("bio", "pronouns", "nitro", "boost"):
            if getattr(ov, name, None) or getattr(details, name, None) or getattr(extra, name):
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
            display_name_styles=styles,
            public_flags=du.public_flags,
            badges=badges,
            bio=ov.bio or details.bio,
            pronouns=ov.pronouns or details.pronouns,
            nitro=extra.nitro,
            boost=extra.boost,
            cosmetics=cosmetics,
            connected_accounts=accounts,
            theme_colors=theme_colors,
            links=[ProfileLink(**link.model_dump()) for link in (ov.links or extra.links)],
            sources=sources,
            discord_user=du,
        )
