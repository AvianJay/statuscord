"""Fixtures for CLI / emoji registry tests. Everything is offline: Discord is an httpx.MockTransport."""

from __future__ import annotations

import base64
import json
import struct
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

import httpx
import pytest

from statuscord.cli.main import main
from statuscord.config import Settings

CLI_APP_ID = "1300000000000000001"
CLI_BOT_TOKEN = "MTMwMDAwMDAwMDAwMDAwMDAwMQ.test-bot-token.SHOULD-NEVER-BE-PRINTED"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class CliResult(NamedTuple):
    code: int
    out: str
    err: str


class FakeDiscord:
    """Minimal Application Emoji API: GET/POST /applications/{id}/emojis. Logs every request."""

    def __init__(self, app_id: str = CLI_APP_ID, token: str = CLI_BOT_TOKEN) -> None:
        self.app_id = app_id
        self.token = token
        self.emojis: list[dict[str, Any]] = []
        self.requests: list[httpx.Request] = []
        self.uploads: list[dict[str, Any]] = []
        self.fail_post_number: int | None = None  # 1-based POST that fails with HTTP 500
        self.rate_limit_post_number: int | None = None  # 1-based POST answered with 429 once
        self._next_id = 1400000000000000000

    @property
    def emojis_path(self) -> str:
        return f"/api/v10/applications/{self.app_id}/emojis"

    def add_existing(self, name: str, emoji_id: str, *, animated: bool = False) -> dict[str, Any]:
        emoji = {
            "id": emoji_id,
            "name": name,
            "animated": animated,
            "roles": [],
            "require_colons": True,
            "managed": False,
            "available": True,
            "user": {"id": "1", "username": "owner"},
        }
        self.emojis.append(emoji)
        return emoji

    def methods(self) -> list[str]:
        return [r.method for r in self.requests]

    def posts(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == "POST"]

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.headers.get("Authorization") != f"Bot {self.token}":
            return httpx.Response(401, json={"code": 0, "message": "401: Unauthorized"})
        if request.url.path != self.emojis_path:
            return httpx.Response(404, json={"code": 0, "message": "404: Not Found"})
        if request.method == "GET":
            return httpx.Response(200, json={"items": list(self.emojis)})
        if request.method != "POST":
            return httpx.Response(405, json={"code": 0, "message": "405: Method Not Allowed"})

        number = len(self.posts())
        if self.rate_limit_post_number == number:
            self.rate_limit_post_number = None
            return httpx.Response(
                429, json={"message": "You are being rate limited.", "retry_after": 0.0, "global": False}
            )
        if self.fail_post_number == number:
            return httpx.Response(500, json={"code": 0, "message": "500: Internal Server Error"})

        body = json.loads(request.content)
        name, image = body["name"], body["image"]
        if any(e["name"] == name for e in self.emojis):  # the CLI must never get here
            return httpx.Response(400, json={"code": 50035, "message": "duplicate name"})
        prefix = "data:image/png;base64,"
        assert image.startswith(prefix)
        png = base64.b64decode(image[len(prefix) :])
        self._next_id += 1
        emoji = self.add_existing(name, str(self._next_id))
        self.uploads.append({"name": name, "png": png})
        return httpx.Response(201, json=emoji)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == PNG_MAGIC, "not a PNG"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


@pytest.fixture
def cli_token() -> str:
    return CLI_BOT_TOKEN


@pytest.fixture
def make_cli_settings(tmp_path: Path) -> Callable[..., Settings]:
    def make(**overrides: Any) -> Settings:
        base: dict[str, Any] = {
            "env": "test",
            "data_dir": tmp_path / "data",
            "discord_application_id": CLI_APP_ID,
            "discord_bot_token": CLI_BOT_TOKEN,
        }
        base.update(overrides)
        return Settings(_env_file=None, **base)  # type: ignore[call-arg]

    return make


@pytest.fixture
def cli_settings(make_cli_settings: Callable[..., Settings]) -> Settings:
    return make_cli_settings()


@pytest.fixture
def registry_file(cli_settings: Settings) -> Path:
    return cli_settings.effective_emoji_registry_path


@pytest.fixture
def fake_discord() -> Iterator[FakeDiscord]:
    fake = FakeDiscord()
    yield fake
    # Global safety net: the CLI must never modify or delete anything on Discord.
    assert set(fake.methods()) <= {"GET", "POST"}, fake.methods()


@pytest.fixture
def run_cli(
    capsys: pytest.CaptureFixture[str], cli_settings: Settings, fake_discord: FakeDiscord
) -> Callable[..., CliResult]:
    def run(*argv: str, settings: Settings | None = None) -> CliResult:
        code = main(list(argv), settings=settings or cli_settings, transport=fake_discord.transport)
        captured = capsys.readouterr()
        return CliResult(code, captured.out, captured.err)

    return run


@pytest.fixture
def read_png_size() -> Callable[[bytes], tuple[int, int]]:
    return png_size
