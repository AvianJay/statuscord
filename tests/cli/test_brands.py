"""Connection brand icons: manifest policy, safe SVG parsing, fetch/verify, render and sync."""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import httpx
import pytest

from statuscord.assets import brands as brands_mod
from statuscord.assets.brands import (
    BrandError,
    brand_emoji_name,
    compose_svg,
    contrast,
    default_manifest,
    parse_geometry,
    parse_manifest,
)
from statuscord.cli import brands_cmd
from statuscord.cli.main import main

# Discord's documented connection services (docs.discord.com, user resource, 2026-12-16).
DOCUMENTED = {
    "amazon-music",
    "bungie",
    "bluesky",
    "crunchyroll",
    "domain",
    "ebay",
    "epicgames",
    "facebook",
    "github",
    "instagram",
    "mastodon",
    "paypal",
    "playstation",
    "reddit",
    "roblox",
    "spotify",
    "skype",
    "steam",
    "tiktok",
    "twitch",
    "twitter",
    "xbox",
    "youtube",
}

SQUARE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><title>T</title>'
    '<path d="M2 2h20v20H2z"/></svg>'
)
LINE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/>'
    '<path d="M2 12h20"/></svg>'
)


def _manifest(services: list[dict[str, Any]]) -> brands_mod.BrandManifest:
    return parse_manifest({"min_contrast": 2.5, "services": services})


def _service(ctype: str, svg: str, color: str = "#FF0000", **extra: Any) -> dict[str, Any]:
    return {
        "type": ctype,
        "name": ctype.title(),
        "status": "available",
        "color": color,
        "source": {
            "provider": "test",
            "icon": ctype,
            "license": "CC0-1.0",
            "url": f"https://raw.githubusercontent.com/example/icons/0123/{ctype}.svg",
            "sha256": hashlib.sha256(svg.encode()).hexdigest(),
        },
        **extra,
    }


def test_manifest_covers_every_documented_service() -> None:
    manifest = default_manifest()
    assert {b.type for b in manifest.brands} == DOCUMENTED
    for brand in manifest.brands:
        assert re.fullmatch(r"brand_[a-z0-9_]{1,26}", brand.emoji_name), brand.type
        if brand.available:
            assert brand.source and brand.source.url.startswith("https://raw.githubusercontent.com/")
            assert re.search(r"/[0-9a-f]{40}/", brand.source.url), "sources must be pinned to a commit"
        else:
            assert brand.reason, f"{brand.type}: unavailable brands must say why"
    # Microsoft logos need an express license; Amazon Music has no permitted source.
    assert {b.type for b in manifest.unavailable()} == {"amazon-music", "skype", "xbox"}


def test_emoji_names_replace_hyphens() -> None:
    assert brand_emoji_name("amazon-music") == "brand_amazon_music"
    assert brand_emoji_name("twitter") == "brand_twitter"


def test_every_available_brand_is_visible_on_discord_backgrounds() -> None:
    manifest = default_manifest()
    for brand in manifest.available():
        assert brand.color
        tile = manifest.tile_for(brand)
        if tile is None:
            for bg in ("#313338", "#1a1a1e", "#ffffff"):
                assert contrast(brand.color, bg) >= manifest.min_contrast, (brand.type, bg)
        else:
            assert contrast(brand.color, tile) >= 3, brand.type
    spotify = manifest.get("spotify")
    assert spotify and manifest.tile_for(spotify) == "#000000"  # Spotify: green only on black or white


@pytest.mark.parametrize(
    "bad",
    [
        '<!DOCTYPE svg [<!ENTITY x "y">]><svg viewBox="0 0 24 24"><path d="M0 0h1"/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><script>alert(1)</script></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><image href="https://x.test/a.png"/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M0 0" onload="x()"/><g/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="url(#x)"/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h1"/></svg>',
    ],
)
def test_parse_geometry_rejects_unsafe_sources(bad: str) -> None:
    with pytest.raises(BrandError):
        parse_geometry(bad)


