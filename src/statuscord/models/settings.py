"""User-controlled settings: publication consent, field visibility and profile customisation."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_COLOR_MAX = 0xFFFFFF
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,30}[a-z0-9]$")
RESERVED_SLUGS = frozenset(
    {
        "api", "app", "admin", "auth", "badge", "card", "dashboard", "docs", "embed", "help",
        "login", "logout", "me", "privacy", "settings", "static", "studio", "support", "terms",
        "u", "user", "users", "v1", "widget", "socket", "discord", "statuscord", "official",
    }
)  # fmt: skip


CONSENT_VERSION = "2026-12-16.3"
"""Bump whenever the publication consent text shown in the dashboard changes."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Visibility(StrictModel):
    """Per-field publication switches. ``True`` means the field is public."""

    status: bool = True
    platforms: bool = True
    custom_status: bool = True
    activities: bool = True
    """Games and other Rich Presence activities."""
    activity_details: bool = True
    """Details/state lines, party size and artwork. When off only the activity name is shown."""
    activity_timestamps: bool = True
    spotify: bool = True
    hidden_application_ids: list[str] = Field(default_factory=list, max_length=100)
    hidden_activity_names: list[str] = Field(default_factory=list, max_length=100)

    avatar_decoration: bool = True
    banner: bool = True
    nameplate: bool = True
    profile_effect: bool = True
    profile_frame: bool = True
    primary_guild: bool = True
    badges: bool = True
    bio: bool = True
    pronouns: bool = True
    links: bool = True
    kv: bool = True

    @field_validator("hidden_application_ids")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        return [v for v in (s.strip() for s in value) if v.isdigit()]

    @field_validator("hidden_activity_names")
    @classmethod
    def _names(cls, value: list[str]) -> list[str]:
        return [v[:128] for v in (s.strip() for s in value) if v]


class LinkInput(StrictModel):
    label: str = Field(min_length=1, max_length=32)
    url: str = Field(max_length=512)

    @field_validator("url")
    @classmethod
    def _https_only(cls, value: str) -> str:
        value = value.strip()
        if not value.lower().startswith("https://"):
            raise ValueError("links must use https://")
        if any(c in value for c in "\"'<> \t\r\n"):
            raise ValueError("invalid characters in URL")
        return value


class ProfileOverrides(StrictModel):
    """Customisation stored by Statuscord. Discord does not provide these fields to bots."""

    display_name: str | None = Field(default=None, max_length=32)
    bio: str | None = Field(default=None, max_length=400)
    pronouns: str | None = Field(default=None, max_length=40)
    accent_color: int | None = Field(default=None, ge=0, le=_COLOR_MAX)
    theme_primary_color: int | None = Field(default=None, ge=0, le=_COLOR_MAX)
    theme_accent_color: int | None = Field(default=None, ge=0, le=_COLOR_MAX)
    links: list[LinkInput] = Field(default_factory=list, max_length=8)
    declared_badges: list[str] = Field(default_factory=list, max_length=24)
    """Badge registry IDs claimed by the user; ownership remains unverified."""
    show_account_age_badge: bool = False


class CardConfig(StrictModel):
    """Rendering preferences (Card Studio). Themes are declarative token sets, never raw CSS."""

    theme: str = Field(default="discord-dark", max_length=64)
    layout: str = Field(default="profile", max_length=32)
    widgets: list[str] = Field(
        default_factory=lambda: ["header", "badges", "custom_status", "bio", "activities", "spotify"],
        max_length=24,
    )
    transparent: bool = False
    tokens: dict[str, str] = Field(default_factory=dict, max_length=64)
    """Theme token overrides (validated against the theme schema before use)."""
    adaptive_spotify: bool = False


def normalize_slug(value: str) -> str:
    return value.strip().lower()


def validate_slug(value: str) -> str:
    slug = normalize_slug(value)
    if not _SLUG_RE.fullmatch(slug):
        raise ValueError("2-32 chars: a-z, 0-9, '.', '_' or '-', starting/ending with a letter or digit")
    if slug in RESERVED_SLUGS or slug.isdigit():
        raise ValueError("this profile URL is reserved")
    return slug
