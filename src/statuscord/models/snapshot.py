"""The public, privacy-filtered view of a user that every renderer and API serializer consumes."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from .common import Model, utcnow
from .customization import EmbedLayout
from .presence import Presence
from .profile import Profile


class UserSnapshot(Model):
    user_id: str
    profile: Profile
    embed_layout: EmbedLayout = Field(default_factory=EmbedLayout, exclude=True, repr=False)
    presence: Presence
    kv: dict[str, str] = Field(default_factory=dict)
    slug: str | None = None
    generated_at: datetime = Field(default_factory=utcnow)
    presence_known: bool = False
    """``False`` when the collector has no presence for the user (bot restarted, user not in a
    watched guild yet...). ``presence`` is then a synthetic offline presence."""
