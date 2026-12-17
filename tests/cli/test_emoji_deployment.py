"""Exercise the same reconciliation as the collector, with Discord and its CDN offline."""

import httpx
import pytest

from core_helpers import USER_ID
from statuscord.assets.badges import BadgeCatalog
from statuscord.assets.emoji import (
    EmojiRegistry,
    badge_emoji_name,
    canonical_emoji_specs,
    guild_tag_emoji_name,
)
from statuscord.cli.common import CliError, make_rest
from statuscord.cli.emoji_cmd import badge_url
from statuscord.cli.raster import render_emoji_png
from statuscord.discord.components import build_component_embed, build_presence_components
from statuscord.models.customization import EmbedLayout, ProfileImport
from statuscord.models.settings import Visibility
from statuscord.presence.bus import Event, EventType
from statuscord.runtime import Runtime
from statuscord.security.fetch import SafeImageFetcher
from statuscord.services.emojis import EmojiSync


def test_artwork_lookup_and_tier_boundaries():
    reg = EmojiRegistry()
    reg.set(badge_emoji_name("event"), "111111111111111111")
    icon = "a" * 32
    reg.set(badge_emoji_name("event", icon), "222222222222222222")
    assert "111111" in reg.badge("event")
    assert "222222" in reg.badge("new-id", icon.upper())
    assert not reg.badge("event", "b" * 32) and not reg.badge("event", tier="gold")
    assert not reg.badge(badge_emoji_name("event", icon).removeprefix("badge_"))
    tier = BadgeCatalog.default().declarable["streaming:star"]
    assert tier.icon_hash and badge_url(tier.icon_hash) == tier.icon_url
    reg.set(badge_emoji_name(tier.id, tier.icon_hash), "333333333333333333")
    assert "333333" in reg.badge("streaming", tier="star")
    assert not reg.badge("streaming", tier="visionary")
    for invalid in ("a" * 64, "../icon", "https://example.org", icon + "?foo"):
        with pytest.raises(CliError):
            badge_url(invalid)


def test_operator_hash_registration(run_cli, registry_file):
    icon = "e" * 32
    result = run_cli("assets", "emoji", "import", "--badge", f"@{icon}=111111111111111111")
    assert result.code == 0
    assert EmojiRegistry.load(registry_file).badge("example", icon)
    assert run_cli("assets", "emoji", "sync", "--badge-hash", "../icon", "--apply").code != 0


