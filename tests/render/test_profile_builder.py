"""Private import, public projections and budget tests. No Discord credentials or network."""

import json
import re

import pytest

from core_helpers import OTHER_ID, USER_ID, call, discord_user, gateway_presence, login, seed_user
from statuscord.assets.emoji import EmojiRegistry, badge_emoji_name
from statuscord.discord.components import (
    build_component_embed,
    build_presence_components,
    encode_inline,
    validate_component_embed,
)
from statuscord.discord.normalize import sanitize_user
from statuscord.models.customization import MAX_IMPORT, MAX_LAYOUT

BASE = {"version": 1, "user_id": USER_ID}
IMPORT = "/api/me/profile-import"
LAYOUT = "/api/me/component-layout"
PREVIEW = "/api/me/component-preview"
PUBLIC = f"/v1/users/{USER_ID}/component-embed"
ICON = "1234567890abcdef" * 2
DATA = {
    **BASE,
    "bio": "newly imported bio",
    "pronouns": "they/them",
    "theme_colors": [0, 0xFFFFFF],
    "badges": [
        {"id": "premium", "name": "pretend admin", "tier": 2},
        {
            "id": "future:2027",
            "icon": ICON,
            "name": "Unknown achievement",
            "rarity": 0.02,
            "description": "Personal achievement",
            "progress": 21,
            "target": 42,
            "unlocked_at": "2026-01-02",
        },
    ],
    "nitro": {"since": "2025-11-01T08:00:00Z", "tier": 2, "unlocked_at": "2026-05-01"},
    "boost": {"since": "2024-02-01", "tier": "Ruby"},
    "connected_accounts": [{"type": "github", "name": "user-handle"}],
    "cosmetics": [
        {"type": "new_type", "sku_id": "stuff_4", "asset": "unknown/thing"},
        {"type": "profile_effect", "id": "layer1"},
        {"type": "profile_frame", "id": "layer2"},
    ],
    "links": [{"label": "Example", "url": "https://example.org", "emoji": "💡"}],
}


@pytest.fixture()
def owner(render_client):
    client, rt = render_client
    call(client, seed_user, rt, presence=gateway_presence())
    call(client, rt.repo.set_discord_user, USER_ID, sanitize_user(discord_user(banner=ICON)))
    return client, rt, {"X-CSRF-Token": login(client, rt)}


def test_auth_csrf_and_unpublished_preview(render_client):
    client, rt = render_client
    call(client, seed_user, rt, public=False)
    assert client.put(IMPORT, json=DATA).status_code == 401
    csrf = {"X-CSRF-Token": login(client, rt)}
    assert client.put(IMPORT, json=DATA).status_code == 403
    assert client.post(PREVIEW, json={"version": 1}).status_code == 403
    assert client.put(LAYOUT, json={"version": 1}).status_code == 403
    assert client.put(IMPORT, json=DATA, headers=csrf).status_code == 200
    draft = client.post(PREVIEW, json={"version": 1, "avatar": False}, headers=csrf)
    assert "newly imported bio" in draft.text and draft.headers["cache-control"] == "no-store"
    assert client.get("/api/me").json()["data"]["component_layout"]["avatar"] is True
    assert client.get(PUBLIC).status_code == 404


