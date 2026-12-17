"""Central privacy filter.

Every public output (REST, WebSocket, HTML, SVG, PNG, Discord components, Open Graph) is built
from a snapshot that went through these functions, so a hidden field cannot leak through one
renderer while being hidden in another. Raw provider objects (used for Lanyard compatibility)
are filtered with the same rules as the normalized fields.
"""

from __future__ import annotations

import copy
from typing import Any

from ..models.presence import Activity, Presence
from ..models.profile import Profile
from ..models.settings import Visibility

_DETAIL_FIELDS = (
    "details",
    "details_url",
    "state",
    "state_url",
    "assets",
    "party",
    "buttons",
    "emoji",
    "sync_id",
    "url",
)
_TIMESTAMP_FIELDS = ("timestamps", "created_at")


def _strip_raw(raw: dict[str, Any] | None, keys: tuple[str, ...]) -> dict[str, Any] | None:
    if raw is None:
        return None
    return {k: v for k, v in raw.items() if k not in keys}


def _hidden(activity: Activity, vis: Visibility) -> bool:
    if activity.application_id and activity.application_id in vis.hidden_application_ids:
        return True
    hidden_names = {n.casefold() for n in vis.hidden_activity_names}
    return bool(activity.name) and activity.name.casefold() in hidden_names


def filter_activity(activity: Activity, vis: Visibility) -> Activity:
    update: dict[str, Any] = {}
    raw = activity.raw
    if not vis.activity_details and not activity.is_custom_status and not activity.is_spotify:
        update.update(
            details=None,
            details_url=None,
            state=None,
            state_url=None,
            large_image=None,
            small_image=None,
            party=None,
            buttons=[],
            url=None,
            sync_id=None,
            emoji=None,
        )
        raw = _strip_raw(raw, _DETAIL_FIELDS)
    if not vis.platforms:
        update["platform"] = None
        raw = _strip_raw(raw, ("platform", "supported_platforms"))
    if not vis.activity_timestamps:
        update.update(timestamps=None, created_at=None)
        raw = _strip_raw(raw, _TIMESTAMP_FIELDS)
    if not update:
        return activity
    filtered = activity.model_copy(update=update)
    filtered.raw = raw
    return filtered


def filter_presence(presence: Presence, vis: Visibility) -> Presence:
    if not vis.status:
        # Status hidden: report exactly what an invisible user looks like.
        return Presence.offline()

    activities: list[Activity] = []
    for activity in presence.activities:
        if activity.is_custom_status:
            if vis.custom_status:
                activities.append(filter_activity(activity, vis))
            continue
        if activity.is_spotify:
            if vis.spotify:
                activities.append(filter_activity(activity, vis))
            continue
        if not vis.activities or _hidden(activity, vis):
            continue
        activities.append(filter_activity(activity, vis))

    spotify = presence.spotify if vis.spotify else None
    if spotify is not None and not vis.activity_timestamps:
        spotify = spotify.model_copy(update={"timestamps": None})

    return presence.model_copy(
        update={
            "platforms": dict(presence.platforms) if vis.platforms else {},
            "activities": activities,
            "custom_status": presence.custom_status if vis.custom_status else None,
            "spotify": spotify,
        }
    )


def filter_profile(profile: Profile, vis: Visibility) -> Profile:
    update: dict[str, Any] = {}
    raw_drop: list[str] = []
    if not vis.banner:
        update["banner"] = None
        raw_drop.append("banner")
    if not vis.avatar_decoration:
        update["avatar_decoration"] = None
        raw_drop.append("avatar_decoration_data")
    if not vis.nameplate:
        update["nameplate"] = None
        raw_drop.append("collectibles")
    if not vis.primary_guild:
        update["primary_guild"] = None
        raw_drop.extend(["primary_guild", "clan"])
    if not vis.badges:
        update["badges"] = []
        update["public_flags"] = 0
        update["nitro"] = None
        update["boost"] = None
        raw_drop.append("public_flags")
    if not vis.bio:
        update["bio"] = None
    if not vis.pronouns:
        update["pronouns"] = None
    if not vis.links:
        update["links"] = []
        update["connected_accounts"] = []
        if vis.badges:
            update["badges"] = [
                badge.model_copy(
                    update={
                        "link": None,
                        "reported": badge.reported.model_copy(update={"link": None})
                        if badge.reported
                        else None,
                    }
                )
                for badge in profile.badges
            ]
    # Equipped profile art has its own gates. Unknown kinds retain the conservative group gate.
    slots = {"profile_effect": vis.profile_effect, "profile_frame": vis.profile_frame}
    other = vis.avatar_decoration and vis.nameplate
    if not (other and all(slots.values())):
        update["cosmetics"] = [item for item in profile.cosmetics if slots.get(item.type, other)]
        if "collectibles" not in raw_drop:
            raw_drop.append("collectibles")
    if not update:
        return profile
    update["sources"] = {
        k: v for k, v in profile.sources.items() if k not in update or (k == "cosmetics" and update[k])
    }
    filtered = profile.model_copy(update=update)
    if profile.discord_user is not None and raw_drop:
        du = profile.discord_user.model_copy(deep=True)
        du.raw = {k: v for k, v in copy.deepcopy(profile.discord_user.raw).items() if k not in raw_drop}
        for key in raw_drop:
            if key == "public_flags":
                du.public_flags = 0
            elif key in ("banner", "avatar_decoration_data", "collectibles", "primary_guild"):
                setattr(du, key, None)
        if "collectibles" in raw_drop and other and profile.discord_user.collectibles:
            # Keep the nameplate available to Lanyard clients, never hidden slots or unrecognized keys.
            visible = {
                k: v for k, v in profile.discord_user.collectibles.items() if k == "nameplate" or slots.get(k)
            }
            if visible:
                du.collectibles = du.raw["collectibles"] = visible
        filtered.discord_user = du
    else:
        filtered.discord_user = profile.discord_user
    return filtered


def filter_kv(kv: dict[str, str], vis: Visibility) -> dict[str, str]:
    return dict(kv) if vis.kv else {}
