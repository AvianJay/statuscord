"""Small helpers shared by CLI commands."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import httpx

from ..assets.emoji import EmojiRegistry, EmojiRegistryError, is_snowflake
from ..config import Settings
from ..discord.rest import DiscordRest


class CliError(Exception):
    """A user-facing error: printed as ``error: <message>`` and exit status 1."""


def out(*parts: Any) -> None:
    print(*parts, file=sys.stdout)


def err(*parts: Any) -> None:
    print(*parts, file=sys.stderr)


def setup_cli_logging() -> None:
    """Warnings to stderr for non-server commands (no-op if logging is already configured)."""
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr
    )


def secret_value(secret: Any) -> str:
    if secret is None:
        return ""
    getter = getattr(secret, "get_secret_value", None)
    return str(getter() if getter else secret)


def discord_credentials(settings: Settings) -> tuple[str, str]:
    """Return (bot_token, application_id) or raise a clear :class:`CliError`. Never echoes the token."""
    problems: list[str] = []
    token = secret_value(settings.discord_bot_token).strip()
    app_id = (settings.discord_application_id or "").strip()
    if not token:
        problems.append("STATUSCORD_DISCORD_BOT_TOKEN is not set")
    if not app_id:
        problems.append("STATUSCORD_DISCORD_APPLICATION_ID is not set")
    elif not is_snowflake(app_id):
        problems.append("STATUSCORD_DISCORD_APPLICATION_ID is not a valid Discord snowflake")
    if problems:
        raise CliError(
            "this command talks to the Discord API and needs the bot credentials: "
            + "; ".join(problems)
            + " (set them in the environment or in .env)"
        )
    return token, app_id


def make_rest(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> DiscordRest:
    token, app_id = discord_credentials(settings)
    return DiscordRest(
        api_base=settings.discord_api_base, bot_token=token, application_id=app_id, transport=transport
    )


def registry_path(settings: Settings, override: str | Path | None) -> Path:
    return Path(override) if override else settings.effective_emoji_registry_path


def load_registry_strict(path: Path) -> EmojiRegistry:
    """Load for modification: a corrupt file is an error instead of silently becoming empty."""
    try:
        return EmojiRegistry.load(path, strict=True)
    except EmojiRegistryError as exc:
        raise CliError(f"{exc} (fix or move the file; it was not modified)") from exc


def ensure_writable_registry(registry: EmojiRegistry) -> None:
    """Refuse to rewrite a registry that had invalid entries (saving would drop them)."""
    if registry.warnings:
        details = "; ".join(registry.warnings)
        raise CliError(
            f"refusing to modify {registry.path}: it contains invalid entries ({details}). "
            "Fix them by hand first."
        )


def check_registry_application(registry: EmojiRegistry, application_id: str | None) -> None:
    """Emoji IDs only work for the application that owns them; never mix registries."""
    if application_id and registry.application_id and registry.application_id != application_id:
        raise CliError(
            f"registry {registry.path} belongs to application {registry.application_id}, but "
            f"STATUSCORD_DISCORD_APPLICATION_ID is {application_id}. Use --registry to choose another file."
        )


def human_bytes(size: int) -> str:
    return f"{size} B" if size < 1024 else f"{size / 1024:.1f} KiB"
