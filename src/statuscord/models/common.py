"""Shared primitives for the normalized data model."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

DISCORD_EPOCH_MS = 1420070400000


def snowflake_to_datetime(snowflake: int | str) -> datetime:
    """Creation time encoded in a Discord snowflake ID."""
    ms = (int(snowflake) >> 22) + DISCORD_EPOCH_MS
    return datetime.fromtimestamp(ms / 1000, UTC)


def is_snowflake(value: object) -> bool:
    if not isinstance(value, str | int):
        return False
    text = str(value)
    return text.isdigit() and 15 <= len(text) <= 21


def utcnow() -> datetime:
    return datetime.now(UTC)


class FieldSource(StrEnum):
    """Where a piece of profile data came from. Renderers may label non-Discord data."""

    DISCORD = "discord"  # official Discord API (bot REST, gateway, or OAuth2)
    DERIVED = "derived"  # computed from Discord data (e.g. account age from the snowflake)
    USER = "user"  # provided by the user in Statuscord (not verified by Discord)
    PROVIDER = "provider"  # external presence provider


class Model(BaseModel):
    """Base model: tolerant of unknown input keys, stable JSON output."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class ImageRef(Model):
    """A displayable image.

    ``url`` is the best variant (animated when available); ``static_url`` is always a
    non-animated variant suitable for places that must not animate (e.g. PNG output).
    """

    url: str
    static_url: str | None = None
    animated: bool = False
    hash: str | None = None
