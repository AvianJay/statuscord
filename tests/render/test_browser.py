"""Optional Chromium checks. All HTTP is routed to TestClient or a local image fixture."""

import json
import re
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from core_helpers import USER_ID, call, gateway_presence, login, seed_user
from statuscord.api.webapp import BUILD_DIR_ENV
from statuscord.config import PngBackend
from statuscord.models.customization import ProfileImport

playwright = pytest.importorskip("playwright.sync_api")
WEB_BUILD = Path(__file__).resolve().parents[2] / "web" / "build"
ORIGIN = "http://testserver"


@pytest.fixture
def page(render_client):
    client, rt = render_client
    call(client, seed_user, rt, presence=gateway_presence())
    login(client, rt)
    image = client.get("/static/favicon.svg").content

    def serve(route):
        request = route.request
        url = urlsplit(request.url)
        if url.netloc != "testserver":
            if request.resource_type == "image":
                return route.fulfill(body=image, content_type="image/svg+xml")
            return route.abort()
        headers = {
            k: v
            for k, v in request.headers.items()
            if k in {"content-type", "x-csrf-token", "accept-language"}
        }
        # Keep the offline TestClient login, forwarding only the browser's UI preference.
        cookie = SimpleCookie(request.header_value("cookie") or "").get("statuscord_lang")
        if cookie:
            headers["cookie"] = "; ".join(
                [*(f"{k}={v}" for k, v in client.cookies.items()), f"statuscord_lang={cookie.value}"]
            )
        res = client.request(request.method, request.url, headers=headers, content=request.post_data_buffer)
        route.fulfill(status=res.status_code, headers=dict(res.headers), body=res.content)

    with playwright.sync_playwright() as pw:
        if not Path(pw.chromium.executable_path).is_file():
            pytest.skip("Install Chromium with playwright install chromium")
        browser = pw.chromium.launch()
        try:
            tab = browser.new_page(viewport={"width": 390, "height": 844})
            tab.set_default_timeout(6000)
            tab.route("**/*", serve)
            yield tab
        finally:
            browser.close()


