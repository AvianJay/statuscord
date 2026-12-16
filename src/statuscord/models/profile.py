"""Normalized profile model.

A :class:`Profile` merges three kinds of data, and records the provenance of each field in
``sources`` so API clients can distinguish user submissions from official data:

* official Discord data (bot ``GET /users/{id}``, gateway member/user objects, OAuth2 ``identify``),
* data derived from it (creation date and account age from the snowflake),
* user-provided customisation stored by Statuscord (bio, pronouns, theme colours, links,
  self-declared badges) — Discord does not expose these to bots.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from .common import FieldSource, ImageRef, Model
from .customization import Account, BadgeClaim, Cosmetic, Progress


class DiscordUser(Model):
    """Subset of the Discord User object that Statuscord keeps (public fields only)."""

    id: str
    username: str = ""
    discriminator: str = "0"
    global_name: str | None = None
    avatar: str | None = None
    banner: str | None = None
    accent_color: int | None = None
    public_flags: int = 0
    bot: bool = False
    avatar_decoration_data: dict[str, Any] | None = None
    collectibles: dict[str, Any] | None = None
    primary_guild: dict[str, Any] | None = None
    display_name_styles: dict[str, Any] | None = None

    raw: dict[str, Any] = Field(default_factory=dict, exclude=True, repr=False)
    """The user object as received (minus private fields), for Lanyard-compatible output."""

    @property
    def display_name(self) -> str:
        return self.global_name or self.username


class BadgeSource(StrEnum):
    DISCORD_PUBLIC_FLAGS = "discord_public_flags"  # verified: from the user's public_flags
    DISCORD_OAUTH = "discord_oauth"  # verified at login (e.g. premium_type), may be stale
    DERIVED = "derived"  # computed (e.g. account age); not necessarily shown by Discord
    USER_DECLARED = "user_declared"  # self-reported by the user, NOT verified


class Badge(Model):
    id: str
    name: str
    description: str | None = None
    icon_url: str | None = None
    link: str | None = None
    source: BadgeSource
    verified: bool
    tier: str | None = None
    icon_hash: str | None = None
    icon_source: BadgeSource | None = None
    """Set when artwork provenance differs from ownership, e.g. a reported Nitro tier."""
    reported: BadgeClaim | None = None
    """Optional user-reported details, never verified even when ownership is verified."""


class AvatarDecoration(Model):
    asset: str
    id: str | None = None
    sku_id: str | None = None
    url: str
    expires_at: int | float | str | None = None
    reported: Cosmetic | None = None


class Nameplate(Model):
    asset: str | None = None
    id: str | None = None
    name: str | None = None
    sku_id: str | None = None
    label: str | None = None
    palette: str | None = None
    static_url: str | None = None
    animated_url: str | None = None
    video_url: str | None = None
    reported: Cosmetic | None = None


class PrimaryGuild(Model):
    """Server tag ("guild tag") the user displays next to their name."""

    guild_id: str | None = None
    tag: str | None = None
    badge: str | None = None
    badge_url: str | None = None
    enabled: bool = True


class ProfileLink(Model):
    emoji: str | None = None
    label: str
    url: str


class Profile(Model):
    id: str
    username: str
    global_name: str | None = None
    display_name: str
    discriminator: str | None = None
    bot: bool = False
    created_at: datetime

    avatar: ImageRef
    banner: ImageRef | None = None
    accent_color: int | None = None
    """Banner colour when no banner image is set (``0xRRGGBB``)."""

    avatar_decoration: AvatarDecoration | None = None
    nameplate: Nameplate | None = None
    primary_guild: PrimaryGuild | None = None
    display_name_styles: dict[str, Any] | None = None

    public_flags: int = 0
    badges: list[Badge] = Field(default_factory=list)

    # User-provided (Discord does not expose these fields to bots/OAuth apps).
    bio: str | None = None
    pronouns: str | None = None
    theme_colors: list[int] | None = None
    """``[primary, accent]`` profile theme colours (``0xRRGGBB``)."""
    links: list[ProfileLink] = Field(default_factory=list)

    nitro: Progress | None = None
    boost: Progress | None = None
    cosmetics: list[Cosmetic] = Field(default_factory=list)
    connected_accounts: list[Account] = Field(default_factory=list)

    sources: dict[str, FieldSource] = Field(default_factory=dict)

    discord_user: DiscordUser | None = Field(default=None, exclude=True, repr=False)
