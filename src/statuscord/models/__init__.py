"""Normalized Statuscord data model shared by providers, APIs and renderers."""

from .common import FieldSource, ImageRef, snowflake_to_datetime
from .presence import (
    DOCUMENTED_PLATFORMS,
    PLATFORM_ORDER,
    Activity,
    ActivityImage,
    ActivityParty,
    ActivityTimestamps,
    ActivityType,
    CustomStatus,
    Emoji,
    Platform,
    Presence,
    SpotifyTrack,
    Status,
)
from .profile import (
    AvatarDecoration,
    Badge,
    BadgeSource,
    DiscordUser,
    Nameplate,
    PrimaryGuild,
    Profile,
    ProfileLink,
)
from .settings import CardConfig, ProfileOverrides, Visibility
from .snapshot import UserSnapshot

__all__ = [
    "DOCUMENTED_PLATFORMS",
    "PLATFORM_ORDER",
    "Activity",
    "ActivityImage",
    "ActivityParty",
    "ActivityTimestamps",
    "ActivityType",
    "AvatarDecoration",
    "Badge",
    "BadgeSource",
    "CardConfig",
    "CustomStatus",
    "DiscordUser",
    "Emoji",
    "FieldSource",
    "ImageRef",
    "Nameplate",
    "Platform",
    "Presence",
    "PrimaryGuild",
    "Profile",
    "ProfileLink",
    "ProfileOverrides",
    "SpotifyTrack",
    "Status",
    "UserSnapshot",
    "Visibility",
    "snowflake_to_datetime",
]