async def test_fresh_deployment_and_public_imports(cli_settings, fake_discord, monkeypatch):
    pytest.importorskip("resvg_py")
    rest = make_rest(cli_settings, fake_discord.transport)
    rt = Runtime.build(cli_settings, rest=rest)
    await rt.db.create_all()
    sync = EmojiSync(rt)
    icon = "c" * 32
    fetched = []
    png = render_emoji_png(canonical_emoji_specs()[0]).png

    def handler(request):
        fetched.append(str(request.url))
        assert "authorization" not in request.headers
        return httpx.Response(200, content=png)

    def fetcher(allowed, **kwargs):
        return SafeImageFetcher(allowed, **kwargs, transport=httpx.MockTransport(handler), check_dns=False)

    monkeypatch.setattr("statuscord.services.emojis.SafeImageFetcher", fetcher)
    try:
        fake_discord.add_existing("brand_discord", "111111111111111111")
        reader = rt.emojis()
        await sync.reconcile(set(), restore=True)
        assert len(fake_discord.posts()) == len(canonical_emoji_specs())
        assert rt.emojis() is reader and reader.get("brand_discord") and reader.get("desktop_online")
        fake_discord.requests.clear()
        await rt.repo.upsert_login(USER_ID, {"id": USER_ID, "username": "me"}, None)
        await rt.repo.save_extra(
            USER_ID,
            ProfileImport.model_validate(
                {
                    "user_id": USER_ID,
                    "version": 2,
                    "badges": [
                        {"id": "event", "icon": icon},
                        {"id": "another", "icon": icon},
                        {"id": "hidden", "displayed": False, "icon": "d" * 32},
                        {"id": "staff", "icon": "e" * 32},
                    ],
                    "badge_directory": {"catalog": [{"id": "not_mine", "icon": "f" * 32}]},
                }
            ),
        )
        await sync.reconcile({USER_ID}, restore=False)
        assert not fetched
        await rt.set_publication(USER_ID, True)
        await rt.repo.save_settings(USER_ID, visibility=Visibility(badges=False))
        await sync.reconcile({USER_ID}, restore=False)
        assert not fetched
        await rt.repo.save_settings(USER_ID, visibility=Visibility())
        await rt.repo.save_extra(USER_ID, EmbedLayout(badges=[]))
        await sync.reconcile({USER_ID}, restore=False)
        assert not fetched
        await rt.repo.save_extra(USER_ID, EmbedLayout())
        rt.monitored.add(USER_ID)
        await sync.on_event(Event(EventType.PROFILE, USER_ID))
        await sync.reconcile(sync.pending, restore=False)
        assert fetched == [f"https://cdn.discordapp.com/badge-icons/{icon}.png"]
        assert len(fake_discord.posts()) == 1 and rt.emojis().badge("event", icon)
        # A new volume restores from Discord alone, without requesting artwork again.
        cli_settings.effective_emoji_registry_path.unlink()
        await sync.reconcile({USER_ID}, restore=True)
        assert len(fake_discord.posts()) == 1 and len(fetched) == 1
        assert rt.emojis().badge("event", icon)

        # Server tags are part of identity, not the profile badge module.
        gid = "1250867666865098833"
        tag = {"identity_guild_id": gid, "badge": icon, "tag": "SC", "identity_enabled": True}
        await rt.repo.set_discord_user(USER_ID, {"id": USER_ID, "username": "me", "primary_guild": tag})
        await rt.repo.save_settings(USER_ID, visibility=Visibility(primary_guild=False))
        await sync.reconcile({USER_ID}, restore=False)
        await rt.repo.save_settings(USER_ID, visibility=Visibility(badges=False))
        await rt.repo.save_extra(USER_ID, EmbedLayout(modules=["badges"]))
        await sync.reconcile({USER_ID}, restore=False)
        assert len(fetched) == 1
        await rt.repo.save_extra(USER_ID, EmbedLayout(modules=["identity"]))
        await sync.reconcile({USER_ID}, restore=False)
        await sync.reconcile({USER_ID}, restore=False)
        assert fetched[1:] == [f"https://cdn.discordapp.com/guild-tag-badges/{gid}/{icon}.png?size=128"]
        assert len(fake_discord.posts()) == 2
        key = guild_tag_emoji_name(gid, icon)
        assert key and key != badge_emoji_name("event", icon) and key != guild_tag_emoji_name(gid, "a" * 32)
        assert not guild_tag_emoji_name("../", icon) and not guild_tag_emoji_name(gid, "../")
        cli_settings.effective_emoji_registry_path.unlink()
        await sync.reconcile({USER_ID}, restore=True)
        assert len(fake_discord.posts()) == 2 and len(fetched) == 2
        snap = await rt.snapshots.public_snapshot(USER_ID)
        tag_text = rt.emojis().markdown(key) + " SC"
        assert tag_text.startswith("<:tag_i_")
        for build in (build_component_embed, build_presence_components):
            assert tag_text in str(build(snap, profile_url="", emojis=rt.emojis()))
        fallback = str(build_component_embed(snap, profile_url="", emojis=rt.emojis(), app_emoji=False))
        assert "SC" in fallback and "tag_i_" not in fallback
    finally:
        await rt.stop()


async def test_restore_only_preserves_manual_and_removes_deleted_ids(cli_settings, fake_discord):
    cli_settings.emoji_auto_sync = False
    registry = EmojiRegistry.from_settings(cli_settings)
    registry.set("badge_manual", "111111111111111111")
    registry.set("desktop_online", "222222222222222222", source="synced")
    registry.save()
    fake_discord.add_existing("web_idle", "333333333333333333")
    rt = Runtime.build(cli_settings, rest=make_rest(cli_settings, fake_discord.transport))
    try:
        sync = EmojiSync(rt)
        await sync.reconcile(set(), restore=True)
        assert rt.emojis().names() == ["badge_manual", "web_idle"]
        stamp = registry.path.stat().st_mtime_ns
        await sync.reconcile(set(), restore=True)
        assert registry.path.stat().st_mtime_ns == stamp
        assert fake_discord.methods() == ["GET", "GET"]
    finally:
        await rt.stop()
