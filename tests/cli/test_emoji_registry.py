"""EmojiRegistry: load/save, validation, markdown and component helpers."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pytest

from statuscord.assets.emoji import (
    EmojiRegistry,
    EmojiRegistryError,
    canonical_emoji_names,
    canonical_emoji_specs,
    is_snowflake,
    is_valid_emoji_name,
)
from statuscord.assets.icons import PLATFORM_ICONS

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "emoji.example.json"
ID_A = "1312345678901234567"
ID_B = "1312345678901234568"


def test_canonical_names_cover_every_platform_and_status() -> None:
    names = canonical_emoji_names()
    assert len(names) == len(set(names)) == len(PLATFORM_ICONS) * 4 + 5
    for platform in ("desktop", "mobile", "web", "embedded", "vr"):
        for status in ("online", "idle", "dnd", "offline"):
            assert f"{platform}_{status}" in names
    for status in ("online", "idle", "dnd", "offline", "streaming"):
        assert f"status_{status}" in names
    assert all(is_valid_emoji_name(n) for n in names)
    assert all(spec.svg(32).startswith("<svg") for spec in canonical_emoji_specs())


@pytest.mark.parametrize("name", ["ab", "desktop_online", "A" * 32, "x_1"])
def test_valid_names(name: str) -> None:
    assert is_valid_emoji_name(name)


@pytest.mark.parametrize("name", ["a", "A" * 33, "bad-name", "with space", "emoji\n", "", "ünicode"])
def test_invalid_names(name: str) -> None:
    assert not is_valid_emoji_name(name)


@pytest.mark.parametrize("value", [ID_A, int(ID_A), "41771983429993937", str(2**64 - 1)])
def test_valid_snowflakes(value: object) -> None:
    assert is_snowflake(value)


@pytest.mark.parametrize("value", ["", "123", "abc", str(2**64), ID_A + "\n", None, True, " " + ID_A])
def test_invalid_snowflakes(value: object) -> None:
    assert not is_snowflake(value)


def test_set_get_markdown_component(tmp_path: Path) -> None:
    reg = EmojiRegistry(tmp_path / "emoji.json")
    entry = reg.set("desktop_online", ID_A, animated=False, source="synced", sha256="a" * 64)
    reg.set("status_streaming", int(ID_B), animated=True)

    assert reg.get("desktop_online") == entry
    assert entry.updated_at and entry.source == "synced"
    assert reg.markdown("desktop_online") == f"<:desktop_online:{ID_A}>"
    assert reg.markdown("status_streaming") == f"<a:status_streaming:{ID_B}>"
    assert reg.markdown("mobile_idle") == ""
    assert reg.markdown("mobile_idle", fallback="📱") == "📱"
    assert reg.component_emoji("desktop_online") == {"id": ID_A, "name": "desktop_online", "animated": False}
    assert reg.component_emoji("status_streaming") == {
        "id": ID_B,
        "name": "status_streaming",
        "animated": True,
    }
    assert reg.component_emoji("missing_one") is None
    assert reg.platform_status("desktop", "online") == f"<:desktop_online:{ID_A}>"
    assert reg.platform_status("web", "dnd", fallback="(web)") == "(web)"
    assert reg.status("streaming") == f"<a:status_streaming:{ID_B}>"
    assert "desktop_online" in reg and len(reg) == 2


@pytest.mark.parametrize(
    ("name", "emoji_id", "source"),
    [
        ("x", ID_A, "manual"),
        ("bad-name", ID_A, "manual"),
        ("ok_name", "12345", "manual"),
        ("ok_name", "not-a-number", "manual"),
        ("ok_name", ID_A, "uploaded"),
    ],
)
def test_set_validates(tmp_path: Path, name: str, emoji_id: str, source: str) -> None:
    reg = EmojiRegistry(tmp_path / "emoji.json")
    with pytest.raises(EmojiRegistryError):
        reg.set(name, emoji_id, source=source)
    assert len(reg) == 0


def test_save_load_roundtrip_is_atomic(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "emoji.json"
    reg = EmojiRegistry(path, application_id="1300000000000000001")
    reg.set("desktop_online", ID_A, source="synced", sha256="b" * 64)
    reg.set("vr_idle", ID_B)
    assert reg.save() == path
    assert sorted(os.listdir(path.parent)) == ["emoji.json"]  # no temp files left behind

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["application_id"] == "1300000000000000001"
    assert raw["emojis"]["desktop_online"]["id"] == ID_A
    assert raw["emojis"]["desktop_online"]["sha256"] == "b" * 64
    assert raw["emojis"]["vr_idle"]["source"] == "manual"
    assert "sha256" not in raw["emojis"]["vr_idle"]

    loaded = EmojiRegistry.load(path)
    assert loaded.warnings == []
    assert loaded.application_id == "1300000000000000001"
    assert loaded.get("desktop_online") == reg.get("desktop_online")
    assert loaded.markdown("vr_idle") == f"<:vr_idle:{ID_B}>"


def test_missing_file_is_empty(tmp_path: Path) -> None:
    reg = EmojiRegistry.load(tmp_path / "nope.json")
    assert len(reg) == 0 and reg.warnings == []
    assert reg.markdown("desktop_online", "fallback") == "fallback"


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        '{"version": 2, "emojis": {}}',
        '{"emojis": []}',
        '{"application_id": "nope", "emojis": {}}',
        "",
    ],
)
def test_corrupt_file_never_raises(tmp_path: Path, caplog: pytest.LogCaptureFixture, content: str) -> None:
    path = tmp_path / "emoji.json"
    path.write_text(content, encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="statuscord.assets.emoji"):
        reg = EmojiRegistry.load(path)
    assert len(reg) == 0
    assert reg.warnings
    assert any("emoji registry" in r.getMessage() for r in caplog.records)
    with pytest.raises(EmojiRegistryError):
        EmojiRegistry.load(path, strict=True)


def test_invalid_entries_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "emoji.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "emojis": {
                    "desktop_online": {"id": ID_A},
                    "mobile_online": {"id": int(ID_B), "animated": True},
                    "bad-name": {"id": ID_A},
                    "web_online": {"id": "123"},
                    "vr_online": "not-an-object",
                    "embedded_online": {"id": ID_A, "source": "stolen"},
                },
            }
        ),
        encoding="utf-8",
    )
    reg = EmojiRegistry.load(path)
    assert reg.names() == ["desktop_online", "mobile_online"]
    assert reg.markdown("mobile_online") == f"<a:mobile_online:{ID_B}>"
    assert len(reg.warnings) == 4


def test_reload_if_changed(tmp_path: Path) -> None:
    path = tmp_path / "emoji.json"
    reg = EmojiRegistry.load(path)
    assert reg.reload_if_changed() is False
    writer = EmojiRegistry(path)
    writer.set("desktop_online", ID_A)
    writer.save()
    assert reg.reload_if_changed() is True
    assert reg.markdown("desktop_online") == f"<:desktop_online:{ID_A}>"
    assert reg.reload_if_changed() is False


def test_from_settings_uses_effective_path(cli_settings, registry_file: Path) -> None:  # type: ignore[no-untyped-def]
    reg = EmojiRegistry(registry_file)
    reg.set("status_online", ID_A)
    reg.save()
    assert EmojiRegistry.from_settings(cli_settings).markdown("status_online") == f"<:status_online:{ID_A}>"


def test_example_registry_is_valid() -> None:
    reg = EmojiRegistry.load(EXAMPLE, strict=True)
    assert reg.warnings == []
    assert set(reg.names()) == set(canonical_emoji_names())
    assert "EXAMPLE" in json.loads(EXAMPLE.read_text(encoding="utf-8"))["_comment"]
