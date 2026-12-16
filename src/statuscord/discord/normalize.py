"""Pure functions that turn raw Discord payloads into the normalized model.

No I/O happens here, which keeps the gateway collector thin and these functions easy to test
against recorded fixtures. Unknown or malformed fields are dropped instead of raising.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ..models.common import utcnow
from ..models.presence import (
    Activity,
    ActivityImage,
    ActivityParty,
    ActivityTimestamps,
    ActivityType,
    CustomStatus,
    Emoji,
    Presence,
    SpotifyTrack,
    Status,
)
from ..models.profile import DiscordUser
from .cdn import Cdn

TEXT_LIMIT = 256
_PLATFORM_KEY = re.compile(r"^[a-z][a-z0-9_]{0,15}$")

# Only these user-object keys are ever stored or republished. Private OAuth fields such as
# email, verified, mfa_enabled, locale and flags are dropped on purpose.
PUBLIC_USER_KEYS = frozenset(
    {
        "id", "username", "discriminator", "global_name", "avatar", "banner", "accent_color",
        "public_flags", "bot", "system", "avatar_decoration_data", "collectibles",
        "primary_guild", "clan", "display_name_styles",
    }
)  # fmt: skip

# Activity keys republished in Lanyard-compatible output. ``secrets`` (join/spectate
# secrets) is never forwarded even if present.
PUBLIC_ACTIVITY_KEYS = frozenset(
    {
        "id", "name", "type", "url", "created_at", "timestamps", "application_id", "details",
        "details_url", "state", "state_url", "emoji", "party", "assets", "instance", "flags",
        "buttons", "sync_id", "platform", "status_display_type", "supported_platforms",
    }
)  # fmt: skip


def _str(value: Any, limit: int = TEXT_LIMIT) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text[:limit] if text else None


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _snowflake(value: Any) -> str | None:
    text = None if value is None else str(value)
    return text if text and text.isdigit() else None


def _https(value: Any) -> str | None:
    text = _str(value, 1024)
    return text if text and text.lower().startswith("https://") else None


# --------------------------------------------------------------------------- users


def sanitize_user(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if k in PUBLIC_USER_KEYS}


def normalize_user(raw: dict[str, Any]) -> DiscordUser:
    clean = sanitize_user(raw)
    primary_guild = clean.get("primary_guild") or clean.get("clan")
    return DiscordUser(
        id=str(clean["id"]),
        username=_str(clean.get("username"), 64) or "",
        discriminator=str(clean.get("discriminator") or "0"),
        global_name=_str(clean.get("global_name"), 64),
        avatar=_str(clean.get("avatar"), 64),
        banner=_str(clean.get("banner"), 64),
        accent_color=_int(clean.get("accent_color")),
        public_flags=_int(clean.get("public_flags")) or 0,
        bot=bool(clean.get("bot", False)),
        avatar_decoration_data=clean.get("avatar_decoration_data") or None,
        collectibles=clean.get("collectibles") or None,
        primary_guild=primary_guild or None,
        display_name_styles=clean.get("display_name_styles") or None,
        raw=clean,
    )


def merge_user(existing: DiscordUser | None, partial: dict[str, Any]) -> DiscordUser:
    """Merge a partial user (e.g. from PRESENCE_UPDATE) into a cached full user."""
    if existing is None:
        return normalize_user(partial)
    merged = dict(existing.raw)
    merged.update(sanitize_user(partial))
    return normalize_user(merged)


# --------------------------------------------------------------------------- activities


def normalize_emoji(raw: Any, cdn: Cdn) -> Emoji | None:
    if not isinstance(raw, dict):
        return None
    emoji_id = _snowflake(raw.get("id"))
    animated = bool(raw.get("animated", False))
    name = _str(raw.get("name"), 64)
    if not emoji_id and not name:
        return None
    return Emoji(
        name=name,
        id=emoji_id,
        animated=animated,
        url=cdn.emoji(emoji_id, animated=animated) if emoji_id else None,
    )


def _image(assets: dict[str, Any], prefix: str, app_id: str | None, cdn: Cdn) -> ActivityImage | None:
    key = _str(assets.get(f"{prefix}_image"), 512)
    if not key:
        return None
    return ActivityImage(
        key=key,
        url=cdn.activity_image(key, app_id),
        text=_str(assets.get(f"{prefix}_text")),
        link=_https(assets.get(f"{prefix}_url")),
    )


def sanitize_activity(raw: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in raw.items() if k in PUBLIC_ACTIVITY_KEYS}


def normalize_activity(raw: dict[str, Any], cdn: Cdn) -> Activity:
    app_id = _snowflake(raw.get("application_id"))
    assets = raw.get("assets") if isinstance(raw.get("assets"), dict) else {}
    timestamps = raw.get("timestamps") if isinstance(raw.get("timestamps"), dict) else None
    party_raw = raw.get("party") if isinstance(raw.get("party"), dict) else None

    party = None
    if party_raw:
        size = party_raw.get("size")
        current = max_ = None
        if isinstance(size, list) and len(size) == 2:
            current, max_ = _int(size[0]), _int(size[1])
        party = ActivityParty(id=_str(party_raw.get("id")), current=current, max=max_)

    buttons: list[str] = []
    for button in raw.get("buttons") or []:
        label = button.get("label") if isinstance(button, dict) else button
        if isinstance(label, str) and label:
            buttons.append(label[:64])

    activity_type = _int(raw.get("type"))
    return Activity(
        id=_str(raw.get("id"), 128),
        type=activity_type if activity_type is not None else ActivityType.PLAYING,
        name=_str(raw.get("name")) or "",
        application_id=app_id,
        details=_str(raw.get("details")),
        details_url=_https(raw.get("details_url")),
        state=_str(raw.get("state")),
        state_url=_https(raw.get("state_url")),
        url=_https(raw.get("url")),
        created_at=_int(raw.get("created_at")),
        timestamps=(
            ActivityTimestamps(start=_int(timestamps.get("start")), end=_int(timestamps.get("end")))
            if timestamps and (timestamps.get("start") is not None or timestamps.get("end") is not None)
            else None
        ),
        large_image=_image(assets, "large", app_id, cdn),
        small_image=_image(assets, "small", app_id, cdn),
        party=party,
        buttons=buttons[:2],
        platform=_str(raw.get("platform"), 32),
        status_display_type=_int(raw.get("status_display_type")),
        flags=_int(raw.get("flags")) or 0,
        emoji=normalize_emoji(raw.get("emoji"), cdn),
        sync_id=_str(raw.get("sync_id"), 64),
        raw=sanitize_activity(raw),
    )


def spotify_from_activities(activities: list[Activity]) -> SpotifyTrack | None:
    for activity in activities:
        if not activity.is_spotify:
            continue
        artist = activity.state or ""
        album_art = None
        if activity.large_image and activity.large_image.key.startswith("spotify:"):
            album_art = activity.large_image.url
        return SpotifyTrack(
            track_id=activity.sync_id,
            song=activity.details or "",
            artist=artist,
            artists=[a.strip() for a in artist.split(";") if a.strip()],
            album=activity.large_image.text if activity.large_image else None,
            album_art_url=album_art,
            timestamps=activity.timestamps,
            track_url=f"https://open.spotify.com/track/{activity.sync_id}" if activity.sync_id else None,
        )
    return None


def custom_status_from_activities(activities: list[Activity]) -> CustomStatus | None:
    for activity in activities:
        if activity.is_custom_status:
            if not activity.state and not activity.emoji:
                return None
            return CustomStatus(text=activity.state, emoji=activity.emoji)
    return None


# --------------------------------------------------------------------------- presence


def normalize_client_status(raw: Any) -> dict[str, Status]:
    """Per-platform statuses. Keys are kept as sent (validated), so undocumented platforms such
    as ``embedded`` or ``vr`` appear only if Discord actually reports them."""
    if not isinstance(raw, dict):
        return {}
    platforms: dict[str, Status] = {}
    for key, value in raw.items():
        name = str(key).lower()
        if not _PLATFORM_KEY.fullmatch(name):
            continue
        status = Status.parse(value)
        if status != Status.OFFLINE:
            platforms[name] = status
    return platforms


def normalize_presence(raw: dict[str, Any], cdn: Cdn, *, now: datetime | None = None) -> Presence:
    """Normalize a Gateway presence (PRESENCE_UPDATE ``d`` or an entry of ``presences``)."""
    status = Status.parse(raw.get("status"))
    platforms = normalize_client_status(raw.get("client_status"))
    raw_activities = raw.get("activities") if isinstance(raw.get("activities"), list) else []
    activities = [normalize_activity(a, cdn) for a in raw_activities if isinstance(a, dict)]
    if status == Status.OFFLINE:
        platforms, activities = {}, []
    return Presence(
        status=status,
        platforms=platforms,
        activities=activities,
        custom_status=custom_status_from_activities(activities),
        spotify=spotify_from_activities(activities),
        updated_at=now or utcnow(),
        source="discord",
    )
