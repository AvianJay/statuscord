"""SQL tables. Presence is intentionally NOT stored here (no presence history is retained)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models.common import utcnow
from .db import Base, UTCDateTime


class UserRow(Base):
    """A Discord user who logged in to Statuscord.

    ``public`` is the explicit publication consent. Joining a watched guild alone never sets it.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    slug: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    consented_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    """Version of the publication consent text the user acknowledged (Developer Terms §5(b) proof)."""

    visibility: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    overrides: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    card: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    discord_user: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    """Cached *public* Discord user object (see discord.normalize.PUBLIC_USER_KEYS)."""
    discord_user_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    premium_type: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Nitro type observed via OAuth2 ``identify`` at the last login (may be stale)."""
    premium_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ProfileExtrasRow(Base):
    """Additive migration via create_all. Existing profiles require no backfill."""

    __tablename__ = "profile_extras"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    imported: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    embed_layout: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class CollectibleRow(Base):
    """Public catalog metadata, never equipment/ownership or an account's import."""

    __tablename__ = "collectible_products"
    sku_id: Mapped[str] = mapped_column(String(21), primary_key=True)
    item: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    refresh_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class ApiKeyRow(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class KvRow(Base):
    __tablename__ = "kv"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_kv_user_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class SessionRow(Base):
    """Dashboard login session. Only a hash of the session token is stored."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
