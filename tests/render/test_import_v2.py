"""Owner-only round trip, public projection and safety of version 2 submissions."""

from datetime import UTC, datetime
from xml.etree import ElementTree

import pytest

from core_helpers import OTHER_ID, USER_ID, call, discord_user, login, seed_user
from statuscord.assets.badges import BadgeCatalog
from statuscord.assets.emoji import badge_emoji_name, guild_tag_emoji_name
from statuscord.discord.normalize import sanitize_user
from statuscord.models.customization import BadgeClaim, ProfileImport

IMPORT = "/api/me/profile-import"
PUBLIC = f"/v1/users/{USER_ID}/profile"
CDN = "https://cdn.discordapp.com"
ICON = "abcd" * 8
BASE = {"version": 2, "user_id": USER_ID}
PROFILE = {
    "id": USER_ID,
    "username": "reported-name",
    "avatar": ICON,
    "avatar_url": f"{CDN}/avatars/{USER_ID}/{ICON}.png",
    "banner": ICON,
    "banner_url": f"{CDN}/banners/{USER_ID}/{ICON}.png",
    "bio": "\n**Hello**\n\n||world||\n",
    "pronouns": "they/them",
    "accent_color": 0,
    "theme_colors": [0, 1],
}
LAYER = {
    "src": f"{CDN}/assets/profile_effects/2026/example.png",
    "position": {"x": 0, "y": -1},
    "duration": 1234,
    "loop": True,
}
ASSET = {
    "type": "profile_frame",
    "sku_id": "frame-sku",
    "variant": "static",
    "url": f"{CDN}/media/v1/collectibles-shop/123/static",
    "width": 123,
    "height": 456,
    "mime_type": "image/png",
    "size": 2048,
    "sha256": "d" * 64,
}
BADGE = {
    "id": "quest",
    "icon": ICON,
    "icon_url": f"{CDN}/badge-icons/{ICON}.png",
    "simple_icon": f"{CDN}/assets/content/{'a' * 64}.svg",
    "artwork": f"{CDN}/assets/content/{'b' * 64}.png",
    "link": "https://example.org/achievement",
    "earned": True,
    "displayed": True,
    "directory_id": "14",
    "milestones": [{"tier": 2, "unit": "hours", "progress": 2, "target": 3}],
    "tier": "one",
    "rarity": 0.03,
    "unlocked_at": "2026-01-01",
}
IMPORT_DATA = {
    **BASE,
    "generated_at": "2026-05-10T03:02:01Z",
    "source": {"build_id": "private-build"},
    "profile": PROFILE,
    "appearance": {"display_name_styles": {"font_id": 1, "effect_id": 2, "colors": [1, 2]}},
    "avatar_decoration": {
        "type": "avatar_decoration",
        "id": "decoration-id",
        "sku_id": "decoration-sku",
        "asset": "a_" + ICON,
        "expires_at": "2099-01-01",
    },
    "profile_frame": {"type": "profile_frame", "id": "frame", "sku_id": "frame-sku", "item_id": "item-id"},
    "profile_effect": {
        "type": "profile_effect",
        "id": "layer",
        "sku_id": "effect-sku",
        "effects": [LAYER],
        "product_id": "effect-product",
        "animation_type": 2,
    },
    "nameplate": {
        "type": "nameplate",
        "asset": "nameplates/flame/",
        "sku_id": "plate-sku",
        "name": "Flame",
        "palette": "amber",
        "label": "Decorative flame",
    },
    "collectibles": [{"type": "future_item", "sku_id": "future-sku"}],
    "badges": [
        BADGE,
        {"id": "unearned", "earned": False},
        {"id": "hidden", "displayed": False, "earned": True},
    ],
    "badge_directory": {
        "displayed_ids": ["quest"],
        "earned_ids": ["quest", "hidden"],
        "catalog": [{"id": "catalog-only", "name": "not owned"}],
    },
    "clan_badge": {
        "guild_id": OTHER_ID,
        "tag": "GUILD",
        "badge": ICON,
        "badge_url": f"{CDN}/clan-badges/{OTHER_ID}/{ICON}.png?size=64",
    },
    "connections": [{"type": "github", "name": "example", "url": "https://github.com/example"}],
    "assets": [ASSET],
}


@pytest.fixture()
def owner(render_client):
    client, rt = render_client
    call(client, seed_user, rt)
    raw = discord_user(avatar_decoration_data=None, primary_guild=None, accent_color=None)
    call(client, rt.repo.set_discord_user, USER_ID, sanitize_user(raw))
    return client, {"X-CSRF-Token": login(client, rt)}