def test_import_supplements_only_and_privacy(owner):
    client, rt, h = owner
    res = client.put(IMPORT, json=DATA, headers=h)
    assert res.status_code == 200, res.text
    assert res.json()["data"] == DATA
    assert client.get("/api/me/export").json()["data"]["profile_import"] == DATA
    snap = client.get(f"/v1/users/{USER_ID}/snapshot").json()["data"]
    assert "embed_layout" not in snap
    p = snap["profile"]
    assert p["bio"] == DATA["bio"] and p["sources"]["bio"] == "user"
    assert p["boost"]["tier"] == "Ruby" and p["nitro"]["tier"] == 2
    assert p["sources"]["connected_accounts"] == "user"
    assert [{k: v for k, v in c.items() if v is not None} for c in p["cosmetics"]] == DATA["cosmetics"]
    badges = {b["id"]: b for b in p["badges"]}
    assert badges["premium"]["name"] == rt.badges.premium_def.name and badges["premium"]["verified"]
    assert badges["premium"]["reported"]["name"] == "pretend admin"
    assert not badges["future:2027"]["verified"]
    assert badges["future:2027"]["reported"]["progress"] == 21
    assert badges["future:2027"]["icon_url"] == f"https://cdn.discordapp.com/badge-icons/{ICON}.png"
    assert "user-handle" in client.get("/@phin").text
    assert "Unknown achievement" in client.get(f"/card/{USER_ID}.svg").text
    assert "newly imported bio" in client.get(f"/embed/{USER_ID}").text
    assert "Unknown achievement" not in client.get(PUBLIC).text
    assert "Unknown achievement" not in client.get(f"/v1/users/{USER_ID}").text

    layout = {
        "version": 1,
        "markdown": "layout-only",
        "links": [{"url": "https://test.invalid", "label": "site"}],
    }
    assert client.put(LAYOUT, json=layout, headers=h).is_success
    vis = dict(badges=False, bio=False, links=False, pronouns=False, avatar_decoration=False)
    assert client.put("/api/me/visibility", json=vis, headers=h).is_success
    for path in [
        "/@phin",
        f"/u/{USER_ID}",
        f"/embed/{USER_ID}",
        f"/card/{USER_ID}.svg",
        PUBLIC,
        f"/v1/users/{USER_ID}/snapshot",
        f"/v1/users/{USER_ID}/profile",
    ]:
        result = client.get(path)
        assert result.is_success
        for field in (
            "user-handle",
            "newly imported bio",
            "Unknown achievement",
            "Ruby",
            "stuff_4",
            "they/them",
            "layout-only",
            "test.invalid",
            "example.org",
        ):
            assert field not in result.text
    preview = client.post(PREVIEW, json=layout, headers=h).json()["data"]
    assert not preview["badges"] and "layout-only" not in json.dumps(preview["payload"])
    assert client.put("/api/me/visibility", json={}, headers=h).is_success
    assert client.put("/api/me/profile", json={"bio": "manual bio"}, headers=h).is_success
    assert "manual bio" in client.get(PUBLIC).text
    assert client.delete(IMPORT, headers=h).is_success
    assert client.get("/api/me").json()["data"]["profile_import"] is None
    assert "layout-only" in client.get(PUBLIC).text
    assert "Unknown achievement" not in client.get(PUBLIC).text
    assert client.put(IMPORT, json=DATA, headers=h).is_success
    assert client.delete("/api/me", headers=h).is_success
    call(client, seed_user, rt)
    assert "Unknown achievement" not in client.get(PUBLIC).text
    assert "layout-only" not in client.get(PUBLIC).text


@pytest.mark.parametrize(
    "bad",
    [
        {"version": True},
        {"version": 2},
        {"user_id": OTHER_ID},
        {"public_flags": 1},
        {"bio": "\u202e"},
        {"badges": [{"id": "staff", "verified": True}]},
        {"nitro": {"since": "not a date"}},
        {"badges": [{"id": "x"}, {"id": "x"}]},
        {"badges": [{"id": "x", "icon": "../../../"}]},
        {"connected_accounts": [{"type": "x", "name": "n", "token": "private-canary"}]},
        {"links": [{"label": "site", "url": "javascript:alert(1)"}]},
        {"links": [{"label": "site", "url": "https://private-canary@host"}]},
        {"cosmetics": [{"type": "a", "id": "a", "private": "private-canary"}]},
        {"theme_colors": [True, 2]},
        {"bio": "Bearer private-canary"},
        {"bio": "x" * 401},
        {"badges": [{"id": "a", "rarity": "NaN", "progress": -1}]},
    ],
)
def test_invalid_import(owner, bad):
    client, _, h = owner
    res = client.put(IMPORT, json={**BASE, "bio": "sample", **bad}, headers=h)
    assert res.status_code == 400 and "private-canary" not in res.text
    assert client.get("/api/me").json()["data"]["profile_import"] is None


def test_preparse_guards(owner):
    client, _, h = owner
    headers = {**h, "content-type": "application/json"}
    for payload in (
        b"[",
        b"null",
        b"\xff",
        b'{"version":2,"version":1}',
        b"[" * 2000,
        b'{"version":1,"user_id":"94490510688792576","bio":"\\ud800"}',
    ):
        assert client.put(IMPORT, content=payload, headers=headers).status_code == 400
    assert client.put(IMPORT, content=b"{}", headers=h).status_code == 415
    for path, limit in [(IMPORT, MAX_IMPORT), (LAYOUT, MAX_LAYOUT)]:
        assert client.put(path, content=iter([b" " * limit, b"!"]), headers=headers).status_code == 413


