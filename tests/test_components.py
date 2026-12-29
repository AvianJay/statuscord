import json

import pytest
from fastapi.testclient import TestClient

from core_helpers import USER_ID, call, gateway_presence, seed_user
from statuscord.discord.components import (
    COLLAPSIBLE,
    CONTAINER,
    IS_COMPONENTS_V2,
    MAX_COMPONENTS,
    MAX_TEXT_TOTAL,
    build_presence_components,
    count_components,
    escape_md,
    message_payload,
    text_length,
)
from statuscord.runtime import Runtime


class FakeEmojis:
    def __init__(self, known: dict[str, str]) -> None:
        self.known = known

    def markdown(self, name: str, fallback: str = "") -> str:
        return f"<:{name}:{self.known[name]}>" if name in self.known else fallback


def _snapshot(client: TestClient, runtime: Runtime):  # type: ignore[no-untyped-def]
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    return call(client, runtime.snapshots.public_snapshot, USER_ID)


def test_components_structure(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    components = build_presence_components(snap, profile_url="https://statuscord.com/@phin")
    assert components[0]["type"] == CONTAINER
    button = next(c for c in components[0]["components"] if c["type"] == 1)["components"][0]
    assert button["url"] == f"https://discord.com/users/{USER_ID}"
    assert "label" not in button and button["emoji"]["name"] == "brand_discord"
    assert count_components(components) <= MAX_COMPONENTS and text_length(components) <= MAX_TEXT_TOTAL
    text = json.dumps(components, ensure_ascii=False)
    assert "Phineas" in text and "Listening to Spotify" in text and "Visual Studio Code" in text
    assert "<t:" in text  # Activity timestamps are independent of the removed snapshot footer.
    assert "snapshot" not in text and "self-declared" not in text
    payload = message_payload(components)
    assert payload["flags"] & IS_COMPONENTS_V2 and payload["allowed_mentions"] == {"parse": []}


def test_platform_emojis_and_fallbacks(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    emojis = FakeEmojis({"desktop_online": "111111111111111111", "status_online": "222222222222222222"})
    text = json.dumps(
        build_presence_components(snap, profile_url="https://x.test/u", emojis=emojis), ensure_ascii=False
    )
    assert "<:desktop_online:111111111111111111>" in text
    assert "<:status_online:" not in text  # do not duplicate the registered per-platform status
    # mobile has its own (idle) state and no registered emoji -> unicode fallback for *idle*
    assert "🌙 Mobile" in text


def test_markdown_and_mentions_escaped() -> None:
    out = escape_md("**bold** @everyone <@123> [x](https://evil)")
    assert "**" not in out.replace("\\*", "")
    assert "@everyone" not in out and "<@123>" not in out
    assert "\\[x\\]\\(" in out
    assert "\n" not in escape_md("line1\nline2")


def test_too_many_activities_are_trimmed(client: TestClient, runtime: Runtime) -> None:
    raw = gateway_presence()
    raw["activities"] += [
        {
            "type": 0,
            "name": f"Game {i}",
            "details": "x" * 128,
            "state": "y" * 128,
            "application_id": "1" * 18,
            "assets": {"large_image": "2" * 18},
        }
        for i in range(30)
    ]
    call(client, seed_user, runtime, USER_ID, presence=raw)
    snap = call(client, runtime.snapshots.public_snapshot, USER_ID)
    components = build_presence_components(snap, profile_url="https://x.test/u")
    assert count_components(components) <= MAX_COMPONENTS
    assert text_length(components) <= MAX_TEXT_TOTAL


# --------------------------------------------------------------------------- component embeds
from statuscord.discord.components import (  # noqa: E402
    EMBED_MAX_BYTES,
    build_component_embed,
    component_embed_script,
    encode_inline,
    validate_component_embed,
)


def test_component_embed_is_valid_and_small(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    emojis = FakeEmojis(
        {
            "desktop_online": "111111111111111111",
            "mobile_idle": "333333333333333333",
            "status_online": "222222222222222222",
        }
    )
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin", emojis=emojis)
    assert payload is not None
    assert validate_component_embed(payload) == []
    assert set(payload) == {"component"} and payload["component"]["type"] == CONTAINER
    assert len(encode_inline(payload).encode()) <= EMBED_MAX_BYTES
    text = json.dumps(payload, ensure_ascii=False)

    def components(node):  # type: ignore[no-untyped-def]
        yield node
        for child in [*node.get("components", []), *([node["accessory"]] if "accessory" in node else [])]:
            yield from components(child)

    assert all("id" not in c for c in components(payload["component"]))  # component ids are never emitted
    discord = next(
        c for c in components(payload["component"]) if c.get("url") == f"https://discord.com/users/{USER_ID}"
    )
    assert "label" not in discord
    assert discord["emoji"] == {"id": "1582700814500102294", "name": "brand_discord"}
    assert "<:mobile_idle:333333333333333333>" in text  # mobile keeps its own (idle) state
    # the action row lives inside the single container
    assert (
        payload["component"]["components"][-2]["type"] == 1
        or payload["component"]["components"][-1]["type"] == 1
    )


def test_component_embed_script_cannot_be_broken_out_of(client: TestClient, runtime: Runtime) -> None:
    raw = gateway_presence()
    raw["activities"][0]["state"] = "</script><script>alert(1)</script><!-- x"
    call(client, seed_user, runtime, USER_ID, presence=raw)
    snap = call(client, runtime.snapshots.public_snapshot, USER_ID)
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin")
    assert payload is not None
    html = component_embed_script(payload)
    inner = html[html.index(">") + 1 : html.rindex("</script>")]
    assert "</" not in inner and "<!--" not in inner
    assert json.loads(inner) == payload  # escaping is JSON-transparent


def test_component_embed_degrades_to_fit_budget(client: TestClient, runtime: Runtime) -> None:
    raw = gateway_presence()
    raw["activities"][0]["state"] = "很長的自訂狀態" * 30
    raw["activities"] += [
        {
            "type": 0,
            "name": "遊戲" * 40,
            "details": "細節" * 64,
            "state": "狀態" * 64,
            "application_id": "1" * 18,
            "assets": {"large_image": "2" * 18, "large_text": "替代文字" * 60},
        }
        for _ in range(5)
    ]
    call(client, seed_user, runtime, USER_ID, presence=raw)
    snap = call(client, runtime.snapshots.public_snapshot, USER_ID)
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin")
    assert payload is not None
    assert len(encode_inline(payload).encode()) <= EMBED_MAX_BYTES
    assert validate_component_embed(payload) == []


def test_validator_rejects_bad_payloads() -> None:
    bad = {
        "component": {
            "type": 17,
            "components": [
                {"type": 1, "components": [{"type": 2, "style": 1, "label": "x", "custom_id": "y"}]},
                {"type": 17, "components": []},
                {
                    "type": 9,
                    "components": [],
                    "accessory": {"type": 11, "media": {"url": "attachment://x.png", "width": 1}},
                },
                {"type": 10, "content": "x", "id": 5},
            ],
        }
    }
    errors = " | ".join(validate_component_embed(bad))
    for fragment in ("only link buttons", "disallowed keys", "nested", "thumbnail media", "1-3 text", "ids"):
        assert fragment in errors
    assert validate_component_embed({"component": {"type": 17, "components": []}, "extra": 1})


def test_sync_commands_dry_run_and_apply(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import httpx

    from core_helpers import make_settings
    from statuscord.cli.main import main

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=json.loads(request.content))

    settings = make_settings(
        tmp_path, discord_bot_token="x" * 60, discord_application_id="123456789012345678"
    )
    assert main(["discord", "sync-commands"], settings=settings, transport=httpx.MockTransport(handler)) == 0
    assert requests == []
    assert (
        main(
            ["discord", "sync-commands", "--apply"], settings=settings, transport=httpx.MockTransport(handler)
        )
        == 0
    )
    assert len(requests) == 1 and requests[0].method == "PUT"
    assert requests[0].url.path == "/api/v10/applications/123456789012345678/commands"
    assert {c["name"] for c in json.loads(requests[0].content)} == {"presence", "statuscord"}


# --------------------------------------------------------------------------- collapsibles (bot messages only)


def _with(snap, **profile):  # type: ignore[no-untyped-def]
    return snap.model_copy(update={"profile": snap.profile.model_copy(update=profile)})


def _collapsibles(blocks):  # type: ignore[no-untyped-def]
    return [block for block in blocks if block["type"] == COLLAPSIBLE]


def test_message_collapses_every_activity_after_the_first(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    blocks = build_presence_components(snap, profile_url="https://x.test/u")[0]["components"]
    assert any("**Listening to Spotify**" in str(block) for block in blocks if block["type"] == 9)
    (fold,) = _collapsibles(blocks)
    (item,) = fold["items"]
    assert item["label"] == "Playing Visual Studio Code"
    assert item["description"] == "Editing presence.py"
    assert "expanded" not in item  # closed until the reader opens it
    (section,) = item["components"]
    content = section["components"][0]["content"]
    assert content.startswith("Editing presence.py\n") and "Visual Studio Code" not in content
    assert section["accessory"]["type"] == 11

    # The same profile's link preview keeps both activities open.
    payload = build_component_embed(snap, profile_url="https://x.test/u")
    assert payload is not None and not _collapsibles(payload["component"]["components"])
    assert "**Playing Visual Studio Code**" in json.dumps(payload)


def test_message_with_one_activity_and_short_bio_has_nothing_to_collapse(
    client: TestClient, runtime: Runtime
) -> None:
    raw = gateway_presence()
    raw["activities"] = raw["activities"][:2]
    call(client, seed_user, runtime, USER_ID, presence=raw)
    snap = _with(call(client, runtime.snapshots.public_snapshot, USER_ID), bio="one\ntwo\nthree\nfour\nfive")
    blocks = build_presence_components(snap, profile_url="https://x.test/u")[0]["components"]
    assert not _collapsibles(blocks) and any(b.get("content", "").startswith("one\ntwo") for b in blocks)


def test_long_bio_is_collapsed_without_giving_its_text_away(client: TestClient, runtime: Runtime) -> None:
    for bio in ("||secret||\n" * 6, "雪" * 190):
        snap = _with(_snapshot(client, runtime), bio=bio)
        blocks = build_presence_components(snap, profile_url="https://x.test/u")[0]["components"]
        item = _collapsibles(blocks)[0]["items"][0]
        assert set(item) == {"label", "components"} and item["label"] == "About me"
        assert item["components"][0]["content"].strip() == bio.strip()
        payload = build_component_embed(snap, profile_url="https://x.test/u")
        assert payload is not None and not _collapsibles(payload["component"]["components"])


def test_collapsible_texts_are_plain_and_never_empty(client: TestClient, runtime: Runtime) -> None:
    raw = gateway_presence()
    raw["activities"] = [
        raw["activities"][1],
        {"type": 0, "name": "*Star* [Fox]", "details": "a*b\n" * 60},
        {"type": 0, "name": "N" * 128},  # a detected game: a name and nothing else
    ]
    call(client, seed_user, runtime, USER_ID, presence=raw)
    snap = call(client, runtime.snapshots.public_snapshot, USER_ID)
    components = build_presence_components(snap, profile_url="https://x.test/u")
    fancy, bare = _collapsibles(components[0]["components"])[0]["items"]
    assert fancy["label"] == "Playing *Star* [Fox]"  # labels don't render markdown, so nothing is escaped
    assert fancy["description"].startswith("a*b a*b") and len(fancy["description"]) == 100
    assert "a\\*b" in fancy["components"][0]["content"]
    assert len(bare["label"]) == 100 and "description" not in bare
    assert bare["components"][0]["content"].startswith("**Playing NNN")
    assert validate_component_embed({"component": components[0]}) == []


def test_component_count_follows_discords_rules() -> None:
    text = {"type": 10, "content": "x"}
    fold = {"type": COLLAPSIBLE, "items": [{"label": "a", "components": [text, text]}] * 2}
    menu = {"type": 25, "groups": [{"components": [MENU_ITEM] * 2}, {"components": [MENU_ITEM]}]}
    assert count_components([fold]) == 1 + 4  # items don't count, what they hold does
    assert count_components([{"type": 1, "components": [menu]}]) == 2 + 3  # every menu item counts
    assert count_components([{"type": 9, "components": [text], "accessory": menu}]) == 2 + 4
    assert text_length([fold]) == 4
    full = {"type": 1, "components": [{**menu, "groups": [{"components": [MENU_ITEM] * 8}]}]}
    root = {"type": CONTAINER, "components": [full] * 3 + [text] * 9}
    assert count_components([root]) == 40 and validate_component_embed({"component": root}) == []
    root["components"].append(text)
    assert "41 components (max 40)" in validate_component_embed({"component": root})


MENU_ITEM = {"type": 26, "style": 3, "label": "x", "url": "https://example.org"}
TEXT = {"type": 10, "content": "x"}
FOLD_ITEM = {"label": "x", "components": [TEXT]}


@pytest.mark.parametrize(
    ("block", "problem"),
    [
        ({"type": 24, "items": [FOLD_ITEM] * 10}, None),
        ({"type": 24, "items": [{**FOLD_ITEM, "description": "y", "expanded": True}]}, None),
        ({"type": 1, "components": [{"type": 25, "groups": [{"components": [MENU_ITEM] * 8}]}]}, None),
        ({"type": 1, "components": [{"type": 25, "groups": [{"components": [MENU_ITEM]}] * 8}]}, None),
        ({"type": 24, "items": []}, "1-10 items"),
        ({"type": 24, "items": [FOLD_ITEM] * 11}, "1-10 items"),
        ({"type": 24, "items": [{"label": "x", "components": []}]}, "invalid item"),
        ({"type": 24, "items": [{"components": [TEXT]}]}, "invalid label"),
        ({"type": 24, "items": [{**FOLD_ITEM, "label": "x" * 101}]}, "invalid label"),
        ({"type": 24, "items": [{**FOLD_ITEM, "description": ""}]}, "invalid description"),
        ({"type": 24, "items": [{**FOLD_ITEM, "expanded": 1}]}, "invalid expanded"),
        ({"type": 24, "items": [{**FOLD_ITEM, "title": "x"}]}, "invalid item"),
        (
            {"type": 24, "items": [{**FOLD_ITEM, "components": [{"type": 24, "items": [FOLD_ITEM]}]}]},
            "type 24",
        ),
        ({"type": 25, "groups": [{"components": [MENU_ITEM]}]}, "type 25"),  # needs a row or a section
        ({"type": 1, "components": [MENU_ITEM]}, "type 26"),
        ({"type": 1, "components": [{"type": 25, "groups": []}]}, "1-8 items"),
        (
            {"type": 1, "components": [{"type": 25, "groups": [{"components": [MENU_ITEM] * 5}] * 2}]},
            "menus hold",
        ),
        ({"type": 1, "components": [{"type": 25, "groups": [{"components": [TEXT]}]}]}, "type 10"),
        ({"type": 1, "components": [{"type": 25, "groups": [{"components": [MENU_ITEM]}]}] * 6}, "1-5"),
        *(
            (
                {"type": 1, "components": [{"type": 25, "groups": [{"components": [{**MENU_ITEM, **bad}]}]}]},
                why,
            )
            for bad, why in (
                ({"style": 1}, "only link menu items"),
                ({"custom_id": "x"}, "disallowed keys"),
                ({"label": ""}, "invalid label"),
                ({"description": "x" * 101}, "invalid description"),
                ({"url": "http://example.org"}, "invalid button URL"),
                ({"emoji": {"name": "nope"}}, "unsupported button emoji"),
            )
        ),
    ],
)
def test_validator_knows_collapsibles_and_overflow_menus(block, problem) -> None:  # type: ignore[no-untyped-def]
    errors = validate_component_embed({"component": {"type": CONTAINER, "components": [block]}})
    assert (not errors) if problem is None else any(problem in error for error in errors), errors