def test_v2_roundtrip_and_visibility(owner):
    client, headers = owner
    assert client.put(IMPORT, json=IMPORT_DATA, headers=headers).is_success
    for path in ("/api/me", "/api/me/export"):
        assert client.get(path).json()["data"]["profile_import"] == IMPORT_DATA
    res = client.get(PUBLIC)
    p = res.json()["data"]
    assert p["username"] != PROFILE["username"] and p["avatar"]["hash"] != ICON
    assert p["banner"]["hash"] == ICON and p["sources"]["banner"] == "user"
    assert p["accent_color"] == 0 and p["bio"] == PROFILE["bio"]
    assert p["display_name_styles"] == IMPORT_DATA["appearance"]["display_name_styles"]
    assert p["primary_guild"]["tag"] == "GUILD"
    assert p["avatar_decoration"]["sku_id"] == "decoration-sku"
    assert p["avatar_decoration"]["expires_at"] == "2099-01-01"
    assert p["avatar_decoration"]["reported"]["id"] == "decoration-id"
    assert p["nameplate"]["sku_id"] == "plate-sku"
    assert p["nameplate"]["reported"]["name"] == "Flame"
    cosmetics = {c["type"]: c for c in p["cosmetics"]}
    assert cosmetics["profile_effect"]["effects"][0]["position"] == LAYER["position"]
    assert cosmetics["profile_frame"]["sku_id"] == "frame-sku"
    assert cosmetics["future_item"]["sku_id"] == "future-sku"
    assert p["connected_accounts"][0]["url"] == "https://github.com/example"
    badges = {b["id"]: b for b in p["badges"]}
    assert not {"catalog-only", "hidden", "unearned"} & badges.keys()
    assert not badges["quest"]["verified"]
    assert badges["quest"]["reported"]["milestones"][0]["target"] == 3
    for owner_only in ("private-build", "reported-name", "catalog-only", ASSET["sha256"]):
        assert owner_only not in res.text

    assert client.put("/api/me/visibility", json={"links": False}, headers=headers).is_success
    text = client.get(PUBLIC).text
    assert "example.org" not in text and "github.com" not in text
    hidden = dict(
        badges=False,
        nameplate=False,
        avatar_decoration=False,
        profile_effect=False,
        profile_frame=False,
        bio=False,
        pronouns=False,
        banner=False,
        links=False,
        primary_guild=False,
    )
    assert client.put("/api/me/visibility", json=hidden, headers=headers).is_success
    for path in (PUBLIC, f"/v1/users/{USER_ID}/snapshot", f"/v1/users/{USER_ID}/component-embed"):
        res = client.get(path)
        assert res.is_success
        for marker in ("-sku", "they/them", "Hello", "GUILD", "achievement", ICON, "github.com"):
            assert marker not in res.text
    assert client.delete(IMPORT, headers=headers).is_success
    assert client.get("/api/me").json()["data"]["profile_import"] is None


def test_v2_validation_is_atomic(owner):
    client, headers = owner
    before = {**BASE, "profile": {"id": USER_ID, "bio": "keep this"}}
    assert client.put(IMPORT, json=before, headers=headers).is_success
    for fields in (
        {"profile": {"id": OTHER_ID}},
        {"user_id": OTHER_ID, "profile": {"bio": "wrong user"}},
        {"profile": {"id": USER_ID}},
        {"profile": {"avatar_url": f"{CDN}/avatars/{OTHER_ID}/{ICON}.png"}},
        {"assets": [{**ASSET, "url": f"{CDN}/banners/{OTHER_ID}/{ICON}.png"}]},
        {"source": {"build_id": "metadata-only"}},
        {"clan_badge": {"guild_id": USER_ID, "badge_url": f"{CDN}/clan-badges/{OTHER_ID}/{ICON}.png"}},
        {"profile": {"bio": "Bearer private-canary"}},
        {"appearance": {"display_name_styles": {"colors": [True]}}},
        {"profile_effect": {"id": "item", "effects": [{"src": "https://localhost/asset"}]}},
        {"profile_effect": {"id": "item", "effects": [{"src": PROFILE["banner_url"]}]}},
        {"avatar_decoration": {"id": "test", "type": "nameplate"}},
        {"nameplate": {"asset": "nameplates/../../evil"}},
        {"assets": [{**ASSET, "url": f"{CDN}/assets/content/../evil"}]},
        {"assets": [{**ASSET, "url": f"{CDN}/assets/content/test?secret=private-canary"}]},
        {"assets": [{**ASSET, "url": f"{CDN}.example.org/assets/content/test"}]},
        {"assets": [{**ASSET, "sha256": "invalid"}]},
        {"connections": [{"type": "github", "name": "test", "url": "https://example.org"}]},
        {"badge_directory": {"catalog": [{"id": "staff", "verified": True}]}},
        {"badges": [{**BADGE, "icon": "a" * 32}]},
        {"badges": [{**BADGE, "milestones": [{"token": "private-canary"}]}]},
        {"collectibles": [{"type": "nameplate", "sku_id": "x"}]},
        {"source": {"cookie": "private-canary"}},
    ):
        response = client.put(IMPORT, json={**BASE, **fields}, headers=headers)
        assert response.status_code == 400 and "private-canary" not in response.text
    assert client.get("/api/me").json()["data"]["profile_import"] == before
    assert client.put("/api/me/component-layout", json={"version": 2}, headers=headers).status_code == 400


