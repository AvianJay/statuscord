"""``statuscord assets emoji import``: record manually uploaded emoji IDs (offline)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from statuscord.assets.emoji import EmojiRegistry

ID_1 = "1312345678901234561"
ID_2 = "1312345678901234562"


def test_import_set(run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path) -> None:
    result = run_cli(
        "assets",
        "emoji",
        "import",
        "--set",
        f"desktop_online={ID_1}",
        "--set",
        f"status_streaming={ID_2}:animated",
    )
    assert result.code == 0, result.err
    assert fake_discord.requests == []  # import never talks to Discord
    reg = EmojiRegistry.load(registry_file, strict=True)
    assert reg.application_id == fake_discord.app_id
    entry = reg.get("desktop_online")
    assert entry is not None and entry.id == ID_1 and entry.source == "manual" and not entry.animated
    assert reg.markdown("status_streaming") == f"<a:status_streaming:{ID_2}>"
    assert f"<:desktop_online:{ID_1}>" in result.out


def test_import_replaces_and_warns_for_non_canonical(
    run_cli: Callable[..., Any], registry_file: Path
) -> None:
    assert run_cli("assets", "emoji", "import", "--set", f"desktop_online={ID_1}").code == 0
    result = run_cli(
        "assets",
        "emoji",
        "import",
        "--set",
        f"desktop_online={ID_2}:static",
        "--set",
        f"statuscord_logo={ID_1}",
    )
    assert result.code == 0, result.err
    assert f"replaced {ID_1}" in result.out
    assert "not a canonical Statuscord name" in result.out
    reg = EmojiRegistry.load(registry_file)
    assert reg.get("desktop_online").id == ID_2  # type: ignore[union-attr]
    assert "statuscord_logo" in reg


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (f"bad-name={ID_1}", "invalid emoji name"),
        (f"x={ID_1}", "invalid emoji name"),
        ("desktop_online=12345", "invalid emoji id"),
        ("desktop_online=abc", "invalid emoji id"),
        (f"desktop_online={ID_1}:maybe", "invalid animated flag"),
        ("desktop_online", "expected name=id"),
    ],
)
def test_import_set_validation(
    run_cli: Callable[..., Any], registry_file: Path, value: str, message: str
) -> None:
    result = run_cli("assets", "emoji", "import", "--set", f"mobile_online={ID_2}", "--set", value)
    assert result.code == 1
    assert message in result.err
    assert not registry_file.exists()  # all-or-nothing


def test_import_duplicate_names_rejected(run_cli: Callable[..., Any], registry_file: Path) -> None:
    result = run_cli("assets", "emoji", "import", "--set", f"web_idle={ID_1}", "--set", f"web_idle={ID_2}")
    assert result.code == 1 and "duplicate name" in result.err
    assert not registry_file.exists()


def test_import_requires_exactly_one_source(run_cli: Callable[..., Any], tmp_path: Path) -> None:
    assert run_cli("assets", "emoji", "import").code == 2
    f = tmp_path / "x.json"
    f.write_text("{}", encoding="utf-8")
    assert run_cli("assets", "emoji", "import", "--file", str(f), "--set", f"web_idle={ID_1}").code == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"desktop_online": ID_1, "vr_idle": {"id": int(ID_2), "animated": True}},
        {
            "version": 1,
            "application_id": None,
            "emojis": {"desktop_online": {"id": ID_1}, "vr_idle": {"id": ID_2, "animated": True}},
        },
        {
            "items": [
                {"name": "desktop_online", "id": ID_1},
                {"name": "vr_idle", "id": ID_2, "animated": True},
            ]
        },
        [
            {"name": "desktop_online", "id": ID_1, "animated": False},
            {"name": "vr_idle", "id": ID_2, "animated": True},
        ],
    ],
    ids=["mapping", "registry", "discord-items", "discord-list"],
)
def test_import_file_formats(
    run_cli: Callable[..., Any], tmp_path: Path, registry_file: Path, payload: Any
) -> None:
    source = tmp_path / "ids.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    result = run_cli("assets", "emoji", "import", "--file", str(source))
    assert result.code == 0, result.err
    reg = EmojiRegistry.load(registry_file, strict=True)
    assert reg.markdown("desktop_online") == f"<:desktop_online:{ID_1}>"
    assert reg.markdown("vr_idle") == f"<a:vr_idle:{ID_2}>"
    assert all(e.source == "manual" for e in reg.entries())


def test_import_file_errors(run_cli: Callable[..., Any], tmp_path: Path, registry_file: Path) -> None:
    missing = run_cli("assets", "emoji", "import", "--file", str(tmp_path / "missing.json"))
    assert missing.code == 1 and "file not found" in missing.err
    broken = tmp_path / "broken.json"
    broken.write_text("{nope", encoding="utf-8")
    assert run_cli("assets", "emoji", "import", "--file", str(broken)).code == 1
    invalid = tmp_path / "invalid.json"
    invalid.write_text(json.dumps({"desktop_online": "not-a-snowflake"}), encoding="utf-8")
    result = run_cli("assets", "emoji", "import", "--file", str(invalid))
    assert result.code == 1 and "invalid emoji id" in result.err
    assert not registry_file.exists()


def test_import_refuses_corrupt_or_foreign_registry(run_cli: Callable[..., Any], registry_file: Path) -> None:
    registry_file.parent.mkdir(parents=True, exist_ok=True)
    registry_file.write_text("[1, 2]", encoding="utf-8")
    result = run_cli("assets", "emoji", "import", "--set", f"web_idle={ID_1}")
    assert result.code == 1
    assert registry_file.read_text(encoding="utf-8") == "[1, 2]"

    EmojiRegistry(registry_file, application_id="1399999999999999999").save()
    result = run_cli("assets", "emoji", "import", "--set", f"web_idle={ID_1}")
    assert result.code == 1 and "belongs to application" in result.err


def test_import_works_without_discord_credentials(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], registry_file: Path
) -> None:
    settings = make_cli_settings(discord_bot_token=None, discord_application_id=None)
    result = run_cli("assets", "emoji", "import", "--set", f"web_idle={ID_1}", settings=settings)
    assert result.code == 0, result.err
    reg = EmojiRegistry.load(registry_file)
    assert reg.application_id is None and "web_idle" in reg
