"""Runtime configuration, loaded from environment variables (prefix ``STATUSCORD_``).

Every setting can also be placed in a ``.env`` file in the working directory.
See ``.env.example`` for a documented template.
"""

from __future__ import annotations

from enum import StrEnum
from functools import cached_property
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TEST = "test"


class Role(StrEnum):
    """Which components this process runs.

    ``all``       — API + gateway collector in one process (simplest deployment).
    ``api``       — HTTP/WebSocket API only (requires Redis to receive presence from a collector).
    ``collector`` — Discord gateway collector only (publishes presence through Redis).
    """

    ALL = "all"
    API = "api"
    COLLECTOR = "collector"


class PngBackend(StrEnum):
    NONE = "none"
    CHROMIUM = "chromium"
    TAKUMI = "takumi"


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="STATUSCORD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ general
    env: Environment = Environment.DEVELOPMENT
    role: Role = Role.ALL
    host: str = "127.0.0.1"
    port: int = 8080
    log_level: str = "INFO"
    log_format: str = Field(default="console", pattern="^(console|json)$")

    public_url: str = "http://localhost:8080"
    """Base URL of public pages (profile pages, cards, embeds). No trailing slash."""

    api_url: str | None = None
    """Base URL of the API (REST + WebSocket). Defaults to ``public_url``."""

    data_dir: Path = Path("data")
    database_url: str | None = None
    """SQLAlchemy async URL. Defaults to a SQLite file inside ``data_dir``."""

    redis_url: str | None = None
    """Optional Redis/Valkey URL. Required when running ``api`` and ``collector`` as separate processes."""

    secret_key: SecretStr = SecretStr("")
    """Server-side secret used to pepper API-key/session hashes. Required in production."""

    # ------------------------------------------------------------------ discord
    discord_api_base: str = "https://discord.com/api/v10"
    discord_cdn_base: str = "https://cdn.discordapp.com"
    discord_application_id: str | None = None
    discord_client_secret: SecretStr | None = None
    discord_bot_token: SecretStr | None = None

    discord_home_guild_ids: str = ""
    """Comma separated guild IDs the bot watches presences in (the "Statuscord" server)."""

    discord_invite_url: str | None = None
    """Public invite to the home guild, shown to users after they opt in."""

    discord_oauth_auto_join: bool = False
    """Request the ``guilds.join`` scope and add opted-in users to the first home guild."""

    discord_members_intent: bool = False
    """Enable the privileged GUILD_MEMBERS intent (only needed for member join/leave tracking)."""

    discord_component_embed_app_emoji: bool = True
    """Use Statuscord Application Emojis inside Component Embed link previews. Not documented by Discord;
    verified by the project owner on link buttons (2026-12-16). Disable if they show as :name: text."""

    discord_commands_enabled: bool = True
    """Handle Statuscord slash commands (``/presence``, ``/apikey`` ...) over the gateway."""

    profile_cache_ttl_seconds: int = 600

    icon_set_file: Path | None = None
    """Optional local JSON icon set overriding the default (Apache-2.0) platform icons, e.g. a private
    Discord-reference set. Such files must not be committed (see docs/assets-and-licensing.md)."""

    emoji_registry_path: Path | None = None
    """Application Emoji IDs for ``statuscord assets emoji``. Defaults to data_dir/emoji.json."""

    emoji_auto_sync: bool = True
    """Collector uploads missing platform icons and public Discord badge artwork. False: restore only."""

    # ------------------------------------------------------------------ rendering
    png_backend: PngBackend = PngBackend.NONE
    """PNG cards / Open Graph images: ``none``, ``chromium`` (Playwright) or ``takumi`` (native CLI)."""
    chromium_executable: str | None = None
    takumi_executable: str | None = None
    """Path or name of the ``takumi`` CLI (default: ``takumi`` on PATH)."""
    takumi_fonts: str = ""
    """Comma separated font files/directories for takumi, in fallback order (it never reads system
    fonts). Empty: the Debian/Ubuntu Noto fonts installed by fonts-noto-core/-cjk/-color-emoji."""
    render_cache_ttl_seconds: int = 30
    render_max_concurrency: int = 2

    asset_proxy_allowed_hosts: str = (
        "cdn.discordapp.com,media.discordapp.net,i.scdn.co,static-cdn.jtvnw.net,i.ytimg.com"
    )
    asset_max_bytes: int = 8 * 1024 * 1024

    # ------------------------------------------------------------------ security / limits
    trust_forwarded_headers: bool = False
    """Honour ``X-Forwarded-For`` / ``CF-Connecting-IP`` for rate limiting (only behind a trusted proxy)."""

    rate_limit_per_minute: int = 120
    render_rate_limit_per_minute: int = 30
    websocket_max_connections_per_ip: int = 20
    websocket_max_subscriptions: int = 512
    session_max_age_days: int = 30

    # ------------------------------------------------------------------ validators
    @field_validator("public_url", "api_url", "discord_api_base", "discord_cdn_base")
    @classmethod
    def _strip_trailing_slash(cls, value: str | None) -> str | None:
        return value.rstrip("/") if isinstance(value, str) else value

    # ------------------------------------------------------------------ derived
    @property
    def effective_api_url(self) -> str:
        return self.api_url or self.public_url

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite+aiosqlite:///{(self.data_dir / 'statuscord.sqlite3').as_posix()}"

    @property
    def effective_emoji_registry_path(self) -> Path:
        return self.emoji_registry_path or (self.data_dir / "emoji.json")

    @cached_property
    def home_guild_ids(self) -> list[int]:
        return [int(x) for x in _split_csv(self.discord_home_guild_ids)]

    @cached_property
    def allowed_asset_hosts(self) -> frozenset[str]:
        return frozenset(h.lower() for h in _split_csv(self.asset_proxy_allowed_hosts))

    @property
    def oauth_enabled(self) -> bool:
        return bool(self.discord_application_id and self.discord_client_secret)

    @property
    def collector_configured(self) -> bool:
        return self.discord_bot_token is not None and bool(self.discord_bot_token.get_secret_value())

    @property
    def auto_join_available(self) -> bool:
        return self.discord_oauth_auto_join and self.collector_configured and bool(self.home_guild_ids)

    @property
    def runs_api(self) -> bool:
        return self.role in (Role.ALL, Role.API)

    @property
    def runs_collector(self) -> bool:
        return self.role in (Role.ALL, Role.COLLECTOR)

    @property
    def is_production(self) -> bool:
        return self.env == Environment.PRODUCTION

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")

    def validate_for_runtime(self) -> list[str]:
        """Return a list of configuration problems that should stop a production start."""
        problems: list[str] = []
        if self.is_production:
            if len(self.secret_key.get_secret_value()) < 32:
                problems.append("STATUSCORD_SECRET_KEY must be at least 32 characters in production")
            if not self.public_url.startswith("https://"):
                problems.append("STATUSCORD_PUBLIC_URL must use https in production")
        if self.role == Role.API and not self.redis_url:
            problems.append("role=api needs STATUSCORD_REDIS_URL to receive presence from a collector")
        if self.role == Role.COLLECTOR and not self.redis_url:
            problems.append("role=collector needs STATUSCORD_REDIS_URL to publish presence")
        if self.runs_collector and not self.collector_configured and self.role == Role.COLLECTOR:
            problems.append("role=collector needs STATUSCORD_DISCORD_BOT_TOKEN")
        return problems


def load_settings(**overrides: object) -> Settings:
    return Settings(**overrides)  # type: ignore[arg-type]
