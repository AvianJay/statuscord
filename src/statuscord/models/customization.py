"""Versioned wire formats for optional self-reported data and Discord link layouts.

No raw Discord objects, privileged flags, external media URLs or raw component JSON.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_IMPORT = 96 * 1024
MAX_LAYOUT = 24 * 1024
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")
_SENSITIVE = re.compile(
    r"(?i)(?:\b(?:bearer|basic)\s+\S+|(?:authorization|cookie|password|token|secret|session_id)\s*[:=]"
    r"|(?:mfa\.[\w-]{20,}|(?<![\w-])[\w-]{20,}\.[\w-]{5,}\.[\w-]{20,}))"
)


def safe_text(value: str) -> str:
    if _CONTROL.search(value) or _SENSITIVE.search(value):
        raise ValueError("remove control characters and sensitive content")
    return value


def safe_link(value: str) -> str:
    """Links are rendered, never fetched by Statuscord."""
    safe_text(value)
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or "@" in parts.netloc
        or parts.port == 0
        or re.search(r"""[\s"'<>\\\x60]""", value)
    ):
        raise ValueError("use a complete HTTPS link without credentials")
    return value


def iso_date(value: str) -> str:
    if not re.match(r"^\d{4}-\d{2}-\d{2}(?:T|$)", value):
        raise ValueError("expected an ISO date")
    datetime.fromisoformat(value)
    return value


def unicode_emoji(value: str) -> str:
    # A single symbol, flag, keycap or joined sequence; no custom IDs from untrusted users.
    unit = r"[\U0001F300-\U0001FAFF\u2300-\u23ff\u25aa-\u27bf\u2b00-\u2bff\u00a9\u00ae\u203c\u2049\u2122]"
    atom = unit + r"\ufe0f?[\U0001f3fb-\U0001f3ff]?"
    if not re.fullmatch(
        r"(?:[\U0001f1e6-\U0001f1ff]{2}|[#*0-9]\ufe0f?\u20e3|" + atom + r"(?:\u200d" + atom + r")*)",
        value,
    ):
        raise ValueError("choose a Unicode emoji")
    return value


Text = Annotated[str, Field(min_length=1, max_length=128), AfterValidator(safe_text)]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$"), AfterValidator(safe_text)]
Date = Annotated[Text, Field(max_length=40), AfterValidator(iso_date)]
Color = Annotated[int, Field(ge=0, le=0xFFFFFF)]
Number = Annotated[int, Field(ge=0, le=2**53 - 1)] | Annotated[float, Field(ge=0, le=2**53 - 1)]
EmojiText = Annotated[Text, Field(max_length=16), AfterValidator(unicode_emoji)]


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False)


class Link(Data):
    label: Annotated[Text, Field(max_length=32)]
    url: Annotated[str, Field(max_length=512), AfterValidator(safe_link)]
    emoji: EmojiText | None = None


class Progress(Data):
    since: Date | None = None
    tier: Text | Number | None = None
    unlocked_at: Date | None = None
    next_unlocked_at: Date | None = None
    progress: Number | None = None
    target: Number | None = None


class BadgeClaim(Progress):
    id: Key
    name: Text | None = None
    description: Annotated[str, Field(max_length=512), AfterValidator(safe_text)] | None = None
    icon: Annotated[str, Field(pattern=r"^(?:a_)?[A-Fa-f0-9]{32}$")] | None = None
    rarity: Text | Number | None = None
    category: Key | None = None


class Cosmetic(Data):
    type: Key
    id: Key | None = None
    sku_id: Key | None = None
    asset: Annotated[str, Field(pattern=r"^[A-Za-z0-9_./:-]{1,160}$"), AfterValidator(safe_text)] | None = (
        None
    )

    @model_validator(mode="after")
    def identified(self) -> Cosmetic:
        if not (self.id or self.sku_id or self.asset):
            raise ValueError("missing cosmetic identity")
        return self


class Account(Data):
    type: Key
    name: Text
    # Public account ID shown on the Discord profile (needed for Steam/YouTube/Spotify/Roblox links).
    id: Key | None = None


class ProfileImport(Data):
    version: Literal[1]
    user_id: Annotated[str, Field(pattern=r"^[0-9]{15,21}$")]
    bio: Annotated[str, Field(max_length=400), AfterValidator(safe_text)] | None = None
    pronouns: Annotated[Text, Field(max_length=40)] | None = None
    theme_colors: list[Color] | None = Field(default=None, min_length=2, max_length=2)
    badges: list[BadgeClaim] = Field(default_factory=list, max_length=256)
    nitro: Progress | None = None
    boost: Progress | None = None
    cosmetics: list[Cosmetic] = Field(default_factory=list, max_length=32)
    connected_accounts: list[Account] = Field(default_factory=list, max_length=32)
    links: list[Link] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def check_badges(self) -> ProfileImport:
        if len({b.id for b in self.badges}) != len(self.badges):
            raise ValueError("each badge ID must be unique")
        return self


Module = Literal[
    "banner",
    "identity",
    "platforms",
    "badges",
    "bio",
    "custom_status",
    "activities",
    "markdown",
    "links",
    "connections",
]
DEFAULT_MODULES: list[Module] = [
    "banner",
    "identity",
    "platforms",
    "badges",
    "bio",
    "custom_status",
    "activities",
    "markdown",
    "links",
    "connections",
]


class EmbedLayout(Data):
    version: Literal[1] = 1
    modules: list[Module] = Field(default_factory=lambda: list(DEFAULT_MODULES), max_length=10)
    avatar: bool = True
    accent_color: Color | None = None
    max_badges: int = Field(default=6, ge=0, le=32)
    max_activities: int = Field(default=3, ge=0, le=10)
    # None follows the visible profile dynamically; [] explicitly selects nothing.
    badges: list[Key] | None = Field(default=None, max_length=320)
    activities: list[Key] | None = Field(default=None, max_length=64)
    markdown: Annotated[str, Field(max_length=1000), AfterValidator(safe_text)] = ""
    profile_links: bool = True
    links: list[Link] = Field(default_factory=list, max_length=4)
    # Connected-account buttons show only their brand emoji (accounts without one keep a label).
    connection_icons_only: bool = False

    @field_validator("modules", "badges", "activities")
    @classmethod
    def unique(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("duplicate selection")
        return value
