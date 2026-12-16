"""``statuscord assets emoji restore``: rebuild the registry from existing application emojis by name."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from statuscord.assets.brands import brand_emoji_names
from statuscord.assets.emoji import EmojiRegistry

EXISTING = {
    "desktop_online": "1311111111111111111",
    "brand_github": "1311111111111111112",
    "brand_discord": "1311111111111111113",
    "brand_xbox": "1311111111111111114",  # no licensed source; uploaded by hand later
    "badge_custom": "1311111111111111115",
}


def _seed(fake_discord: Any) -> None:
    for name, emoji_id in EXISTING.items():
        fake_discord.add_existing(name, emoji_id)
    fake_discord.add_existing("party_parrot", "1311111111111111116", animated=True)


def test_brand_names_include_unavailable_brands_and_discord() -> None:
    names = brand_emoji_names()
    assert {"brand_discord", "brand_xbox", "brand_skype", "brand_amazon_music", "brand_github"} <= set(names)
    assert len(names) == len(set(names))


def test_restore_rebuilds_registry_without_uploading(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path, cli_token: str
) -> None:
    _seed(fake_discord)

    dry = run_cli("assets", "emoji", "restore")
    assert dry.code == 0, dry.err
    assert fake_discord.methods() == ["GET"]
    assert not registry_file.exists()
    assert "record  brand_github" in dry.out and "record  brand_xbox" in dry.out
    assert "party_parrot" in dry.out and "Ignored application emojis" in dry.out
    assert "5 record" in dry.out and "Dry run" in dry.out

    result = run_cli("assets", "emoji", "restore", "--apply")
    assert result.code == 0, result.err
    assert fake_discord.posts() == []
    registry = EmojiRegistry.load(registry_file, strict=True)
    assert registry.application_id == fake_discord.app_id
    assert {e.name: e.id for e in registry.entries()} == EXISTING
    assert {e.source for e in registry.entries()} == {"synced"}
    assert cli_token not in dry.out + dry.err + result.out + result.err

    # Idempotent, and a later sync treats the restored names as present (no duplicate upload).
    fake_discord.requests.clear()
    again = run_cli("assets", "emoji", "restore", "--apply")
    assert again.code == 0 and "5 ok" in again.out
    sync = run_cli("assets", "emoji", "sync", "--names", "desktop_online", "--apply")
    assert sync.code == 0, sync.err
    assert fake_discord.posts() == []
    assert fake_discord.methods() == ["GET", "GET"]


def test_restore_keeps_manual_ids_and_updates_outdated_synced_ids(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    _seed(fake_discord)
    registry = EmojiRegistry(registry_file, application_id=fake_discord.app_id)
    registry.set("brand_discord", "1399999999999999999", source="manual")
    registry.set("brand_github", "1399999999999999998", source="synced")
    registry.save()

    result = run_cli("assets", "emoji", "restore", "--apply")
    assert result.code == 0, result.err
    assert "keep    brand_discord" in result.out and "update  brand_github" in result.out
    registry = EmojiRegistry.load(registry_file, strict=True)
    assert registry.get("brand_discord").id == "1399999999999999999"  # type: ignore[union-attr]
    assert registry.get("brand_github").id == EXISTING["brand_github"]  # type: ignore[union-attr]
    assert fake_discord.posts() == []


def test_restore_refuses_registry_of_another_application(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    _seed(fake_discord)
    EmojiRegistry(registry_file, application_id="1999999999999999999").save()
    before = registry_file.read_text(encoding="utf-8")
    result = run_cli("assets", "emoji", "restore", "--apply")
    assert result.code != 0
    assert registry_file.read_text(encoding="utf-8") == before
    assert fake_discord.requests == []
