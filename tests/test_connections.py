"""Connected accounts -> safe profile links and Components V2 link buttons with brand emojis."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from core_helpers import USER_ID, call, gateway_presence, seed_user
from statuscord.discord.components import (
    ACTION_ROW,
    BUTTON,
    CONTAINER,
    build_component_embed,
    build_presence_components,
    validate_component_embed,
)
from statuscord.discord.connections import connection_url
from statuscord.models.customization import Account, EmbedLayout
from statuscord.runtime import Runtime


@pytest.mark.parametrize(
    ("ctype", "name", "account_id", "url"),
    [
        ("github", "octocat", None, "https://github.com/octocat"),
        ("twitch", "some_streamer", None, "https://www.twitch.tv/some_streamer"),
        ("twitter", "@example", None, "https://x.com/example"),
        ("reddit", "spez", None, "https://www.reddit.com/user/spez"),
        ("bluesky", "alice.bsky.social", None, "https://bsky.app/profile/alice.bsky.social"),
        ("bluesky", "alice", "did:plc:abc123", "https://bsky.app/profile/did:plc:abc123"),
        ("mastodon", "@alice@mastodon.social", None, "https://mastodon.social/@alice"),
        ("domain", "Example.COM", None, "https://example.com"),
        (
            "steam",
            "Persona Name",
            "76561197960287930",
            "https://steamcommunity.com/profiles/76561197960287930",
        ),
        (
            "youtube",
            "My Channel",
            "UC_x5XG1OV2P6uZZ5FSM9Ttw",
            "https://www.youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw",
        ),
        ("roblox", "builder", "156", "https://www.roblox.com/users/156/profile"),
        # Not derivable or unsafe -> no link.
        ("steam", "Persona Name", None, None),
        ("playstation", "psn_name", None, None),
        ("github", "evil/../../x", None, None),
        ("domain", "javascript:alert(1)", None, None),
        ("domain", "localhost", None, None),
        ("twitter", "a b", None, None),
        ("mastodon", "alice@evil.test/x?y", None, None),
        ("youtube", "chan", "https://evil.test", None),
        ("unknown", "x", None, None),
    ],
)
def test_connection_urls(ctype: str, name: str, account_id: str | None, url: str | None) -> None:
    assert connection_url(ctype, name, account_id) == url


class Emojis:
    known = {"brand_github": "1500000000000000001", "brand_steam": "1500000000000000002"}

    def markdown(self, name: str, fallback: str = "") -> str:
        return f"<:{name}:{self.known[name]}>" if name in self.known else fallback

    def component_emoji(self, name: str):  # type: ignore[no-untyped-def]
        return {"id": self.known[name], "name": name, "animated": False} if name in self.known else None


ACCOUNTS = [
    Account(type="github", name="octocat"),
    Account(type="twitch", name="some_streamer"),
    Account(type="steam", name="Persona"),  # no public ID -> text line, not a button
    Account(type="github", name="octocat"),  # duplicate link -> once
]


def _snapshot(client: TestClient, runtime: Runtime, accounts=ACCOUNTS):  # type: ignore[no-untyped-def]
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    snap = call(client, runtime.snapshots.public_snapshot, USER_ID)
    profile = snap.profile.model_copy(update={"connected_accounts": accounts})
    return snap.model_copy(update={"profile": profile})


def _buttons(tree):  # type: ignore[no-untyped-def]
    found = []

    def walk(items):  # type: ignore[no-untyped-def]
        for item in items:
            if item.get("type") == BUTTON:
                found.append(item)
            walk(item.get("components", []))

    walk(tree)
    return found


def test_message_has_connection_buttons_at_the_bottom(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    components = build_presence_components(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    container = components[0]
    assert container["type"] == CONTAINER
    body = container["components"]
    rows = [i for i, c in enumerate(body) if c["type"] == ACTION_ROW]
    assert rows and rows[-1] == len(body) - 1
    buttons = body[rows[-1]]["components"]
    assert [b["url"] for b in buttons] == [
        "https://github.com/octocat",
        "https://www.twitch.tv/some_streamer",
    ]
    assert buttons[0]["emoji"] == {"id": "1500000000000000001", "name": "brand_github", "animated": False}
    assert buttons[0]["label"] == "octocat"
    assert "emoji" not in buttons[1] and buttons[1]["label"] == "Twitch: some_streamer"  # no emoji registered
    text = json.dumps(components, ensure_ascii=False)
    assert "<:brand_steam:1500000000000000002> Persona" in text


def test_component_embed_connections_module(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime)
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    assert payload is not None and validate_component_embed(payload) == []
    blocks = payload["component"]["components"]
    last = blocks[-1]
    assert last["type"] == ACTION_ROW  # connections are the bottom module by default
    assert [b["url"] for b in last["components"]][:2] == [
        "https://github.com/octocat",
        "https://www.twitch.tv/some_streamer",
    ]
    assert EmbedLayout().modules[-1] == "connections"


def test_hidden_links_hide_connections(client: TestClient, runtime: Runtime) -> None:
    from statuscord.models import Visibility
    from statuscord.privacy.visibility import filter_profile

    snap = _snapshot(client, runtime)
    hidden = filter_profile(snap.profile, Visibility(links=False))
    assert hidden.connected_accounts == []


def test_many_connections_stay_within_limits(client: TestClient, runtime: Runtime) -> None:
    accounts = [Account(type="github", name=f"user{i}") for i in range(20)]
    snap = _snapshot(client, runtime, accounts)
    components = build_presence_components(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    links = [b for b in _buttons(components) if "github.com" in b.get("url", "")]
    assert 1 <= len(links) <= 10
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    assert payload is not None and validate_component_embed(payload) == []


@pytest.mark.parametrize(
    ("emoji", "ok"),
    [
        ({"name": "🔗"}, True),
        ({"id": "1500000000000000001", "name": "brand_github"}, True),
        ({"id": "1500000000000000001", "name": "brand_github", "animated": False}, True),
        ({"id": "abc", "name": "brand_github"}, False),
        ({"id": "1500000000000000001", "name": "bad name!"}, False),
        ({"id": "1500000000000000001", "name": "brand_github", "url": "https://x.test"}, False),
    ],
)
def test_embed_button_emoji_rules(emoji, ok: bool) -> None:  # type: ignore[no-untyped-def]
    row = {
        "type": ACTION_ROW,
        "components": [
            {"type": BUTTON, "style": 5, "label": "x", "url": "https://github.com/octocat", "emoji": emoji}
        ],
    }
    errors = validate_component_embed({"component": {"type": CONTAINER, "components": [row]}})
    assert (errors == []) is ok, errors


def _all_buttons(payload):  # type: ignore[no-untyped-def]
    return _buttons(payload["component"]["components"])


def test_icon_only_connection_buttons(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime).model_copy(
        update={"embed_layout": EmbedLayout(connection_icons_only=True)}
    )
    payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    assert payload is not None and validate_component_embed(payload) == []
    github, twitch = payload["component"]["components"][-1]["components"][:2]
    assert github["url"] == "https://github.com/octocat" and "label" not in github
    assert github["emoji"] == {"id": "1500000000000000001", "name": "brand_github", "animated": False}
    assert twitch["label"] == "Twitch: some_streamer"  # no brand emoji -> the service stays named

    # Bot messages follow the same preference.
    components = build_presence_components(snap, profile_url="https://statuscord.com/@phin", emojis=Emojis())
    message_github = [b for b in _buttons(components) if b["url"] == "https://github.com/octocat"]
    assert message_github and "label" not in message_github[0]

    # Without application emojis connections keep labels and Discord keeps its icon-only shape.
    plain = build_component_embed(
        snap, profile_url="https://statuscord.com/@phin", emojis=Emojis(), app_emoji=False
    )
    assert plain is not None
    discord, *accounts = _all_buttons(plain)
    assert "label" not in discord and discord["emoji"] == {"name": "🔗"}
    assert all(b.get("label") for b in accounts)


def test_labeled_connections_shrink_to_icons_before_dropping_accounts(
    client: TestClient, runtime: Runtime
) -> None:
    from statuscord.discord.components import BuildOptions, _embed_modules

    accounts = [Account(type="github", name=f"user{i}") for i in range(6)]
    snap = _snapshot(client, runtime, accounts)
    variants = _embed_modules(snap, Emojis(), BuildOptions())["connections"]

    def buttons(variant):  # type: ignore[no-untyped-def]
        return [b for c in variant if c["type"] == ACTION_ROW for b in c["components"]]

    assert [b["label"] for b in buttons(variants[0])] == [f"user{i}" for i in range(6)]
    assert len(buttons(variants[1])) == 6 and all("label" not in b for b in buttons(variants[1]))
    assert [len(buttons(v)) for v in variants[1:]] == [6, 5, 4, 3, 2, 1]


def test_discord_profile_button_uses_brand_discord_emoji(client: TestClient, runtime: Runtime) -> None:
    snap = _snapshot(client, runtime, [])

    def discord_button(**kwargs):  # type: ignore[no-untyped-def]
        payload = build_component_embed(snap, profile_url="https://statuscord.com/@phin", **kwargs)
        assert payload is not None and validate_component_embed(payload) == []
        return next(b for b in _all_buttons(payload) if b["url"].startswith("https://discord.com/users/"))

    button = discord_button(emojis=Emojis())
    assert "label" not in button
    assert button["emoji"] == {"id": "1582700814500102294", "name": "brand_discord", "animated": False}
    assert discord_button(emojis=None)["emoji"]["id"] == "1582700814500102294"

    class OwnApplication(Emojis):  # a self-hosted application registers its own upload
        known = {**Emojis.known, "brand_discord": "1500000000000000003"}

    assert discord_button(emojis=OwnApplication())["emoji"]["id"] == "1500000000000000003"
    assert "id" not in discord_button(emojis=Emojis(), app_emoji=False)["emoji"]


@pytest.mark.parametrize(
    ("button", "ok"),
    [
        ({"emoji": {"id": "1500000000000000001", "name": "brand_github"}}, True),  # icon-only
        ({"label": "", "emoji": {"name": "🔗"}}, True),
        ({}, False),  # neither label nor emoji
        ({"label": "  "}, False),
    ],
)
def test_embed_button_needs_label_or_emoji(button, ok: bool) -> None:  # type: ignore[no-untyped-def]
    item = {"type": BUTTON, "style": 5, "url": "https://github.com/octocat", **button}
    row = {"type": ACTION_ROW, "components": [item]}
    errors = validate_component_embed({"component": {"type": CONTAINER, "components": [row]}})
    assert (errors == []) is ok, errors
