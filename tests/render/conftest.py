"""Fixtures for rendering tests: snapshots built directly from the models, an offline image fetcher."""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from statuscord.app import create_app
from statuscord.config import Settings
from statuscord.models import (
    Activity,
    ActivityImage,
    ActivityParty,
    ActivityTimestamps,
    AvatarDecoration,
    Badge,
    BadgeSource,
    CustomStatus,
    Emoji,
    ImageRef,
    Nameplate,
    Presence,
    PrimaryGuild,
    Profile,
    ProfileLink,
    SpotifyTrack,
    Status,
    UserSnapshot,
)
from statuscord.runtime import Runtime
from statuscord.security.fetch import SafeImageFetcher
from statuscord.services.collectibles import CollectibleResolver

USER_ID = "94490510688792576"
NOW_MS = 1765800100000
CDN = "https://cdn.discordapp.com"
# 1x1 transparent PNG served for every image URL by the offline fetcher.
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def _badges() -> list[Badge]:
    icon = f"{CDN}/badge-icons/"
    return [
        Badge(
            id="hypesquad_house_1",
            name="HypeSquad Bravery",
            icon_url=icon + "8a88d63823d8a71cd5e390baa45efa02.png",
            source=BadgeSource.DISCORD_PUBLIC_FLAGS,
            verified=True,
        ),
        Badge(
            id="active_developer",
            name="Active Developer",
            icon_url=icon + "6bdc42827a38498929a4920da12695d9.png",
            source=BadgeSource.DISCORD_PUBLIC_FLAGS,
            verified=True,
        ),
        Badge(
            id="premium",
            name="Nitro",
            icon_url=icon + "2ba85e8026a8614b640c2837bcdfe21b.png",
            source=BadgeSource.DISCORD_OAUTH,
            verified=True,
        ),
        Badge(
            id="account_age",
            name="Account age: 5 years",
            icon_url=None,
            source=BadgeSource.DERIVED,
            verified=False,
        ),
        Badge(
            id="quest_completed",
            name="Completed a Quest",
            icon_url=icon + "7d9ae358c8c5e118768335dbe68b4fb8.png",
            source=BadgeSource.USER_DECLARED,
            verified=False,
        ),
    ]


def make_profile(**overrides: Any) -> Profile:
    data: dict[str, Any] = {
        "id": USER_ID,
        "username": "wumpus",
        "global_name": "Wumpus",
        "display_name": "Wumpus",
        "created_at": datetime(2015, 8, 20, tzinfo=UTC),
        "avatar": ImageRef(url=f"{CDN}/embed/avatars/0.png", static_url=f"{CDN}/embed/avatars/0.png"),
        "banner": None,
        "accent_color": 0x5865F2,
        "badges": _badges(),
        "bio": "Building **Statuscord** — *your presence*, everywhere. <:wave:123456789012345678>\nhttps://example.com",
        "pronouns": "they/them",
        "links": [ProfileLink(label="Website", url="https://example.com")],
        "primary_guild": PrimaryGuild(
            guild_id="1234567890123456789",
            tag="SC",
            badge="abc",
            badge_url=f"{CDN}/clan-badges/1234567890123456789/abc.png?size=32",
        ),
    }
    data.update(overrides)
    return Profile(**data)


def make_presence(**overrides: Any) -> Presence:
    game = Activity(
        type=0,
        name="Visual Studio Code",
        application_id="383226320970055681",
        details="Editing engine.py",
        state="Workspace: statuscord",
        timestamps=ActivityTimestamps(start=NOW_MS - 3_723_000),
        large_image=ActivityImage(
            key="1", url=f"{CDN}/app-assets/383226320970055681/565944799468945408.png", text="Python"
        ),
        small_image=ActivityImage(
            key="2", url=f"{CDN}/app-assets/383226320970055681/565945770067623946.png", text="VS Code"
        ),
        party=ActivityParty(current=1, max=4),
        buttons=["View repository"],
    )
    spotify_activity = Activity(
        type=2,
        name="Spotify",
        sync_id="3kxfsdsCpFgN412fpnW85Y",
        details="Let Go",
        state="Ark Patrol; Veronika Redd",
    )
    custom = Activity(type=4, name="Custom Status", state="building statuscord", emoji=Emoji(name="🛠️"))
    data: dict[str, Any] = {
        "status": Status.ONLINE,
        "platforms": {"desktop": Status.ONLINE, "mobile": Status.IDLE},
        "activities": [custom, spotify_activity, game],
        "custom_status": CustomStatus(text="building statuscord", emoji=Emoji(name="🛠️")),
        "spotify": SpotifyTrack(
            track_id="3kxfsdsCpFgN412fpnW85Y",
            song="Let Go",
            artist="Ark Patrol; Veronika Redd",
            artists=["Ark Patrol", "Veronika Redd"],
            album="Let Go",
            album_art_url="https://i.scdn.co/image/ab67616d0000b27364840a7d2a7dfd8d9b08b7dc",
            timestamps=ActivityTimestamps(start=NOW_MS - 83_000, end=NOW_MS + 165_000),
        ),
    }
    data.update(overrides)
    return Presence(**data)