def test_v2_unknown_and_expired_items(owner):
    client, headers = owner
    data = {
        "version": 2,
        "profile": {"id": USER_ID, "pronouns": "they"},
        "avatar_decoration": {"asset": "a_" + ICON, "expires_at": "2000-01-01"},
        "profile_frame": {"sku_id": "frame"},
        "collectibles": [{"type": "unsupported", "sku_id": "x"}],
    }
    assert client.put(IMPORT, json=data, headers=headers).is_success
    p = client.get(PUBLIC).json()["data"]
    assert p["avatar_decoration"] is None and p["pronouns"] == "they"
    assert {c["sku_id"] for c in p["cosmetics"]} == {"frame", "x"}
    assert client.get(f"/card/{USER_ID}.svg").is_success


def test_claim_artwork_and_reserved_identifiers():
    catalog = BadgeCatalog.default()
    staff = next(d for d in catalog.flags.values() if d.id == "staff")
    tenure = next(d for d in catalog.declarable.values() if d.family == "premium_tenure")
    blocked = [
        BadgeClaim(id="other", name="Discord\u200b STAFF"),
        BadgeClaim(id="STAFF"),
        BadgeClaim(id="decorative", simple_icon=staff.icon_url),
        BadgeClaim(id="other_icon", icon_url=staff.icon_url),
        BadgeClaim(id="premium", icon=tenure.icon_hash),
    ]
    assert not catalog.with_claims([], blocked)
    premium = catalog.with_claims([catalog.premium(2)], blocked)[0]
    assert premium.verified and premium.icon_hash == tenure.icon_hash
    assert premium.icon_source == "user_declared"
    for years in (1, 2):
        age = catalog.account_age(datetime(2020, 1, 1, tzinfo=UTC), datetime(2020 + years, 1, 1, tzinfo=UTC))
        tier = catalog.tiered["account_age"][years - 1]
        assert tier.icon_hash and age.icon_hash == tier.icon_hash and tier.icon_hash in age.icon_url
        claim = BadgeClaim(id="custom", icon_url=tier.icon_url)
        assert catalog.with_claims([], [claim])[0].icon_hash == tier.icon_hash
    legacy = ProfileImport.model_validate({"version": 1, "user_id": USER_ID, "bio": PROFILE["bio"]})
    assert legacy.bio == PROFILE["bio"]


def test_import_display_order_and_six_badges_across_outputs(owner, render_client):
    client, headers = owner
    _, rt = render_client
    ids = ["premium", *(f"badge{i}" for i in range(6)), "hypesquad_house_1", *(f"more{i}" for i in range(4))]
    data = {
        **BASE,
        "badges": [
            *({"id": k, "displayed": True} for k in reversed(ids)),
            {"id": "active_developer", "displayed": False},
            {"id": "extra", "displayed": False},
        ],
        "badge_directory": {"displayed_ids": [*ids, "unowned"], "catalog": [{"id": "unowned"}]},
    }
    assert client.put(IMPORT, json=data, headers=headers).is_success
    badges = client.get(PUBLIC).json()["data"]["badges"]
    assert [b["id"] for b in badges] == ids
    assert badges[7]["verified"] and not badges[2]["verified"]
    registry = rt.emojis()
    for i, b in enumerate(badges):
        registry.set(badge_emoji_name(b["id"], b["icon_hash"]), str(123456789012345678 + i))
    registry.save()
    link = client.get(f"/v1/users/{USER_ID}/component-embed").json()
    row = next(c["content"] for c in link["component"]["components"] if "<:badge_" in c.get("content", ""))
    assert row.count("<:badge_") == 6 and row.endswith(" +6") and "badge_badge5" not in row
    paths = (f"/u/{USER_ID}", f"/embed/{USER_ID}", f"/card/{USER_ID}.svg", f"/widget/{USER_ID}/badges.svg")
    for path in paths:
        res = client.get(path)
        assert res.is_success
        assert res.text.count('class="sc-badge"') == 6 and ">+6</span>" in res.text
        if path.endswith(".svg"):
            ElementTree.fromstring(res.text)
        else:
            assert '<details class="sc-badge-set">' in res.text
    data["badge_directory"]["displayed_ids"] = []
    assert client.put(IMPORT, json=data, headers=headers).is_success
    assert not client.get(PUBLIC).json()["data"]["badges"]