def test_frame_overflow_and_expandable_badge_row(page, render_client):
    client, rt = render_client
    shop = f"https://cdn.discordapp.com/media/v1/collectibles-shop/{USER_ID}"
    glow = "https://cdn.discordapp.com/assets/content/" + "e" * 64
    ids = [f"event{i}" for i in range(12)]
    imported = ProfileImport.model_validate(
        {
            "user_id": USER_ID,
            "version": 2,
            "badges": [{"id": k} for k in ids],
            "badge_directory": {"displayed_ids": ids},
            "profile_frame": {
                "sku_id": USER_ID,
                "inner_width": 1200,
                "overflow_top": 295,
                "overflow_bottom": 206,
                "overflow_horizontal": 41,
                "layers": [
                    {"type": "staple", "anchor": "top", "order": "front", "src": f"{shop}/100/static"},
                    {"type": "staple", "anchor": "bottom", "order": "back", "src": f"{shop}/101/static"},
                ],
            },
            "profile_effect": {
                "sku_id": USER_ID,
                "effects": [{"src": glow}],
                "still": {"src": glow + ".png"},
            },
        }
    )
    call(client, rt.repo.save_extra, USER_ID, imported)
    page.goto(f"{ORIGIN}/embed/{USER_ID}?transparent=1")
    for width in (390, 280):
        page.set_viewport_size({"width": width, "height": 844})
        frame = page.locator(".sc-frame").bounding_box()
        card = page.locator(".sc-card[data-sc-transparent]").bounding_box()
        assert frame["width"] <= width
        assert abs(card["y"] - frame["y"] - card["width"] * 295 / 1200) <= 1
        top = page.locator(".sc-piece--top").bounding_box()
        bottom = page.locator(".sc-piece--bottom").bounding_box()
        assert abs(top["y"] - frame["y"]) < 1 and abs(top["width"] - frame["width"]) < 1
        assert abs(bottom["y"] + bottom["height"] - frame["y"] - frame["height"]) < 1
    assert page.locator(".sc-effect.sc-anim").is_visible()
    assert not page.locator(".sc-effect.sc-still").is_visible()
    page.emulate_media(reduced_motion="reduce")
    assert not page.locator(".sc-effect.sc-anim").is_visible()
    assert page.locator(".sc-effect.sc-still").is_visible()
    assert page.locator(".sc-badge").count() == 6
    page.get_by_text("+6", exact=True).click()
    assert page.locator(".sc-badge-list li:visible").count() == 12
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_github_readme_snippet(page, render_client, monkeypatch):
    client, rt = render_client
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    monkeypatch.setattr(rt.settings, "png_backend", PngBackend.CHROMIUM)
    page.goto(ORIGIN + "/dashboard")
    page.get_by_label("Language", exact=True).select_option("zh-TW")
    page.locator('html[lang="zh-TW"]').wait_for()
    first = page.locator("#integrations .snippets figure").first
    assert "GitHub README" in first.inner_text()
    links = client.get("/api/me").json()["data"]["links"]
    code = first.locator("code").inner_text()
    assert code.endswith(f"]({links['card_png']}?lang=zh-TW)]({links['profile']})")
    assert f"{links['card_svg']}?lang=zh-TW" in page.locator("#integrations").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_studio_preview_and_save(page, render_client, monkeypatch):
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    client, _ = render_client
    page.goto(ORIGIN + "/dashboard")
    page.get_by_role("heading", name="Dashboard", exact=True).wait_for()
    page.goto(ORIGIN + "/studio")
    frame = page.frame_locator('iframe[title="Card preview"]')
    frame.locator('.sc-card[data-layout="profile"]').wait_for()
    page.get_by_label("Card layout").select_option("compact")
    frame.locator('.sc-card[data-layout="compact"]').wait_for()
    assert client.get("/api/me").json()["data"]["card"]["layout"] == "profile"
    page.get_by_role("button", name="Save card").click()
    page.get_by_text("Card saved.", exact=True).wait_for()
    assert client.get("/api/me").json()["data"]["card"]["layout"] == "compact"
    page.get_by_role("tab", name="Image (SVG)").click()
    page.get_by_role("img", name="Card preview").wait_for()
    assert page.get_by_role("img", name="Card preview").evaluate("img => img.naturalWidth") >= 340
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_footer_navigation_across_frontends(page, monkeypatch):
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    footer = page.get_by_role("contentinfo")

    def links():
        return footer.locator("a").evaluate_all("links => links.map(a => [a.textContent, a.href])")

    for path, width in (("/dashboard", 390), ("/studio", 1280)):
        page.set_viewport_size({"width": width, "height": 844})
        page.goto(ORIGIN + path)
        footer.wait_for()
        expected = links()
        assert len(expected) == 5
        assert "Not affiliated with Discord." in footer.inner_text()
        for heading in ("Legal", "Privacy"):
            footer.get_by_role("link", name=heading).click()
            page.get_by_role("heading", name=heading, exact=True).wait_for()
            assert links() == expected
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        ("en", "This Statuscord profile is not public."),
        ("zh-TW", "這個 Statuscord 個人頁面未公開。"),
        ("ja", "この Statuscord プロフィールは非公開です。"),
    ],
)
def test_live_page_clears_card_on_revocation(page, render_client, lang, message):
    client, rt = render_client

    def subscribe(ws):
        def receive(data):
            if json.loads(data).get("op") == 2:
                ws.send(json.dumps({"op": 0, "t": "INIT_STATE", "d": {"user_id": USER_ID}}))
                call(client, rt.set_publication, USER_ID, False)
                ws.send(json.dumps({"op": 0, "t": "PRESENCE_UPDATE", "d": {"user_id": USER_ID}}))

        ws.on_message(receive)
        ws.send(json.dumps({"op": 1, "d": {"heartbeat_interval": 30000}}))

    page.route_web_socket(re.compile(".*"), subscribe)
    page.goto(ORIGIN + f"/@phin?lang={lang}")
    page.get_by_text(message).wait_for()
    assert page.locator(".sc-card, .sc-share").count() == 0


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_dashboard_profile_import_and_link_layout(page, render_client, monkeypatch):
    """Full compiled Svelte + FastAPI + SQLite flow; no Discord network."""
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    client, _ = render_client
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(ORIGIN + "/dashboard")
    imports = page.locator("#import")
    builder = page.locator("#builder")
    preview = builder.get_by_role("article")
    preview.wait_for()
    discord = preview.locator(f'.buttons > span[title="https://discord.com/users/{USER_ID}"]')
    assert discord.locator("img").count() == 1 and not discord.inner_text().strip()
    assert "snapshot" not in preview.inner_text().lower()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.evaluate(
        """[...document.querySelectorAll('.dashboard,.toc,.content,.block,.panel,.preview')]
        .map(el => [el.id, el.classList[0], Math.round(el.getBoundingClientRect().width)])"""
    )
    raw = {
        "version": 1,
        "user_id": USER_ID,
        "bio": "picked locally",
        "pronouns": "not-picked",
        "badges": [{"id": "future", "name": "Game award"}],
    }
    imports.get_by_label("Paste your version 1 or 2 export").fill(json.dumps(raw))
    imports.get_by_text("Review on this device").click()
    save = imports.get_by_role("button", name="Import selected fields")
    assert save.is_disabled()
    assert client.get("/api/me").json()["data"]["profile_import"] is None
    imports.get_by_label("Bio", exact=True).check()
    imports.get_by_label("Badges", exact=True).check()
    save.click()
    preview.get_by_text("picked locally", exact=True).wait_for()
    assert "not-picked" not in preview.inner_text()
    assert "pronouns" not in client.get("/api/me").json()["data"]["profile_import"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1280, "height": 900})
    builder.get_by_label("Custom Markdown").fill(
        "**Hello from the builder**\n\n||hidden||\n[Example](https://example.org)"
    )
    preview.get_by_text("Hello from the builder").wait_for()
    assert preview.locator(".spoiler").inner_text() == "hidden"
    assert preview.locator('.link[title="https://example.org"]').inner_text() == "Example"
    assert not preview.locator("a").count()
    builder.get_by_label("Show avatar with identity").uncheck()
    builder.get_by_label("Follow profile automatically").first.uncheck()
    builder.locator('li[data-id="future"] button[data-action="up"]').click()
    builder.locator('li[data-id="bio"] button[data-action="up"]').click()
    builder.get_by_role("button", name="Save link preview").click()
    builder.get_by_text("Saved", exact=True).wait_for()
    settings = client.get("/api/me").json()["data"]["component_layout"]
    assert settings["avatar"] is False
    assert settings["modules"].index("bio") < settings["modules"].index("badges")
    assert settings["badges"][-1] != "future"
    page.reload()
    preview.get_by_text("Hello from the builder").wait_for()
    builder.get_by_role("button", name="Reset to defaults").click()
    preview.get_by_text("Hello from the builder").wait_for(state="detached")
    layout = {"name": "test.json", "mimeType": "application/json", "buffer": json.dumps(settings).encode()}
    builder.locator("input[type=file]").set_input_files(layout)
    preview.get_by_text("Hello from the builder").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_overflow_menu_in_link_preview(page, render_client, monkeypatch):
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    client, rt = render_client
    accounts = [{"type": "github", "name": f"user{i}"} for i in range(3)]
    imported = ProfileImport.model_validate(
        {"version": 1, "user_id": USER_ID, "connected_accounts": accounts}
    )
    call(client, rt.repo.save_extra, USER_ID, imported)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(ORIGIN + "/dashboard")
    builder = page.locator("#builder")
    preview = builder.get_by_role("article")
    more = preview.get_by_role("button", name="More links")
    tuck = builder.get_by_role("switch", name="Tuck accounts into a menu")
    icons_only = builder.get_by_role("switch", name="Show connected accounts as icon-only buttons")
    direct = preview.locator('.buttons > span[title^="https://github.com/"]')
    direct.first.wait_for()
    assert direct.count() == 3 and not more.count() and icons_only.is_enabled()

    tuck.check()
    more.wait_for()
    assert not direct.count() and icons_only.is_enabled()  # it still styles accounts beyond the menu
    assert more.get_attribute("aria-expanded") == "false" and not preview.locator(".menu").count()
    more.click()
    assert more.get_attribute("aria-expanded") == "true"
    items = preview.locator(".menu li")
    assert [item.get_attribute("title") for item in items.all()] == [
        f"https://github.com/user{i}" for i in range(3)
    ]
    assert "user1" in items.nth(1).inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    more.click()
    assert not items.count()

    builder.get_by_role("button", name="Save link preview").click()
    builder.get_by_text("Saved", exact=True).wait_for()
    assert client.get("/api/me").json()["data"]["component_layout"]["overflow_menu"] is True
    page.reload()
    more.wait_for()
    assert tuck.is_checked() and not errors


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_review_v2_file_and_emojis(page, render_client, monkeypatch):
    from statuscord.assets.emoji import badge_emoji_name

    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    client, rt = render_client
    registry = rt.emojis()
    registry.set("desktop_online", "111111111111111111")
    registry.set(badge_emoji_name("sample", "a" * 32), "222222222222222222")
    registry.save()
    page.goto(ORIGIN + "/dashboard")
    imports = page.locator("#import")
    raw = {
        "version": 2,
        "profile": {"id": USER_ID, "bio": "**New bio**\n||two||", "pronouns": "not shared"},
        "badges": [{"id": "sample", "icon": "a" * 32, "displayed": True}],
        "profile_effect": {"id": "42", "sku_id": "1234"},
        "connections": [{"type": "github", "name": "first"}, {"type": "github", "name": "second"}],
        "badge_directory": {"catalog": [{"id": "unearned"}]},
    }
    imports.locator("input[type=file]").set_input_files(
        {"name": "v2.json", "mimeType": "application/json", "buffer": json.dumps(raw).encode()}
    )
    for label in ("Bio", "Badges", "Profile effect", "Public connections"):
        imports.get_by_label(label, exact=True).check()
    imports.get_by_label("Exclude item 2", exact=True).check()
    imports.get_by_role("button", name="Import selected fields").click()
    preview = page.locator("#builder article")
    preview.get_by_text("New bio", exact=True).wait_for()
    assert preview.locator(".spoiler").inner_text() == "two"
    for ident in ("111111111111111111", "222222222222222222"):
        assert preview.locator(f'img[src*="{ident}"]').count() == 1
    saved = client.get("/api/me").json()["data"]["profile_import"]
    assert saved["profile_effect"]["sku_id"] == "1234"
    assert "pronouns" not in saved["profile"] and "badge_directory" not in saved
    assert [row["name"] for row in saved["connections"]] == ["first"]


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
def test_import_select_all_and_slug_prefix_on_phones(page, render_client, monkeypatch):
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    client, _ = render_client
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_viewport_size({"width": 320, "height": 844})
    page.goto(ORIGIN + "/dashboard")

    # The host prefix must not shrink while there is room, and must keep "/@" beside the input.
    prefix = page.locator("#slug .prefix")
    geometry = """el => {
        const box = el.getBoundingClientRect(), text = el.querySelector('bdi').getBoundingClientRect();
        const input = el.parentElement.querySelector('input').getBoundingClientRect();
        return {clipped: el.scrollWidth > el.clientWidth, right: text.right - box.right, input: input.width};
    }"""
    fits = prefix.evaluate(geometry)
    assert prefix.inner_text() == "testserver/@" and not fits["clipped"] and abs(fits["right"]) <= 1, fits
    prefix.locator("bdi").evaluate("el => el.textContent = 'a-very-long-self-hosted-subdomain.example.org/@'")
    long = prefix.evaluate(geometry)
    assert long["clipped"] and abs(long["right"]) <= 1 and long["input"] >= 60, long

    imports = page.locator("#import")
    raw = {
        "version": 1,
        "user_id": USER_ID,
        "bio": "all of it",
        "pronouns": "they/them",
        "badges": [{"id": "future", "name": "Game award"}],
    }
    imports.get_by_label("Paste your version 1 or 2 export").fill(json.dumps(raw))
    imports.get_by_text("Review on this device").click()
    everything = imports.get_by_label("Select all", exact=True)
    fields = [imports.get_by_label(name, exact=True) for name in ("Bio", "Pronouns", "Badges")]
    save = imports.get_by_role("button", name="Import selected fields")
    everything.check()
    assert all(field.is_checked() for field in fields) and save.is_enabled()
    fields[1].uncheck()
    assert not everything.is_checked() and everything.evaluate("el => el.indeterminate")
    everything.check()
    assert fields[1].is_checked() and not everything.evaluate("el => el.indeterminate")
    everything.uncheck()
    assert not any(field.is_checked() for field in fields) and save.is_disabled()
    everything.check()
    save.click()
    page.locator("#builder article").get_by_text("all of it", exact=True).wait_for()
    saved = client.get("/api/me").json()["data"]["profile_import"]
    assert saved["pronouns"] == "they/them" and [b["id"] for b in saved["badges"]] == ["future"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


@pytest.mark.skipif(not (WEB_BUILD / "200.html").is_file(), reason="Build the dashboard with npm run build")
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_language_switch_across_frontends(page, monkeypatch, width):
    """An explicit choice persists, but a shared URL does not overwrite it or discard edits."""
    monkeypatch.setenv(BUILD_DIR_ENV, str(WEB_BUILD))
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_viewport_size({"width": width, "height": 844})
    page.goto(ORIGIN + "/?lang=ja")
    page.get_by_label("言語", exact=True).select_option("zh-TW")
    page.locator('html[lang="zh-TW"]').wait_for()
    assert "statuscord_lang=zh-TW" in page.evaluate("document.cookie")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.goto(ORIGIN + "/dashboard")
    page.get_by_role("heading", name="控制台", exact=True).wait_for()
    draft = page.locator("#component-text")
    draft.fill("Keep my unsaved Markdown")
    page.get_by_label("語言", exact=True).select_option("ja")
    page.get_by_role("heading", name="ダッシュボード", exact=True).wait_for()
    page.locator('html[lang="ja"]').wait_for()
    page.locator('#builder li[data-id="banner"]').get_by_text("バナー", exact=True).wait_for()
    assert draft.input_value() == "Keep my unsaved Markdown"
    assert "?lang=ja" in page.locator("#integrations").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.goto(ORIGIN + "/legal?lang=en")
    page.get_by_role("heading", name="Legal", exact=True).wait_for()
    assert "statuscord_lang=ja" in page.evaluate("document.cookie")
    page.goto(ORIGIN + "/privacy")
    page.locator('html[lang="ja"]').wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.goto(ORIGIN + "/studio")
    page.get_by_label("カードのレイアウト").select_option("compact")
    frame = page.frame_locator('iframe[title="カードのプレビュー"]')
    frame.locator('html[lang="ja"] .sc-card[data-layout="compact"]').wait_for()
    page.get_by_label("言語", exact=True).select_option("zh-TW")
    frame = page.frame_locator('iframe[title="卡片預覽"]')
    frame.locator('html[lang="zh-TW"] .sc-card[data-layout="compact"]').wait_for()
    assert page.get_by_label("卡片版面").input_value() == "compact"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