def test_compose_fill_and_stroke_icons() -> None:
    manifest = _manifest([_service("github", SQUARE, "#181717"), _service("domain", LINE, "#7E8796")])
    dark = compose_svg(manifest.brands[0], parse_geometry(SQUARE), manifest, size=128)
    root = ET.fromstring(dark)
    assert root.get("width") == "128" and root.get("viewBox") == "0 0 128 128"
    assert 'fill="#ffffff"' in dark and 'fill="#181717"' in dark  # dark logo on a white tile
    line = compose_svg(manifest.brands[1], parse_geometry(LINE), manifest)
    assert 'stroke="#7E8796"' in line and 'fill="none"' in line and "<rect" not in line
    ET.fromstring(line)


def test_fetch_verifies_pinned_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, make_cli_settings
) -> None:  # type: ignore[no-untyped-def]
    manifest = _manifest([_service("github", SQUARE), _service("twitch", SQUARE)])
    monkeypatch.setattr(brands_cmd, "default_manifest", lambda: manifest)
    served = {"/example/icons/0123/github.svg": SQUARE, "/example/icons/0123/twitch.svg": SQUARE + " "}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "raw.githubusercontent.com"
        return httpx.Response(200, content=served[request.url.path].encode())

    settings = make_cli_settings()
    code = main(["assets", "brands", "fetch"], settings=settings, transport=httpx.MockTransport(handler))
    assert code == 1  # twitch was tampered with
    directory = settings.data_dir / "assets" / "brands"
    assert (directory / "github.svg").read_text() == SQUARE
    assert not (directory / "twitch.svg").exists()


def test_render_and_sync_brands(make_cli_settings, fake_discord, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    manifest = _manifest([_service("github", SQUARE, "#181717"), _service("amazon-music", SQUARE)])
    monkeypatch.setattr(brands_mod, "default_manifest", lambda: manifest)
    settings = make_cli_settings()
    directory = settings.data_dir / "assets" / "brands"
    directory.mkdir(parents=True)
    (directory / "github.svg").write_text(SQUARE)

    # A missing source is an error, never a silently skipped or invented icon.
    code = main(["assets", "emoji", "sync", "--brands"], settings=settings, transport=fake_discord.transport)
    assert code == 1 and "amazon-music" in capsys.readouterr().err
    (directory / "amazon-music.svg").write_text(SQUARE)

    assert main(["assets", "render", "--brands"], settings=settings) == 0
    out_dir = settings.data_dir / "assets" / "brand-emoji"
    assert {p.name for p in out_dir.glob("*.png")} == {"brand_github.png", "brand_amazon_music.png"}

    fake_discord.add_existing("brand_github", "1400000000000000099")
    code = main(
        ["assets", "emoji", "sync", "--brands", "--apply"],
        settings=settings,
        transport=fake_discord.transport,
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert [u["name"] for u in fake_discord.uploads] == ["brand_amazon_music"]  # existing one skipped
    registry = json.loads(settings.effective_emoji_registry_path.read_text())
    assert registry["emojis"]["brand_github"]["id"] == "1400000000000000099"
    assert set(registry["emojis"]) == {"brand_github", "brand_amazon_music"}
    assert "SHOULD-NEVER-BE-PRINTED" not in out


def test_brands_option_is_exclusive(run_cli) -> None:  # type: ignore[no-untyped-def]
    result = run_cli("assets", "emoji", "sync", "--brands", "--names", "desktop_online")
    assert result.code == 1 and "--brands" in result.err


def test_list_reports_unavailable(run_cli) -> None:  # type: ignore[no-untyped-def]
    result = run_cli("assets", "brands", "list", "-v")
    assert result.code == 0
    assert "brand_xbox" in result.out and "UNAVAILABLE" in result.out and "express license" in result.out