def make_snapshot(
    *,
    profile: dict[str, Any] | None = None,
    presence: dict[str, Any] | None = None,
    slug: str | None = "wumpus",
    presence_known: bool = True,
) -> UserSnapshot:
    return UserSnapshot(
        user_id=USER_ID,
        profile=make_profile(**(profile or {})),
        presence=make_presence(**(presence or {})),
        slug=slug,
        presence_known=presence_known,
    )


def decorated_profile() -> dict[str, Any]:
    """Avatar decoration + nameplate + banner + theme colours."""
    return {
        "avatar_decoration": AvatarDecoration(
            asset="a_d3da36040163ee0f9176dfe7ced45cdc",
            url=f"{CDN}/avatar-decoration-presets/a_d3da36040163ee0f9176dfe7ced45cdc.png?size=160",
        ),
        "nameplate": Nameplate(
            asset="nameplates/nameplates/cat_beans/",
            palette="violet",
            static_url=f"{CDN}/assets/collectibles/nameplates/nameplates/cat_beans/static.png",
            animated_url=f"{CDN}/assets/collectibles/nameplates/nameplates/cat_beans/img.png",
        ),
        "banner": ImageRef(
            url=f"{CDN}/banners/{USER_ID}/abc.png?size=600",
            static_url=f"{CDN}/banners/{USER_ID}/abc.png?size=600",
        ),
        "theme_colors": [0x5865F2, 0xEB459E],
    }


@pytest.fixture
def snapshot_factory() -> Callable[..., UserSnapshot]:
    return make_snapshot


def offline_fetcher() -> SafeImageFetcher:
    """Fetcher that never touches the network: every allowed image is a 1x1 PNG."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=PNG_1X1, headers={"content-type": "image/png"})

    return SafeImageFetcher(
        frozenset(
            {"cdn.discordapp.com", "media.discordapp.net", "i.scdn.co", "i.ytimg.com", "static-cdn.jtvnw.net"}
        ),
        transport=httpx.MockTransport(handler),
        check_dns=False,
    )


def render_settings(tmp_path: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "env": "test",
        "database_url": f"sqlite+aiosqlite:///{(tmp_path / 'render.sqlite3').as_posix()}",
        "data_dir": tmp_path,
        "secret_key": "render-test-secret-key-0123456789abcdef",
        "public_url": "http://testserver",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


def _client(tmp_path: Path, **overrides: Any) -> Iterator[tuple[TestClient, Runtime]]:
    rt = Runtime.build(render_settings(tmp_path, **overrides))
    rt.snapshots.collectibles = CollectibleResolver(
        rt.repo, transport=httpx.MockTransport(lambda request: httpx.Response(404))
    )
    app = create_app(runtime=rt)
    rt.renderer.fetcher = offline_fetcher()
    with TestClient(app) as client:
        yield client, rt


@pytest.fixture
def render_client(tmp_path: Path) -> Iterator[tuple[TestClient, Runtime]]:
    yield from _client(tmp_path)


@pytest.fixture
def png_client(tmp_path: Path) -> Iterator[tuple[TestClient, Runtime]]:
    yield from _client(tmp_path, png_backend="chromium")


@pytest.fixture
def engine(render_client: tuple[TestClient, Runtime]) -> Any:
    return render_client[1].renderer
