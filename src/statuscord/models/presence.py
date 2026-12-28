"""Normalized presence model.

This is the canonical in-memory/over-the-wire representation of a user's presence. It is
produced by presence providers (the Discord gateway collector today, external providers
later) and consumed by every API serializer and renderer.
"""

from __future__ import annotations

from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Any

from pydantic import Field

from .common import Model


class Status(StrEnum):
    ONLINE = "online"
    IDLE = "idle"
    DND = "dnd"
    OFFLINE = "offline"

    @classmethod
    def parse(cls, value: object) -> Status:
        if isinstance(value, Status):
            return value
        text = str(value or "").lower()
        if text == "invisible":  # never visible to others; treat as offline
            return cls.OFFLINE
        try:
            return cls(text)
        except ValueError:
            return cls.OFFLINE


class Platform(StrEnum):
    """Known client platforms.

    ``desktop``, ``mobile``, ``web`` and ``vr`` (since 2026-08-03) are documented keys of the
    Gateway Client Status object. ``embedded`` (consoles/embedded clients) is undocumented and
    experimental: it is reported only if the gateway actually sends it, never assumed. Unknown
    keys are preserved as plain strings.
    """

    DESKTOP = "desktop"
    MOBILE = "mobile"
    WEB = "web"
    EMBEDDED = "embedded"
    VR = "vr"


DOCUMENTED_PLATFORMS: tuple[str, ...] = (Platform.DESKTOP, Platform.MOBILE, Platform.WEB, Platform.VR)
PLATFORM_ORDER: tuple[str, ...] = (
    Platform.DESKTOP,
    Platform.MOBILE,
    Platform.WEB,
    Platform.VR,
    Platform.EMBEDDED,
)


class ActivityType(IntEnum):
    PLAYING = 0
    STREAMING = 1
    LISTENING = 2
    WATCHING = 3
    CUSTOM = 4
    COMPETING = 5


class ActivityTimestamps(Model):
    """Unix epoch milliseconds."""

    start: int | None = None
    end: int | None = None


class ActivityImage(Model):
    key: str
    """Raw asset key as sent by Discord (application asset id, ``mp:...``, ``spotify:...``)."""
    url: str | None = None
    """Resolved HTTPS URL, or ``None`` when the key format is unknown."""
    text: str | None = None
    link: str | None = None


class Emoji(Model):
    name: str | None = None
    id: str | None = None
    animated: bool = False
    url: str | None = None
    """CDN URL for custom emoji; ``None`` for unicode emoji (render ``name`` as text)."""


class ActivityParty(Model):
    id: str | None = None
    current: int | None = None
    max: int | None = None


class Activity(Model):
    id: str | None = None
    type: int = ActivityType.PLAYING
    name: str = ""
    application_id: str | None = None
    details: str | None = None
    details_url: str | None = None
    state: str | None = None
    state_url: str | None = None
    url: str | None = None
    created_at: int | None = None
    timestamps: ActivityTimestamps | None = None
    large_image: ActivityImage | None = None
    small_image: ActivityImage | None = None
    party: ActivityParty | None = None
    buttons: list[str] = Field(default_factory=list)
    """Button labels. Bots only receive labels, never the URLs."""
    platform: str | None = None
    status_display_type: int | None = None
    flags: int = 0
    emoji: Emoji | None = None
    sync_id: str | None = None
    application_icon_url: str | None = None
    """Application icon, resolved at snapshot time for activities without artwork of their own
    (what Discord's client shows for a detected game). Never stored."""

    raw: dict[str, Any] | None = Field(default=None, exclude=True, repr=False)
    """Original provider object (Discord gateway activity). Used for Lanyard compatibility."""

    @property
    def is_custom_status(self) -> bool:
        return self.type == ActivityType.CUSTOM

    @property
    def is_spotify(self) -> bool:
        return self.type == ActivityType.LISTENING and self.name == "Spotify" and bool(self.sync_id)


class SpotifyTrack(Model):
    track_id: str | None = None
    song: str = ""
    artist: str = ""
    """Artists exactly as Discord sends them (``"; "``-separated)."""
    artists: list[str] = Field(default_factory=list)
    album: str | None = None
    album_art_url: str | None = None
    timestamps: ActivityTimestamps | None = None
    track_url: str | None = None

    @property
    def duration_ms(self) -> int | None:
        ts = self.timestamps
        if ts and ts.start is not None and ts.end is not None and ts.end > ts.start:
            return ts.end - ts.start
        return None


class CustomStatus(Model):
    text: str | None = None
    emoji: Emoji | None = None


class Presence(Model):
    status: Status = Status.OFFLINE
    platforms: dict[str, Status] = Field(default_factory=dict)
    """Per-client status, e.g. ``{"desktop": "online", "mobile": "idle"}``. Each platform keeps its
    own state; absent keys mean the user is not connected on that platform."""
    activities: list[Activity] = Field(default_factory=list)
    """All activities in provider order (including custom status and Spotify)."""
    custom_status: CustomStatus | None = None
    spotify: SpotifyTrack | None = None
    updated_at: datetime | None = None
    source: str = "discord"

    @property
    def is_offline(self) -> bool:
        return self.status == Status.OFFLINE

    def platform_status(self, platform: str) -> Status | None:
        return self.platforms.get(platform)

    def rich_activities(self) -> list[Activity]:
        """Activities except custom status and the Spotify listening activity.

        The gateway can report one game twice (e.g. two detected processes of the same
        application); like Discord's client, only the first of identical-looking entries is kept.
        """
        seen: set[tuple[Any, ...]] = set()
        result: list[Activity] = []
        for a in self.activities:
            if a.is_custom_status or a.is_spotify:
                continue
            key = (a.type, a.application_id, a.name, a.details, a.state, a.party.id if a.party else None)
            if key not in seen:
                seen.add(key)
                result.append(a)
        return result

    @classmethod
    def offline(cls) -> Presence:
        return cls(status=Status.OFFLINE)