def test_presets_and_priority(owner, tmp_path):
    client, rt, h = owner
    registry = rt.emojis()
    for i in (7, 5, 1):
        registry.set(badge_emoji_name(f"event{i}"), f"11111111111111111{i}")
    registry.save()
    data = {**DATA, "badges": [{"id": "event" + str(i), "name": "Award" + str(i)} for i in range(20)]}
    assert client.put(IMPORT, json=data, headers=h).is_success
    default = client.get(PUBLIC).json()
    root = default["component"]
    rows = root["components"]
    assert root["accent_color"] == 3092790
    assert rows[0]["type"] == 12 and rows[1]["type"] == 9 and rows[1]["accessory"]["type"] == 11
    link_rows = [r for r in rows if r["type"] == 1]
    assert link_rows[0]["components"][0]["url"] == f"https://discord.com/users/{USER_ID}"
    assert link_rows[0]["components"][1]["emoji"] == {"name": "💡"}
    # Connected accounts are the bottom module by default.
    assert rows[-1]["type"] == 1 and rows[-1]["components"][0]["url"].startswith("https://github.com/")
    assert "Award" not in str(rows)
    assert "<:badge_event7:" in str(rows)  # unregistered badges don't use up the display limit
    assert len(client.get(f"/v1/users/{USER_ID}/profile").json()["data"]["badges"]) == 23
    layout = {
        "version": 1,
        "modules": ["badges", "identity", "activities", "links", "markdown"],
        "avatar": False,
        "accent_color": 0,
        "max_badges": 2,
        "badges": ["event7", "event5", "event1"],
        "activities": ["app:383226320970055681"],
        "markdown": "**hello** @everyone </script>",
        "links": [{"url": "https://test.invalid", "label": "My site", "emoji": "👩‍💻"}],
    }
    private = client.post(PREVIEW, json=layout, headers=h).json()["data"]
    assert client.put(LAYOUT, json=layout, headers=h).is_success
    result = client.get(PUBLIC).json()
    assert private["payload"] == result and private["budget"]["bytes"] == len(encode_inline(result).encode())
    root = result["component"]
    assert root["accent_color"] == 0 and root["components"][1]["type"] == 10
    text = encode_inline(result)
    assert text.index("<:badge_event7:") < text.index("<:badge_event5:") < text.index("Phineas")
    assert "<:badge_event1:" not in text and "Visual Studio Code" in text and "Spotify" not in text
    assert "**hello**" in text and "@everyone" not in text and "</script>" not in text
    assert '"emoji":{"name":"👩‍💻"}' in text
    script = re.search(
        r'<script id="discord:component-embed" [^>]*>(.*?)</script>', client.get("/@phin").text
    )
    assert script and json.loads(script.group(1)) == result
    registry = EmojiRegistry.load(tmp_path / "emoji.json")
    registry.set(badge_emoji_name("event7"), "111111111111111111")
    snap = call(client, rt.snapshots.public_snapshot, USER_ID)
    assert "<:badge_event7:111111111111111111>" in str(
        build_component_embed(snap, profile_url="", emojis=registry)
    )
    plain = str(build_component_embed(snap, profile_url="", emojis=registry, app_emoji=False))
    assert "Award7" not in plain and "<:badge_event7:" not in plain
    assert build_component_embed(snap, profile_url="", max_bytes=5) is None
    for bad in (
        {"modules": ["x"]},
        {"modules": ["identity", "identity"]},
        {"accent_color": -1},
        {"max_badges": True},
        {"links": [{"url": "https://x.org", "label": "x", "emoji": "abc"}]},
    ):
        assert client.put(LAYOUT, json={"version": 1, **bad}, headers=h).status_code == 400