def test_tag_preview_rechecks_registry_without_uploading(owner, render_client):
    client, headers = owner
    _, rt = render_client
    rt.settings.discord_application_id = OTHER_ID
    badge_url = f"{CDN}/guild-tag-badges/{OTHER_ID}/{ICON}.png?size=32"
    data = {**BASE, "clan_badge": {"tag": "Leaf", "guild_id": OTHER_ID, "badge_url": badge_url}}
    assert client.put(IMPORT, json=data, headers=headers).is_success

    def preview():
        return client.post("/api/me/component-preview", json={"version": 1}, headers=headers).json()["data"]

    assert preview()["pending_tag"]
    assert client.get(PUBLIC).json()["data"]["primary_guild"]["badge_url"] == badge_url
    registry = rt.emojis()
    name = guild_tag_emoji_name(OTHER_ID, ICON)
    registry.set(name, "111111111111111111")
    registry.save()
    result = preview()
    assert not result["pending_tag"] and f"<:{name}:111111111111111111> Leaf" in str(result["payload"])
    assert client.put("/api/me/visibility", json={"primary_guild": False}, headers=headers).is_success
    assert "Leaf" not in str(preview())


def test_cosmetic_layers_transparency_motion_and_visibility(owner, render_client):
    client, headers = owner
    _, rt = render_client
    shop = f"{CDN}/media/v1/collectibles-shop/{USER_ID}"
    art = f"{CDN}/assets/content/{'e' * 64}"
    still = f"{CDN}/assets/profile_effects/snow/still.png"
    data = {
        **BASE,
        "profile_frame": {
            "sku_id": USER_ID,
            "inner_width": 1200,
            "overflow_top": 295,
            "overflow_bottom": 206,
            "overflow_horizontal": 41,
            "layers": [
                {"type": "staple", "src": f"{shop}/101/static", "anchor": "top", "order": "front"},
                {"type": "rail", "src": f"{shop}/102/static", "anchor": "center", "order": "back"},
                {"type": "border", "src": f"{shop}/103/static"},
                {"type": "staple", "src": f"{shop.replace(USER_ID, OTHER_ID)}/104/static"},
            ],
        },
        "profile_effect": {
            "sku_id": OTHER_ID,
            "effects": [
                {**LAYER, "z_index": 5, "start": 100, "loop_delay": 50},
                {"src": art, "z_index": 1},
                {"src": f"{CDN}/assets/collectibles/bad.svg"},
            ],
            "still": {"src": still},
        },
    }
    assert client.put(IMPORT, json=data, headers=headers).is_success
    path = f"/embed/{USER_ID}?fragment=1&transparent=1"
    html = client.get(path).text
    assert 'data-sc-transparent="1"' in html and 'class="sc-frame"' in html
    assert "sc-piece--front sc-piece--staple sc-piece--top" in html and "sc-piece--back" in html
    assert "width:322px" in html and "/103/static" in html and "/104/static" not in html
    assert html.index(art) < html.index(LAYER["src"])
    assert "bad.svg" not in html and "1284ms step-end 100ms infinite" in html
    no_motion = client.get(path + "&animate=0").text
    assert still in no_motion and art not in no_motion
    assert shop not in client.get(path + "&widgets=bio").text
    svg = client.get(f"/card/{USER_ID}.svg?transparent=1").text
    assert ElementTree.fromstring(svg).get("width") == "322"
    snapshot = call(client, rt.snapshots.public_snapshot, USER_ID)
    png_html, width = call(client, rt.renderer.png_document, snapshot, rt.renderer.options(transparent=True))
    assert width == 322
    for document in (svg, png_html):
        assert 'class="sc-frame"' in document and 'class="sc-profile-effects"' in document
        assert "data:image/png;base64," in document and CDN not in document
    for gate in ("nameplate", "avatar_decoration"):
        assert client.put("/api/me/visibility", json={gate: False}, headers=headers).is_success
        visible = client.get(path).text
        assert shop in visible and art in visible and still in visible
    assert client.put("/api/me/visibility", json={"profile_effect": False}, headers=headers).is_success
    hidden = client.get(path).text
    assert shop in hidden and art not in hidden and still not in hidden
    assert client.put("/api/me/visibility", json={"profile_frame": False}, headers=headers).is_success
    hidden = client.get(path).text
    assert shop not in hidden and art in hidden and still in hidden
