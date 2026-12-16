"""Lanyard-compatible serialization (https://github.com/Phineas/lanyard).

Statuscord is a drop-in replacement for Lanyard's REST ``/v1/users/:id`` and WebSocket protocol:
existing Lanyard clients only need to change the host name. Field names and shapes below follow
Lanyard's public API; see docs/api/lanyard-compatibility.md for differences.
"""

from __future__ import annotations

from typing import Any

from ..models.presence import Activity, SpotifyTrack
from ..models.profile import Profile
from ..models.snapshot import UserSnapshot

LANYARD_USER_KEYS = (
    "id", "username", "avatar", "discriminator", "bot", "global_name", "avatar_decoration_data",
    "display_name", "public_flags", "primary_guild", "clan", "collectibles", "display_name_styles",
)  # fmt: skip


def lanyard_discord_user(profile: Profile) -> dict[str, Any]:
    raw = dict(profile.discord_user.raw) if profile.discord_user else {}
    data: dict[str, Any] = {
        "id": profile.id,
        "username": profile.username,
        "avatar": raw.get("avatar"),
        "discriminator": str(raw.get("discriminator") or "0"),
        "bot": profile.bot,
        "global_name": raw.get("global_name"),
        "avatar_decoration_data": raw.get("avatar_decoration_data"),
        "display_name": raw.get("global_name") or profile.username,
        "public_flags": profile.public_flags,
    }
    for key in ("primary_guild", "clan", "collectibles", "display_name_styles"):
        if key in raw:
            data[key] = raw[key]
    return data


def lanyard_activity(activity: Activity) -> dict[str, Any]:
    if activity.raw is not None:
        return dict(activity.raw)
    # Synthesized from the normalized model (external providers have no raw Discord object).
    data: dict[str, Any] = {"type": int(activity.type), "name": activity.name}
    for key in ("id", "application_id", "details", "state", "url", "created_at", "sync_id", "platform"):
        value = getattr(activity, key)
        if value is not None:
            data[key] = value
    if activity.timestamps:
        data["timestamps"] = activity.timestamps.model_dump(exclude_none=True)
    assets: dict[str, Any] = {}
    for prefix, image in (("large", activity.large_image), ("small", activity.small_image)):
        if image:
            assets[f"{prefix}_image"] = image.key
            if image.text:
                assets[f"{prefix}_text"] = image.text
    if assets:
        data["assets"] = assets
    if activity.emoji:
        data["emoji"] = activity.emoji.model_dump(exclude_none=True, exclude={"url"})
    if activity.buttons:
        data["buttons"] = list(activity.buttons)
    return data


def lanyard_spotify(track: SpotifyTrack | None) -> dict[str, Any] | None:
    if track is None:
        return None
    return {
        "track_id": track.track_id,
        "timestamps": track.timestamps.model_dump() if track.timestamps else None,
        "song": track.song,
        "artist": track.artist,
        "album_art_url": track.album_art_url,
        "album": track.album,
    }


def lanyard_presence(snapshot: UserSnapshot) -> dict[str, Any]:
    p = snapshot.presence
    return {
        "kv": dict(snapshot.kv),
        "spotify": lanyard_spotify(p.spotify),
        "discord_user": lanyard_discord_user(snapshot.profile),
        "activities": [lanyard_activity(a) for a in p.activities],
        "discord_status": p.status.value,
        "active_on_discord_web": "web" in p.platforms,
        "active_on_discord_desktop": "desktop" in p.platforms,
        "active_on_discord_mobile": "mobile" in p.platforms,
        "active_on_discord_embedded": "embedded" in p.platforms,
        "active_on_discord_vr": "vr" in p.platforms,
        "listening_to_spotify": p.spotify is not None,
    }


def success(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data}


def error(code: str, message: str) -> dict[str, Any]:
    return {"success": False, "error": {"code": code, "message": message}}
