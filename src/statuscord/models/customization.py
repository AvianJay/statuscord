"""Versioned wire formats for optional self-reported data and Discord link layouts.

No raw Discord objects, privileged flags, arbitrary media URLs or raw component JSON.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_IMPORT = 96 * 1024
MAX_LAYOUT = 24 * 1024
BADGE_LIMIT = 6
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


def asset_path(value: str) -> str:
    """A relative Discord asset key, not a URL or traversal path."""
    safe_text(value)
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]*", value) or ".." in value or "//" in value:
        raise ValueError("expected a relative asset key")
    return value


def asset_url(value: str) -> str:
    """Metadata only: never use submitted URLs as a fetch target."""
    parts = urlsplit(safe_link(value))
    if (
        parts.netloc != "cdn.discordapp.com"
        or not parts.path.startswith(
            (
                "/avatars/",
                "/embed/avatars/",
                "/banners/",
                "/clan-badges/",
                "/guild-tag-badges/",
                "/avatar-decoration-presets/",
                "/badge-icons/",
                "/assets/collectibles/",
                "/assets/content/",
                "/assets/profile_effects/",
                "/media/v1/collectibles-shop/",
            )
        )
        or parts.fragment
        or (
            parts.query
            and not all(
                re.fullmatch(r"(?:size=[0-9]{1,4}|passthrough=(?:true|false))", item)
                for item in parts.query.split("&")
            )
        )
    ):
        raise ValueError("expected a Discord CDN asset")
    asset_path(parts.path[1:])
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
Snowflake = Annotated[str, Field(pattern=r"^[0-9]{15,21}$")]
ImageHash = Annotated[str, Field(pattern=r"^(?:a_)?[A-Fa-f0-9]{32}$")]
Description = Annotated[str, Field(max_length=512), AfterValidator(safe_text)]
Bio = Annotated[str, Field(max_length=400), AfterValidator(safe_text)]
Pronouns = Annotated[Text, Field(max_length=40)]
ThemeColors = Annotated[list[Color], Field(min_length=2, max_length=2)]
AssetURL = Annotated[str, Field(max_length=512), AfterValidator(asset_url)]
AssetPath = Annotated[str, Field(max_length=256), AfterValidator(asset_path)]
LinkURL = Annotated[str, Field(max_length=512), AfterValidator(safe_link)]
Dimension = Annotated[int, Field(ge=0, le=65535)]


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False)


class Link(Data):
    label: Annotated[Text, Field(max_length=32)]
    url: LinkURL
    emoji: EmojiText | None = None


class Progress(Data):
    since: Date | None = None
    tier: Text | Number | None = None
    unlocked_at: Date | None = None
    next_unlocked_at: Date | None = None
    progress: Number | None = None
    target: Number | None = None
    unit: Text | None = None
    milestone_text: Description | None = None


class BadgeClaim(Progress):
    id: Key
    name: Text | None = None
    description: Description | None = None
    icon: ImageHash | None = None
    rarity: Text | Number | None = None
    category: Key | None = None
    displayed: bool | None = None
    earned: bool | None = None
    directory_id: Key | None = None
    icon_url: AssetURL | None = None
    simple_icon: AssetURL | AssetPath | None = None
    artwork: AssetURL | AssetPath | None = None
    link: LinkURL | None = None
    next_tier: Text | Number | None = None
    leveling_instructions: Description | None = None
    milestones: list[Progress] | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_icon(self) -> BadgeClaim:
        for ref in (self.simple_icon, self.artwork):
            if (
                ref
                and urlsplit(ref).scheme
                and not urlsplit(ref).path.startswith(("/badge-icons/", "/assets/content/"))
            ):
                raise ValueError("expected badge artwork")
        if self.icon_url:
            match = re.fullmatch(
                r"/(?:badge-icons/((?:a_)?[a-fA-F0-9]{32})|assets/content/[a-fA-F0-9]{64})\.(?:png|webp|gif)",
                urlsplit(self.icon_url).path,
            )
            if not match or (self.icon and self.icon != match[1]):
                raise ValueError("inconsistent badge artwork")
        return self


class BadgeDirectory(Data):
    """Owner-only reference data. Nothing here establishes badge ownership."""

    displayed_ids: list[Key] | None = Field(default=None, max_length=256)
    earned_ids: list[Key] | None = Field(default=None, max_length=256)
    catalog: list[BadgeClaim] | None = Field(default=None, max_length=512)


class Position(Data):
    x: float | None = None
    y: float | None = None


class LayerSource(Data):
    src: AssetURL | AssetPath

    @field_validator("src")
    @classmethod
    def effect_asset(cls, value: str) -> str:
        ref = urlsplit(value)
        if ref.scheme and not ref.path.startswith(("/assets/", "/media/v1/collectibles-shop/")):
            raise ValueError("expected a collectible asset")
        return value


class EffectLayer(LayerSource):
    width: Dimension | None = None
    height: Dimension | None = None
    position: Position | None = None
    loop: bool | None = None
    duration: Number | None = None
    start: Number | None = None
    loop_delay: Number | None = None
    z_index: int | None = None


class FrameLayer(LayerSource):
    id: Snowflake | None = None
    type: Literal["staple", "rail", "border"]
    anchor: Literal["top", "bottom", "center"] | None = None
    order: Literal["front", "back"] | None = None
    responsive: bool | None = None


class Cosmetic(Data):
    type: Key
    id: Key | None = None
    sku_id: Key | None = None
    product_id: Key | None = None
    item_id: Key | None = None
    store_listing_id: Snowflake | None = None
    asset: AssetPath | None = None
    name: Text | None = None
    description: Description | None = None
    label: Description | None = None
    palette: Text | None = None
    expires_at: Date | Number | None = None
    animation_type: Text | Number | None = None
    inner_width: Number | None = None
    overflow_bottom: Number | None = None
    overflow_top: Number | None = None
    overflow_horizontal: Number | None = None
    effects: list[EffectLayer] | None = Field(default=None, max_length=32)
    still: LayerSource | None = None
    static_frame_src: AssetURL | None = None
    reduced_motion_src: AssetURL | None = None
    thumbnail_preview_src: AssetURL | None = None
    layers: list[FrameLayer] | None = Field(default=None, max_length=16)

    @model_validator(mode="after")
    def identified(self) -> Cosmetic:
        if not (self.id or self.sku_id or self.product_id or self.item_id or self.asset):
            raise ValueError("missing cosmetic identity")
        return self


class Account(Data):
    type: Key
    name: Text
    # Public account ID shown on the Discord profile (needed for Steam/YouTube/Spotify/Roblox links).
    id: Key | None = None
    url: LinkURL | None = None

    @model_validator(mode="after")
    def check_url(self) -> Account:
        from ..discord.connections import connection_url

        if self.url and self.url != connection_url(self.type, self.name, self.id):
            raise ValueError("unexpected public account URL")
        return self


class ImportedProfile(Data):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: Snowflake | None = None
    username: Text | None = None
    global_name: Text | None = None
    avatar: ImageHash | None = None
    banner: ImageHash | None = None
    avatar_url: AssetURL | None = None
    banner_url: AssetURL | None = None
    bio: Bio | None = None
    pronouns: Pronouns | None = None
    theme_colors: ThemeColors | None = None
    accent_color: Color | None = None


class DisplayNameStyles(Data):
    font_id: Key | Number | None = None
    effect_id: Key | Number | None = None
    colors: list[Color] | None = Field(default=None, max_length=16)


class Appearance(Data):
    display_name_styles: DisplayNameStyles | None = None


class ClanBadge(Data):
    guild_id: Snowflake | None = None
    tag: Annotated[Text, Field(max_length=8)] | None = None
    badge: ImageHash | None = None
    badge_url: AssetURL | None = None

    @model_validator(mode="after")
    def match_guild(self) -> ClanBadge:
        if self.badge_url:
            match = re.fullmatch(
                r"/(?:guild-tag-badges|clan-badges)/([0-9]{15,21})/([a-fA-F0-9]{32})\.(?:png|webp)",
                urlsplit(self.badge_url).path,
            )
            if not match or match[1] != self.guild_id or (self.badge and match[2] != self.badge):
                raise ValueError("inconsistent guild badge")
        return self


class ExportSource(Data):
    build_id: Key | Number | None = None


class ExportAsset(Data):
    type: Key
    id: Key | None = None
    sku_id: Key | None = None
    variant: AssetPath | None = None
    url: AssetURL
    width: Dimension | None = None
    height: Dimension | None = None
    mime_type: Annotated[str, Field(pattern=r"^(image|video)/[a-zA-Z0-9.+-]{1,32}$")] | None = None
    size: int | None = Field(default=None, ge=0, le=2**53 - 1)
    sha256: Annotated[str, Field(pattern=r"^[a-fA-F0-9]{64}$")] | None = None


EQUIPPED = ("avatar_decoration", "profile_effect", "profile_frame", "nameplate")
_V1_ONLY = {"bio", "pronouns", "theme_colors", "cosmetics", "connected_accounts"}
_COMMON = {"user_id", "version", "badges", "links", "nitro", "boost"}


class ProfileImport(Data):
    model_config = ConfigDict(str_strip_whitespace=False)

    version: Literal[1, 2]
    user_id: Snowflake
    bio: Bio | None = None
    pronouns: Pronouns | None = None
    theme_colors: ThemeColors | None = None
    badges: list[BadgeClaim] = Field(default_factory=list, max_length=256)
    nitro: Progress | None = None
    boost: Progress | None = None
    cosmetics: list[Cosmetic] = Field(default_factory=list, max_length=32)
    connected_accounts: list[Account] = Field(default_factory=list, max_length=32)
    links: list[Link] = Field(default_factory=list, max_length=8)
    generated_at: Date | None = None
    source: ExportSource | None = None
    profile: ImportedProfile | None = None
    appearance: Appearance | None = None
    avatar_decoration: Cosmetic | None = None
    profile_effect: Cosmetic | None = None
    profile_frame: Cosmetic | None = None
    nameplate: Cosmetic | None = None
    collectibles: list[Cosmetic] = Field(default_factory=list, max_length=32)
    clan_badge: ClanBadge | None = None
    connections: list[Account] = Field(default_factory=list, max_length=32)
    badge_directory: BadgeDirectory | None = None
    assets: list[ExportAsset] = Field(default_factory=list, max_length=512)

    @model_validator(mode="before")
    @classmethod
    def check_version(cls, data: Any) -> Any:
        if not isinstance(data, dict) or type(data.get("version")) is not int:
            raise ValueError("invalid version")
        if data["version"] == 1:
            if data.keys() - _COMMON - _V1_ONLY:
                raise ValueError("unexpected version 1 fields")
            return data
        if data.keys() & _V1_ONLY:
            raise ValueError("unexpected version 2 fields")
        # A dashboard selection can exclude the whole profile section, but
        # the export must always identify the signed-in account.
        if "user_id" not in data and isinstance(data.get("profile"), dict):
            data = {**data, "user_id": data["profile"].get("id")}
        for kind in EQUIPPED:
            item = data.get(kind)
            if isinstance(item, dict) and "type" not in item:
                data = {**data, kind: {"type": kind, **item}}
        return data

    @model_validator(mode="after")
    def check_consistency(self) -> ProfileImport:
        if self.profile and self.profile.id and self.profile.id != self.user_id:
            raise ValueError("account mismatch")
        if self.profile:
            for kind in ("avatar", "banner"):
                value = getattr(self.profile, f"{kind}_url")
                if not value:
                    continue
                image_hash = getattr(self.profile, kind)
                path = urlsplit(value).path
                if kind == "avatar" and not image_hash and re.fullmatch(r"/embed/avatars/[0-5]\.png", path):
                    continue
                match = re.fullmatch(
                    rf"/{kind}s/{self.user_id}/((?:a_)?[a-fA-F0-9]{{32}})\.(?:png|webp|gif|jpg)", path
                )
                if not match or (image_hash and match[1] != image_hash):
                    raise ValueError("inconsistent profile image")
        for asset in self.assets:
            path = urlsplit(asset.url).path
            if path.startswith(("/avatars/", "/banners/")) and path.split("/")[2] != self.user_id:
                raise ValueError("asset account mismatch")
        for kind in EQUIPPED:
            item = getattr(self, kind)
            if item and item.type != kind:
                raise ValueError("incorrect cosmetic type")
        if any(c.type in EQUIPPED for c in self.collectibles):
            raise ValueError("use the dedicated equipped cosmetic field")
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
    max_badges: int = Field(default=BADGE_LIMIT, ge=0, le=32)
    max_activities: int = Field(default=3, ge=0, le=10)
    # None follows the visible profile dynamically; [] explicitly selects nothing.
    badges: list[Key] | None = Field(default=None, max_length=320)
    activities: list[Key] | None = Field(default=None, max_length=64)
    markdown: Annotated[str, Field(max_length=1000), AfterValidator(safe_text)] = ""
    profile_links: bool = True
    links: list[Link] = Field(default_factory=list, max_length=4)
    # Connected-account buttons show only their brand emoji (accounts without one keep a label).
    connection_icons_only: bool = False
    # One link row ending in a menu with the accounts and the links that don't fit. Off by default: before
    # iOS 359.1 / Android 359.24 the menu doesn't open in link previews (discord-api-docs#8800).
    overflow_menu: bool = False

    @field_validator("max_badges")
    @classmethod
    def badge_limit(cls, value: int) -> int:
        # Older layouts allowed up to 32; keep them readable.
        return min(value, BADGE_LIMIT)

    @field_validator("modules", "badges", "activities")
    @classmethod
    def unique(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("duplicate selection")
        return value