def test_discord_bio_and_emoji_rows_match_dashboard_and_message(owner):
    client, rt, h = owner
    registry = rt.emojis()
    registry.set("desktop_online", "111111111111111111")
    registry.set("mobile_idle", "222222222222222222")
    registry.set("badge_event", "333333333333333333")
    registry.set("brand_discord", "444444444444444444")
    registry.set("brand_github", "555555555555555555")
    registry.save()
    bio = "**Title**\n\n\n||Hidden||\n[Site](https://example.org/@jay)\n> 🎶 <https://example.org/>"
    data = {
        **DATA,
        "bio": bio + "\n@here @everyone <@12345> <@&345> <#123> </script> [no](javascript:alert(1))",
        "badges": [{"id": "event", "name": "Game award"}, {"id": "unknown", "name": "Missing icon"}],
    }
    assert client.put(IMPORT, json=data, headers=h).is_success
    payload = client.get(PUBLIC).json()
    assert payload == client.post(PREVIEW, json={"version": 1}, headers=h).json()["data"]["payload"]
    snapshot = call(client, rt.snapshots.public_snapshot, USER_ID)
    message = build_presence_components(snapshot, profile_url="", emojis=registry)
    for root in [payload["component"], message[0]]:
        rows = root["components"]
        assert rows[0]["type"] == 12 and rows[1]["accessory"]["type"] == 11
        assert rows[2]["content"] == "<:desktop_online:111111111111111111> <:mobile_idle:222222222222222222>"
        assert rows[3]["content"] == "<:badge_event:333333333333333333>"
        block = rows[4]
        if root is message[0]:  # only the message collapses a long bio
            assert block["type"] == 24 and [set(item) for item in block["items"]] == [{"label", "components"}]
            block = block["items"][0]["components"][0]
        assert block["content"].startswith(bio)
        for invalid in ("@here", "@everyone", "<@", "<#", "</script>", "javascript:", "Missing icon"):
            assert invalid not in str(rows)
        for note in ("snapshot", "self-declared", "calculated", "user-set"):
            assert note not in str(rows)
        discord, github = [row["components"][0] for row in rows if row["type"] == 1]
        assert discord["emoji"]["id"] == "444444444444444444" and "label" not in discord
        assert github["emoji"]["id"] == "555555555555555555"


def test_budget_multibyte_and_empty_og(owner):
    client, _, h = owner
    layout = {"version": 1, "modules": ["markdown", "identity", "activities"], "markdown": "雪🌙" * 500}
    result = client.post(PREVIEW, json=layout, headers=h).json()["data"]
    assert "Phineas" in str(result["payload"]) and result["budget"]["omitted"] == ["markdown"]
    assert result["budget"]["bytes"] <= 3000
    assert client.put(LAYOUT, json={"version": 1, "modules": ["markdown"]}, headers=h).is_success
    assert client.get(PUBLIC).status_code == 404
    html = client.get("/@phin").text
    assert 'property="og:title"' in html and "discord:component-embed" not in html


def test_strict_embed_budget():
    def payload(*children):
        return {"component": {"type": 17, "components": list(children)}}

    item = {"media": {"url": "https://example.org/pic.png"}}
    text = {"type": 10, "content": "雪🐦</script><!--"}
    body = payload(text)
    text["content"] += "x" * (3000 - len(encode_inline(body).encode()))
    assert len(encode_inline(body).encode()) == 3000
    assert not validate_component_embed(body)
    text["content"] += "x"
    assert validate_component_embed(body)
    assert not validate_component_embed(payload({"type": 12, "items": [item] * 10}))
    assert validate_component_embed(
        payload({"type": 12, "items": [item] * 10}, {"type": 12, "items": [item]})
    )
    for block in [
        {"type": 11, **item},
        {"type": 12, "items": [{"media": {"url": "https://example.org/image.svg"}}]},
        {"type": 12, "items": [{"media": {"url": "https://example.org/image.png", "height": 80}}]},
        {"type": 1, "components": [{"type": 10, "content": "x"}]},
        {
            "type": 9,
            "components": [{"type": 10, "content": "x"}],
            "accessory": {"type": 17, "components": []},
        },
        {"type": 10, "content": " "},
        {"type": 1, "components": []},
        {"type": 10, "content": "x", "components": []},
        {
            "type": 1,
            "components": [{"type": 2, "style": 5, "emoji": {"name": "x"}, "url": "https://test.org"}],
        },
    ]:
        assert validate_component_embed(payload(block))
    assert validate_component_embed(payload(*[{"type": 10, "content": "a"}] * 40))


def test_imported_profile_png_and_revocation(png_client):
    """Exercise actual Chromium rendering, not merely SVG serialization."""
    pytest.importorskip("playwright.async_api")
    client, rt = png_client
    call(client, seed_user, rt)
    headers = {"X-CSRF-Token": login(client, rt)}
    url = f"/card/{USER_ID}.png"
    original = client.get(url)
    if original.status_code == 503 and rt.renderer.png._failed:
        pytest.skip("Chromium unavailable")
    assert original.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert client.put(IMPORT, json=DATA, headers=headers).is_success
    image = client.get(url)
    assert image.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert image.content != original.content
    assert client.delete(IMPORT, headers=headers).is_success
    assert client.get(url).content == original.content
