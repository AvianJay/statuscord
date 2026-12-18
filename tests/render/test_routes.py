"""Public renderers, Discord discovery, and private Studio drafts against an offline runtime."""

import json
import re
from html import unescape
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

import pytest

from core_helpers import USER_ID, call, gateway_presence, login, seed_user
from statuscord.assets.icons import PLATFORM_ICONS, STATUS_COLORS
from statuscord.discord.components import EMBED_MAX_BYTES, validate_component_embed
from statuscord.models import AvatarDecoration, Nameplate, Status
from statuscord.render.engine import STANDALONE_WIDGETS
from statuscord.render.viewmodel import build_view


@pytest.fixture
def public(render_client):
    client, rt = render_client
    call(client, seed_user, rt, presence=gateway_presence())
    return client, rt


def _svg(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    # Only parse markup produced in-process from our fixture, never a downloaded document.
    root = ElementTree.fromstring(response.content)  # noqa: S314
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert not root.findall(".//{*}script")
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("img", "image"):
            assert (el.get("src") or el.get("href")).startswith("data:image/")
    return root


def _fragment_url(html):
    return unescape(re.search(r'data-fragment-url="([^"]+)"', html)[1])


def test_public_information_and_footer(public):
    client, _ = public
    expected = [
        ("/", "Statuscord"),
        ("https://github.com/AvianJay/statuscord", "GitHub"),
        ("/docs", "API"),
        ("/privacy", "Privacy"),
        ("/legal", "Legal"),
    ]
    for path in ("/", "/legal", "/privacy", "/@phin", f"/u/{USER_ID}", "/@missing"):
        response = client.get(path)
        assert response.status_code == (404 if path == "/@missing" else 200)
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        html = response.text
        assert html.count("<footer") == html.count("Not affiliated with Discord.") == 1
        footer = html.split("<footer")[1].split("</footer>")[0]
        assert re.findall(r'<a href="([^"]+)">([^<]+)</a>', footer) == expected
        assert ("trademarks" in html) == (path == "/legal")
        if path == "/legal":
            for ref in ("/blob/main/LICENSE", "/blob/main/NOTICE", "/blob/main/LICENSES/Apache-2.0.txt"):
                assert 'href="https://github.com/AvianJay/statuscord' + ref + '"' in html
            assert "Google LLC" in html and "Vencord" in html
        if path == "/privacy":
            assert "Stop publishing" in html and "cached copies" in html
    assert client.get("/docs").status_code == 200


def test_profile_sources_stay_with_the_fields(public):
    client, rt = public
    profile = {
        "display_name": "Jay",
        "bio": "Building things",
        "pronouns": "they/them",
        "links": [{"label": "Site", "url": "https://example.com"}],
        "declared_badges": ["quest_completed"],
        "show_account_age_badge": True,
    }
    headers = {"X-CSRF-Token": login(client, rt)}
    assert client.put("/api/me/profile", json=profile, headers=headers).status_code == 200
    for path in ("/@phin", f"/embed/{USER_ID}", f"/card/{USER_ID}.svg"):
        html = client.get(path, params={"widgets": "header,badges,bio,links"}).text
        assert "Jay" in html and "Discord username" in html
        assert "Building things" in html and "they/them" in html and "https://example.com" in html
        assert "set on Statuscord" not in html and "user-provided" not in html
        assert 'data-source="discord_public_flags" data-verified="true"' in html
        assert 'data-source="user_declared" data-verified="false"' in html
        assert "self-declared" not in html.lower() and "sc-badge--" not in html
        assert 'data-source="derived" data-verified="false"' in html
    preview = client.get(f"/v1/users/{USER_ID}/component-embed").text
    assert all(note not in preview for note in ("calculated", "self-declared", "snapshot", "user-set"))


def test_nameplate_preserved_but_never_used_by_card(engine, snapshot_factory):
    plate = Nameplate(
        asset="nameplates/flowers/",
        static_url="https://cdn.discordapp.com/assets/collectibles/nameplates/flowers/static.png",
    )
    decoration = AvatarDecoration(
        asset="flowers",
        url="https://cdn.discordapp.com/avatar-decoration-presets/flowers.png",
    )
    snap = snapshot_factory(profile={"nameplate": plate, "avatar_decoration": decoration})
    vm = build_view(snap)
    for layout in ("profile", "compact"):
        html = engine.card_fragment(vm, engine.options(layout=layout))
        assert "sc-nameplate" not in html and plate.static_url not in html
        assert "sc-deco" in html
    assert snap.profile.nameplate == plate
    assert plate.static_url not in vm.image_urls(animate=True)


def test_decoration_has_the_status_cut_out(engine, snapshot_factory):
    """Like Discord, the decoration is cut where the status indicator sits (desktop circle, mobile rect)."""
    decoration = AvatarDecoration(
        asset="ring", url="https://cdn.discordapp.com/avatar-decoration-presets/ring.png"
    )
    snap = snapshot_factory(profile={"avatar_decoration": decoration})
    html = str(engine.card_fragment(build_view(snap), engine.options(animate=False)))
    deco = re.search(r'<svg[^>]*class="sc-deco".*?</svg>', html, re.S)[0]
    assert '<mask id="sc-deco-mask-r"' in deco and '<circle cx="85" cy="85" r="17.5" fill="#000"/>' in deco
    assert '<g mask="url(#sc-deco-mask-r)"><image class="sc-deco-img"' in deco
    mobile = snapshot_factory(
        profile={"avatar_decoration": decoration},
        presence={"platforms": {"mobile": Status.ONLINE}, "status": Status.ONLINE},
    )
    html = str(engine.card_fragment(build_view(mobile), engine.options(animate=False)))
    deco = re.search(r'<svg[^>]*class="sc-deco".*?</svg>', html, re.S)[0]
    assert '<rect x="67.5" y="57.5" width="35" height="45" rx="10" fill="#000"/>' in deco
    # Animated decorations keep a still variant for reduced motion, both under the same mask.
    animated = str(engine.card_fragment(build_view(snap), engine.options(animate=True)))
    deco = re.search(r'<svg[^>]*class="sc-deco".*?</svg>', animated, re.S)[0]
    assert 'class="sc-anim"' in deco and 'class="sc-still"' in deco and "passthrough=false" in deco


def test_bio_markdown_preserves_lines_in_card(engine, snapshot_factory):
    bio = "**Title**\n\n\n||Hidden||\n[Site](https://example.org/a_(b))\n[no](javascript:alert(1))"
    vm = build_view(snapshot_factory(profile={"bio": bio}))
    html = engine.card_fragment(vm, engine.options())
    assert '<strong>Title</strong>\n\n\n<span class="sc-spoiler"' in html
    assert 'href="https://example.org/a_(b)"' in html and 'href="javascript:' not in html


def test_discovery_only_on_public_profile_pages(public):
    client, rt = public
    headers = {"X-CSRF-Token": login(client, rt)}
    profile = {"display_name": 'Mia & "Jay" </script>', "bio": "Building **Statuscord**"}
    assert client.put("/api/me/profile", json=profile, headers=headers).status_code == 200
    for path in ("/@phin", f"/u/{USER_ID}"):
        response = client.get(path)
        assert response.status_code == 200
        head = response.text.split("</head>")[0]
        assert '<meta property="og:url" content="http://testserver/@phin"' in head
        assert '<meta property="og:image"' in head
        assert '<link rel="alternate" type="application/json+oembed"' in head
        assert 'title="Mia &amp; &quot;Jay&quot; &lt;/script&gt;"' in head
        scripts = re.findall(r'<script id="discord:component-embed" [^>]*>(.*?)</script>', head, re.S)
        assert len(scripts) == 1 and len(scripts[0].encode()) <= EMBED_MAX_BYTES
        payload = json.loads(scripts[0])
        assert validate_component_embed(payload) == []
        assert payload["component"]["type"] == 17
        assert "Visual Studio Code" in scripts[0]
        assert response.headers["x-frame-options"] == "DENY"
        assert "full=1" in _fragment_url(response.text)
    assert "discord:component-embed" not in client.get(f"/embed/{USER_ID}").text


def test_rendered_outputs_follow_visibility_and_revocation(public):
    client, rt = public
    paths = [
        "/@phin",
        f"/u/{USER_ID}",
        f"/embed/{USER_ID}?fragment=1",
        f"/card/{USER_ID}.svg",
        f"/widget/{USER_ID}/activity.html",
        f"/widget/{USER_ID}/spotify.svg",
        f"/badge/{USER_ID}.svg",
        f"/v1/users/{USER_ID}/component-embed",
        "/oembed?url=http://testserver/@phin",
    ]
    assert "Let Go" in client.get(paths[3]).text
    headers = {"X-CSRF-Token": login(client, rt)}
    vis = {"spotify": False, "activities": False, "custom_status": False}
    assert client.put("/api/me/visibility", json=vis, headers=headers).status_code == 200
    for path in paths:
        res = client.get(path)
        assert res.status_code == 200
        assert "Let Go" not in res.text
        assert "Visual Studio Code" not in res.text
        assert "building statuscord" not in res.text
    call(client, rt.set_publication, USER_ID, False)
    for path in paths:
        res = client.get(path)
        assert res.status_code == 404
        assert "Phineas" not in res.text
        assert "discord:component-embed" not in res.text


def test_embed_and_widgets(public):
    client, _ = public
    response = client.get(f"/embed/{USER_ID}?theme=terminal&full=1&widgets=header,platforms")
    assert "<footer" not in response.text and "Not affiliated" not in response.text
    assert "x-frame-options" not in response.headers
    assert "frame-ancestors *" in response.headers["content-security-policy"]
    url = _fragment_url(response.text)
    args = parse_qs(urlsplit(url).query)
    assert args["full"] == ["1"] and args["theme"] == ["terminal"]
    fragment = client.get(url).text
    assert "<footer" not in fragment
    assert 'data-theme="terminal"' in fragment
    assert "Desktop: Online" in fragment and "Mobile: Idle" in fragment
    assert "Visual Studio Code" not in fragment
    for widget in STANDALONE_WIDGETS:
        base = f"/widget/{USER_ID}/{widget}"
        page = client.get(base + ".html")
        assert page.status_code == 200 and "x-frame-options" not in page.headers
        fragment = client.get(_fragment_url(page.text)).text
        assert f"sc-widget--{widget}" in fragment
        svg = client.get(base + ".svg")
        _svg(svg)
        for body in (page.text, fragment, svg.text):
            assert "<footer" not in body and "Not affiliated" not in body
    assert client.get(f"/widget/{USER_ID}/missing.svg").status_code == 404
    for path in ("/embed/missing", "/widget/missing/status.html"):
        missing = client.get(path)
        assert missing.status_code == 404 and "<footer" not in missing.text


def test_live_refresh_follows_studio_except_explicit_overrides(public):
    client, rt = public
    auto = _fragment_url(client.get("/@phin").text)
    pinned = _fragment_url(client.get(f"/embed/{USER_ID}?theme=pixel").text)
    headers = {"X-CSRF-Token": login(client, rt)}
    card = {"theme": "terminal", "layout": "compact", "widgets": ["header", "platforms"]}
    assert client.put("/api/me/card", json=card, headers=headers).status_code == 200
    for url, theme in ((auto, "terminal"), (pinned, "pixel")):
        fragment = client.get(url).text
        assert f'data-theme="{theme}"' in fragment
        assert 'data-layout="compact"' in fragment
        assert "Mobile: Idle" in fragment and "Visual Studio Code" not in fragment


def test_registry_viewports_and_per_device_colors(public):
    client, rt = public
    badge = _svg(client.get(f"/badge/{USER_ID}.svg"))
    devices = badge.findall("{*}svg")
    assert [el.get("viewBox") for el in devices] == [
        PLATFORM_ICONS["desktop"].view_box,
        PLATFORM_ICONS["mobile"].view_box,
    ]
    assert [el.get("fill") for el in devices] == [STATUS_COLORS["online"], STATUS_COLORS["idle"]]
    call(client, rt.collector.handle_presence, gateway_presence(client_status={"mobile": "online"}))
    avatar = _svg(client.get(f"/widget/{USER_ID}/avatar.svg"))
    phone = avatar.find('.//{*}svg[@class="sc-status-layer sc-st--online"]/{*}svg')
    assert phone is not None and phone.get("viewBox") == PLATFORM_ICONS["mobile"].view_box


def test_all_themes_and_layouts_are_valid_xhtml(public):
    client, rt = public
    for theme in rt.renderer.theme_summaries():
        for layout in theme["layouts"]:
            opts = {"theme": theme["id"], "layout": layout}
            result = client.get(f"/card/{USER_ID}.svg", params=opts)
            root = _svg(result)
            assert root.find(".//{*}footer") is None
            assert f'data-theme="{theme["id"]}"' in result.text
            assert f'data-layout="{layout}"' in result.text
            assert root.find(".//{*}image") is not None
            assert int(root.get("width")) >= 240 and int(root.get("height")) > 100
    _svg(client.get(f"/badge/{USER_ID}.svg", params={"label": "ART & DEV"}))
    assert client.get(f"/card/{USER_ID}.png").status_code == 503


def test_private_studio_preview_does_not_save_or_publish(render_client):
    client, rt = render_client
    call(client, seed_user, rt, public=False)
    headers = {"X-CSRF-Token": login(client, rt)}
    draft = {
        "card": {"theme": "minimal", "tokens": {"width": "310px"}},
        "profile": {"bio": "Draft **bio**!", "display_name": "Draft & Co"},
    }
    assert client.post("/api/me/preview", json=draft).status_code == 403
    for fmt in ("html", "svg"):
        res = client.post("/api/me/preview", json={**draft, "format": fmt}, headers=headers)
        assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
        assert "Draft &amp; Co" in res.text and 'data-theme="minimal"' in res.text
        assert "--sc-width:310px" in res.text
        assert "<footer" not in res.text
        if fmt == "svg":
            _svg(res)
        else:
            assert "sandbox" in res.headers["content-security-policy"]
            assert "discord:component-embed" not in res.text
    me = client.get("/api/me").json()["data"]
    assert not me["public"] and not me["profile"]["bio"]
    assert me["card"]["theme"] == "discord-dark"
    assert client.get("/@phin").status_code == 404
    invalid = {"tokens": {"width": "900px"}}
    for path, body in (("/api/me/preview", {"card": invalid}), ("/api/me/card", invalid)):
        method = client.post if "preview" in path else client.put
        assert method(path, json=body, headers=headers).status_code == 400


def test_static_assets_and_home(render_client):
    client, rt = render_client
    assert client.get("/").status_code == 200
    for name in ("card.css", "page.css", "favicon.svg", "live.js"):
        url = rt.renderer.static_url(name)
        res = client.get(url)
        assert res.status_code == 200 and "immutable" in res.headers["cache-control"]
        assert client.get(url, headers={"If-None-Match": res.headers["etag"]}).status_code == 304


def test_profile_share_without_png(public):
    client, _ = public
    share = client.get("/@phin").text.split('<aside class="sc-share"')[1].split("</aside>")[0]
    assert f'/card/{USER_ID}.svg"' in share
    assert ".png" not in share
    assert "GitHub" not in share


@pytest.mark.parametrize("lang", ["en", "zh-TW", "ja"])
def test_profile_share_recommends_localized_png_for_github(png_client, lang):
    client, rt = png_client
    call(client, seed_user, rt, presence=gateway_presence())
    html = client.get(f"/@phin?lang={lang}").text
    share = html.split('<aside class="sc-share"')[1].split("</aside>")[0]
    suffix = "" if lang == "en" else f"?lang={lang}"
    png = f'/card/{USER_ID}.png{suffix}"'
    svg = f'/card/{USER_ID}.svg{suffix}"'
    assert share.index(png) < share.index("GitHub") < share.index(svg)


def test_png_with_chromium(png_client):
    pytest.importorskip("playwright.async_api")
    client, rt = png_client
    call(client, seed_user, rt, presence=gateway_presence())
    assert f"/card/{USER_ID}.png" in client.get("/@phin").text.split("</head>")[0]
    res = client.get(f"/card/{USER_ID}.png")
    if res.status_code == 503 and rt.renderer.png._failed:
        pytest.skip("Chromium could not launch; install with playwright install chromium")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"
    assert res.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert int.from_bytes(res.content[16:20], "big") == 600
    assert int.from_bytes(res.content[20:24], "big") > 600
    for lang in ("zh-TW", "ja"):
        url = f"/card/{USER_ID}.png?lang={lang}"
        assert url in client.get(f"/@phin?lang={lang}").text.split("</head>")[0]
        localized = client.get(url)
        assert localized.headers["content-language"] == lang
        assert localized.content.startswith(b"\x89PNG") and localized.content != res.content
