"""``statuscord assets emoji list|sync`` against a fake Discord API (httpx.MockTransport)."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from statuscord.assets.emoji import EmojiRegistry, canonical_emoji_names
from statuscord.cli import emoji_cmd

ALL = canonical_emoji_names()
EXISTING_ID = "1311111111111111111"
OTHER_ID = "1322222222222222222"


def _registry(path: Path) -> EmojiRegistry:
    reg = EmojiRegistry.load(path, strict=True)
    assert reg.warnings == []
    return reg


def test_dry_run_makes_no_post(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path, cli_token: str
) -> None:
    fake_discord.add_existing("desktop_online", EXISTING_ID)
    result = run_cli("assets", "emoji", "sync")
    assert result.code == 0, result.err
    assert fake_discord.methods() == ["GET"]
    assert not registry_file.exists()
    assert "Dry run" in result.out
    assert "record  desktop_online" in result.out
    assert "upload  mobile_online" in result.out
    assert f"{len(ALL) - 1} upload, 1 record" in result.out
    assert cli_token not in result.out + result.err


def test_apply_uploads_only_missing_and_records_ids(
    run_cli: Callable[..., Any],
    fake_discord: Any,
    registry_file: Path,
    read_png_size: Callable[[bytes], tuple[int, int]],
    cli_token: str,
) -> None:
    fake_discord.add_existing("desktop_online", EXISTING_ID)
    fake_discord.add_existing("not_ours", OTHER_ID)
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 0, result.err

    uploaded = [u["name"] for u in fake_discord.uploads]
    assert sorted(uploaded) == sorted(n for n in ALL if n != "desktop_online")
    assert len(uploaded) == len(set(uploaded))  # never duplicated
    for upload in fake_discord.uploads:
        assert read_png_size(upload["png"]) == (128, 128)
        assert len(upload["png"]) < 256 * 1024

    reg = _registry(registry_file)
    assert reg.application_id == fake_discord.app_id
    assert set(reg.names()) == set(ALL)  # unknown app emoji "not_ours" is not imported
    existing = reg.get("desktop_online")
    assert existing is not None and existing.id == EXISTING_ID and existing.source == "synced"
    assert existing.sha256 is None  # content was not uploaded by us
    by_name = {e["name"]: e["id"] for e in fake_discord.emojis}
    for name in ALL:
        entry = reg.get(name)
        assert entry is not None and entry.id == by_name[name]
        if name != "desktop_online":
            assert entry.sha256 and len(entry.sha256) == 64
    assert cli_token not in result.out + result.err

    # Second run: everything exists -> no uploads at all, registry unchanged.
    before = registry_file.read_text(encoding="utf-8")
    fake_discord.requests.clear()
    again = run_cli("assets", "emoji", "sync", "--apply")
    assert again.code == 0, again.err
    assert fake_discord.methods() == ["GET"]
    assert f"{len(ALL)} ok" in again.out
    assert json.loads(registry_file.read_text(encoding="utf-8")) == json.loads(before)


def test_existing_names_are_never_reuploaded(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    for i, name in enumerate(ALL):
        fake_discord.add_existing(name, str(1350000000000000000 + i), animated=(name == "vr_dnd"))
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 0, result.err
    assert fake_discord.posts() == []
    assert "vr_dnd: existing emoji is animated" in result.out
    reg = _registry(registry_file)
    assert reg.markdown("vr_dnd").startswith("<a:vr_dnd:")
    assert len(reg) == len(ALL)


def test_names_filter(run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path) -> None:
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "status_online, web_idle")
    assert result.code == 0, result.err
    assert sorted(u["name"] for u in fake_discord.uploads) == ["status_online", "web_idle"]
    assert _registry(registry_file).names() == ["status_online", "web_idle"]

    bad = run_cli("assets", "emoji", "sync", "--names", "desktop_online,nope")
    assert bad.code == 1 and "unknown emoji name(s): nope" in bad.err


def test_partial_failure_saves_successes(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    fake_discord.fail_post_number = 3
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 1
    assert "failed" in result.err
    assert len(fake_discord.posts()) == 3  # stopped at the first failure
    reg = _registry(registry_file)
    assert len(reg) == 2
    assert {e.id for e in reg.entries()} == {e["id"] for e in fake_discord.emojis}

    # Re-running continues where it stopped without duplicating anything.
    fake_discord.fail_post_number = None
    fake_discord.requests.clear()
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 0, result.err
    assert len(fake_discord.posts()) == len(ALL) - 2
    names = [e["name"] for e in fake_discord.emojis]
    assert sorted(names) == sorted(ALL)
    assert len(_registry(registry_file)) == len(ALL)


def test_rate_limited_upload_is_retried(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    fake_discord.rate_limit_post_number = 1
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "status_dnd,status_idle")
    assert result.code == 0, result.err
    assert len(fake_discord.posts()) == 3
    assert [u["name"] for u in fake_discord.uploads] == ["status_idle", "status_dnd"]  # canonical order
    assert len(_registry(registry_file)) == 2


def test_manual_entry_is_kept_and_not_uploaded(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    reg = EmojiRegistry(registry_file)
    reg.set("desktop_online", OTHER_ID, source="manual")
    reg.save()
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "desktop_online,desktop_idle")
    assert result.code == 0, result.err
    assert [u["name"] for u in fake_discord.uploads] == ["desktop_idle"]
    entry = _registry(registry_file).get("desktop_online")
    assert entry is not None and entry.id == OTHER_ID and entry.source == "manual"
    assert "keep    desktop_online" in result.out


def test_outdated_synced_id_is_updated_without_upload(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    fake_discord.add_existing("web_online", EXISTING_ID)
    reg = EmojiRegistry(registry_file)
    reg.set("web_online", OTHER_ID, source="synced", sha256="c" * 64)
    reg.save()
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "web_online")
    assert result.code == 0, result.err
    assert fake_discord.posts() == []
    entry = _registry(registry_file).get("web_online")
    assert entry is not None and entry.id == EXISTING_ID


def test_stale_synced_id_is_reuploaded(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    reg = EmojiRegistry(registry_file)
    reg.set("web_online", OTHER_ID, source="synced", sha256="c" * 64)
    reg.save()
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "web_online")
    assert result.code == 0, result.err
    assert [u["name"] for u in fake_discord.uploads] == ["web_online"]
    entry = _registry(registry_file).get("web_online")
    assert entry is not None and entry.id == fake_discord.emojis[0]["id"] != OTHER_ID


def test_changed_artwork_is_reported_not_modified(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    fake_discord.add_existing("mobile_dnd", EXISTING_ID)
    reg = EmojiRegistry(registry_file)
    reg.set("mobile_dnd", EXISTING_ID, source="synced", sha256="d" * 64)
    reg.save()
    result = run_cli("assets", "emoji", "sync", "--apply", "--names", "mobile_dnd")
    assert result.code == 0, result.err
    assert fake_discord.posts() == []
    assert "mobile_dnd: uploaded artwork differs from the current render" in result.out
    entry = _registry(registry_file).get("mobile_dnd")
    assert entry is not None and entry.sha256 == "d" * 64


def test_missing_credentials(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], fake_discord: Any
) -> None:
    result = run_cli("assets", "emoji", "sync", settings=make_cli_settings(discord_bot_token=None))
    assert result.code == 1
    assert "STATUSCORD_DISCORD_BOT_TOKEN is not set" in result.err
    result = run_cli("assets", "emoji", "list", settings=make_cli_settings(discord_application_id=None))
    assert result.code == 1
    assert "STATUSCORD_DISCORD_APPLICATION_ID is not set" in result.err
    assert fake_discord.requests == []


def test_registry_of_another_application_is_refused(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    EmojiRegistry(registry_file, application_id="1399999999999999999").save()
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 1
    assert "belongs to application 1399999999999999999" in result.err
    assert fake_discord.requests == []


def test_corrupt_registry_is_not_overwritten(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    registry_file.parent.mkdir(parents=True, exist_ok=True)
    registry_file.write_text("{broken", encoding="utf-8")
    result = run_cli("assets", "emoji", "sync", "--apply")
    assert result.code == 1
    assert "not a valid emoji registry" in result.err
    assert registry_file.read_text(encoding="utf-8") == "{broken"
    assert fake_discord.posts() == []


def test_custom_registry_path(
    tmp_path: Path, run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path
) -> None:
    custom = tmp_path / "elsewhere" / "emoji.json"
    result = run_cli(
        "assets", "emoji", "sync", "--apply", "--names", "status_online", "--registry", str(custom)
    )
    assert result.code == 0, result.err
    assert _registry(custom).names() == ["status_online"]
    assert not registry_file.exists()


def test_unauthorized_token_is_reported(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], fake_discord: Any
) -> None:
    result = run_cli("assets", "emoji", "list", settings=make_cli_settings(discord_bot_token="wrong-token"))
    assert result.code == 1
    assert "HTTP 401" in result.err
    assert "wrong-token" not in result.out + result.err


def test_list_compares_app_registry_and_expected(
    run_cli: Callable[..., Any], fake_discord: Any, registry_file: Path, cli_token: str
) -> None:
    fake_discord.add_existing("desktop_online", "1311111111111111111")
    fake_discord.add_existing("mobile_online", "1311111111111111112")
    fake_discord.add_existing("web_online", "1311111111111111113")
    fake_discord.add_existing("party_parrot", "1311111111111111114", animated=True)
    reg = EmojiRegistry(registry_file)
    reg.set("desktop_online", "1311111111111111111", source="synced")
    reg.set("web_online", "1311111111111111199", source="synced")
    reg.set("vr_online", "1311111111111111198", source="manual")
    reg.save()

    result = run_cli("assets", "emoji", "list")
    assert result.code == 0, result.err
    assert fake_discord.methods() == ["GET"]
    lines = {line.split()[0]: line for line in result.out.splitlines() if line.strip()}
    assert " ok " in lines["desktop_online"]
    assert " unregistered " in lines["mobile_online"]
    assert " id-mismatch " in lines["web_online"]
    assert " external " in lines["vr_online"]
    assert " missing " in lines["status_online"]
    assert "party_parrot" in result.out and "Unknown application emojis" in result.out
    assert "1 unknown on Discord" in result.out
    assert cli_token not in result.out + result.err


def test_no_delete_or_modify_code_path() -> None:
    """There is intentionally no way for the emoji CLI to delete or edit a Discord emoji."""
    source = inspect.getsource(emoji_cmd)
    for forbidden in (
        '"DELETE"',
        '"PATCH"',
        '"PUT"',
        ".request(",
        "delete_application_emoji",
        "modify_application_emoji",
    ):
        assert forbidden not in source


def test_operator_badge_opt_in(tmp_path, run_cli, fake_discord, registry_file):
    from statuscord.assets.emoji import badge_emoji_name, canonical_emoji_specs
    from statuscord.cli.raster import render_emoji_png

    path = tmp_path / "custom.png"
    path.write_bytes(render_emoji_png(canonical_emoji_specs()[0]).png)
    args = ["assets", "emoji", "sync", "--badge", "xp:three=" + str(path)]
    assert run_cli(*args).code != 0
    assert not fake_discord.requests
    assert run_cli(*args, "--confirm-rights").code == 0
    assert not fake_discord.uploads
    assert run_cli(*args, "--confirm-rights", "--apply").code == 0
    name = badge_emoji_name("xp:three")
    assert [x["name"] for x in fake_discord.uploads] == [name]
    assert _registry(registry_file).get(name)
    result = run_cli("assets", "emoji", "import", "--badge", "xp:other=" + OTHER_ID)
    assert result.code == 0
    assert _registry(registry_file).get(badge_emoji_name("xp:other")).id == OTHER_ID
