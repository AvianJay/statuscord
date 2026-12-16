import json

from fastapi.testclient import TestClient

from core_helpers import USER_ID, call, gateway_presence, seed_user
from statuscord.discord.components import (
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
    assert discord["emoji"] == {"id": "1582700814500102294", "name": "brand_discord", "animated": False}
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
