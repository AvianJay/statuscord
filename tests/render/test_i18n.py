"""Language negotiation, translation parity and locale isolation across render surfaces."""

import re
from html import unescape
from string import Formatter
from xml.etree import ElementTree

import pytest

from core_helpers import USER_ID, call, gateway_presence, login, seed_user
from statuscord.render.i18n import CATALOGS, COOKIE, LANGUAGES, Translator, negotiate, supported


def test_catalog_parity_and_interpolation():
    def fields(text):
        return sorted(key for _, key, _, _ in Formatter().parse(text) if key)

    assert set(CATALOGS) == {"en", "zh-TW", "ja"}
    for lang, catalog in CATALOGS.items():
        assert catalog.keys() == CATALOGS["en"].keys()
        for key, text in catalog.items():
            assert text.strip() and fields(text) == fields(CATALOGS["en"][key]), (lang, key)
        assert "<script" not in Translator(lang).rich("privacy.intro", dashboard="<script>")  # type: ignore[arg-type]


def test_supported_language_tags_and_weights():
    assert supported("zh-Hant-TW") == supported("ZH_hk") == "zh-TW"
    assert supported("ja-JP") == "ja"
    assert supported("zhnotalanguage") is None
    assert negotiate("fr, en;q=0.2, zh-Hant;q=0.8, ja;q=0.7") == "zh-TW"
    assert negotiate("ja-JP;q=0.5, en;q=0.5") == "ja"
    assert negotiate("ja;q=0, zh;q=1.1, bad, *") == "en"


def test_preference_precedence_and_fallback(render_client):
    client, _ = render_client
    client.headers["accept-language"] = "de, zh-Hant;q=0.8, en;q=0.3"
    assert "使用 Discord 登入" in client.get("/").text
    client.cookies.set(COOKIE, "ja")
    assert client.get("/").headers["content-language"] == "ja"
    override = client.get("/?lang=en")
    assert override.headers["content-language"] == "en" and "set-cookie" not in override.headers
    attack = client.get("/", params={"lang": 'ja"><script>alert(1)</script>'})
    assert attack.headers["content-language"] == "ja" and "alert(1)" not in attack.text
    client.cookies.set(COOKIE, "invalid")
    assert client.get("/").headers["content-language"] == "zh-TW"
    client.headers["accept-language"] = "de"
    assert client.get("/").headers["content-language"] == "en"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_localized_pages_and_privacy_boundaries(render_client, lang):
    client, rt = render_client
    call(client, seed_user, rt, presence=gateway_presence())
    t = Translator(lang)
    for path in ("/", "/@phin", "/legal", "/privacy", "/@notfound"):
        page = client.get(path, params={"lang": lang})
        assert page.status_code == (404 if path == "/@notfound" else 200)
        assert page.headers["content-language"] == lang
        assert {"accept-language", "cookie"} <= set(page.headers["vary"].lower().split(", "))
        assert f'<html lang="{lang}">' in page.text
        assert f'aria-label="{t("nav.language")}"' in page.text
        assert page.text.count(t("footer.unaffiliated")) == 1
        if path == "/legal":
            assert t("legal.artTitle") in page.text
            assert all(s in page.text for s in ("Vencord", "Google LLC", "/NOTICE", "/LICENSE", "Apache"))
        elif path == "/privacy":
            assert t("privacy.stopLabel") in page.text and t("privacy.language") in page.text
        elif path == "/@notfound":
            assert t("notfound.lead") in page.text

    headers = {"X-CSRF-Token": login(client, rt)}
    for fmt in ("html", "svg"):
        draft = {"format": fmt, "profile": {"display_name": "Online <Jay>"}}
        preview = client.post("/api/me/preview", params={"lang": lang}, json=draft, headers=headers)
        assert preview.status_code == 200 and preview.headers["cache-control"] == "no-store"
        assert preview.headers["content-language"] == lang
        assert f'lang="{lang}"' in preview.text and "Online &lt;Jay&gt;" in preview.text
        assert t("status.online") in preview.text
    assert "Online &lt;Jay&gt;" not in client.get("/@phin").text


def test_live_fragments_and_render_cache_are_language_specific(render_client):
    client, rt = render_client
    call(client, seed_user, rt, presence=gateway_presence())
    client.cookies.set(COOKIE, "ja")
    client.headers["accept-language"] = "zh-TW"
    for lang, label in (("ja", "オンライン"), ("zh-TW", "線上"), ("en", "Online")):
        profile = client.get(f"/@phin?lang={lang}&theme=terminal").text
        url = unescape(re.search(r'data-fragment-url="([^"]+)"', profile)[1])
        assert f"lang={lang}" in url
        fragment = client.get(url)
        assert fragment.headers["content-language"] == lang and 'data-theme="terminal"' in fragment.text
        assert label in fragment.text and "Visual Studio Code" in fragment.text
        widget = client.get(f"/widget/{USER_ID}/status.html?lang={lang}")
        assert label in widget.text
        for image in (f"/card/{USER_ID}.svg", f"/badge/{USER_ID}.svg", f"/widget/{USER_ID}/status.svg"):
            # Unparameterized static URLs remain English, regardless of cookies and headers.
            response = client.get(image, params={} if lang == "en" else {"lang": lang})
            assert response.status_code == 200 and response.headers["content-language"] == lang
            assert label in response.text
            root = ElementTree.fromstring(response.content)  # noqa: S314 - our local renderer
            assert root.get("lang") == lang
    for path in (f"/v1/users/{USER_ID}", f"/v1/users/{USER_ID}/component-embed"):
        assert client.get(path + "?lang=ja").json() == client.get(path + "?lang=en").json()
