"""Shared helpers for core tests (importable thanks to ``pythonpath = ["tests"]``)."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from statuscord.config import Settings
from statuscord.runtime import Runtime

USER_ID = "94490510688792576"
OTHER_ID = "80351110224678912"


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "env": "test",
        "database_url": f"sqlite+aiosqlite:///{(tmp_path / 'test.sqlite3').as_posix()}",
        "data_dir": tmp_path,
        "secret_key": "test-secret-key-test-secret-key-0123456789",
        "public_url": "http://testserver",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


def discord_user(user_id: str = USER_ID, **extra: Any) -> dict[str, Any]:
    return {
        "id": user_id,
        "username": "phin",
        "discriminator": "0",
        "global_name": "Phineas",
        "avatar": "a_7484f82375f47a487f41650f36d30318",
        "banner": None,
        "accent_color": 3092790,
        "public_flags": (1 << 6) | (1 << 22),
        "avatar_decoration_data": {
            "asset": "a_d3da36040163ee0f9176dfe7ced45cdc",
            "sku_id": "1144058522808614923",
        },
        "primary_guild": {
            "identity_guild_id": "1234567890123456789",
            "identity_enabled": True,
            "tag": "SC",
            "badge": "601abb73b6c2f53272d23b8b78caf3f8",
        },
        "email": "private@example.com",
        "verified": True,
        "mfa_enabled": True,
        **extra,
    }


def gateway_presence(user_id: str = USER_ID, status: str = "online", **extra: Any) -> dict[str, Any]:
    return {
        "user": {"id": user_id},
        "guild_id": "1111111111111111111",
        "status": status,
        "client_status": {"desktop": status, "mobile": "idle"} if status != "offline" else {},
        "activities": [
            {
                "type": 4,
                "name": "Custom Status",
                "state": "building statuscord",
                "emoji": {"name": "🛠️"},
                "id": "custom",
                "created_at": 1765800000000,
            },
            {
                "type": 2,
                "name": "Spotify",
                "id": "spotify:1",
                "sync_id": "3kxfsdsCpFgN412fpnW85Y",
                "details": "Let Go",
                "state": "Ark Patrol; Veronika Redd",
                "flags": 48,
                "assets": {
                    "large_image": "spotify:ab67616d0000b27364840a7d2a7dfd8d9b08b7dc",
                    "large_text": "Let Go",
                },
                "timestamps": {"start": 1765800000000, "end": 1765800248000},
                "party": {"id": f"spotify:{user_id}"},
                "session_id": "abc",
                "created_at": 1765800000000,
            },
            {
                "type": 0,
                "name": "Visual Studio Code",
                "application_id": "383226320970055681",
                "details": "Editing presence.py",
                "state": "Workspace: statuscord",
                "id": "vscode",
                "assets": {
                    "large_image": "565944799468945408",
                    "large_text": "Python",
                    "small_image": "565945770067623946",
                    "small_text": "VS Code",
                },
                "timestamps": {"start": 1765790000000},
                "created_at": 1765790000000,
                "secrets": {"join": "must-never-leak"},
            },
        ],
        **extra,
    }


async def seed_user(
    rt: Runtime,
    user_id: str = USER_ID,
    *,
    public: bool = True,
    slug: str | None = "phin",
    presence: dict[str, Any] | None = None,
) -> None:
    from statuscord.discord.normalize import sanitize_user

    await rt.repo.upsert_login(user_id, sanitize_user(discord_user(user_id)), premium_type=2)
    if slug:
        await rt.repo.set_slug(user_id, slug)
    if public:
        await rt.set_publication(user_id, True)
    if presence is not None:
        await rt.collector.handle_presence(presence)


def login(client: TestClient, rt: Runtime, user_id: str = USER_ID) -> str:
    """Create a session for ``user_id``; returns the CSRF token."""
    from datetime import timedelta

    token, csrf = client.portal.call(rt.repo.create_session, user_id, timedelta(days=1))  # type: ignore[attr-defined]
    client.cookies.set("statuscord_session", token)
    return csrf


def call(client: TestClient, fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Run an async function on the TestClient's event loop (supports keyword arguments)."""
    return client.portal.call(partial(fn, *args, **kwargs))  # type: ignore[attr-defined]
