import pytest
from fastapi.testclient import TestClient

from core_helpers import OTHER_ID, USER_ID, call, gateway_presence, login, seed_user
from statuscord.runtime import Runtime


def test_lanyard_shape_for_public_user(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    r = client.get(f"/v1/users/{USER_ID}")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    data = body["data"]
    assert set(data) >= {
        "kv",
        "spotify",
        "discord_user",
        "activities",
        "discord_status",
        "active_on_discord_web",
        "active_on_discord_desktop",
        "active_on_discord_mobile",
        "listening_to_spotify",
    }
    assert data["discord_status"] == "online"
    assert data["active_on_discord_desktop"] is True and data["active_on_discord_mobile"] is True
    assert data["active_on_discord_web"] is False
    assert data["listening_to_spotify"] is True
    assert data["spotify"]["album_art_url"].startswith("https://i.scdn.co/image/")
    assert data["discord_user"]["id"] == USER_ID and data["discord_user"]["display_name"] == "Phineas"
    assert "email" not in data["discord_user"]
    assert all("secrets" not in a for a in data["activities"])
    assert r.headers["access-control-allow-origin"] == "*"


def test_non_public_user_is_not_monitored(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, OTHER_ID, public=False, slug=None)
    r = client.get(f"/v1/users/{OTHER_ID}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "user_not_monitored"
    # Gateway presence for a non-consenting user is discarded, not stored.
    call(client, runtime.collector.handle_presence, gateway_presence(OTHER_ID))
    assert client.portal.call(runtime.store.get, OTHER_ID) is None  # type: ignore[attr-defined]


def test_native_endpoints_accept_slug(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    snap = client.get("/v1/users/@phin/snapshot").json()["data"]
    assert snap["user_id"] == USER_ID and snap["presence"]["platforms"] == {
        "desktop": "online",
        "mobile": "idle",
    }
    assert snap["profile"]["badges"][0]["source"] == "discord_public_flags"
    assert "discord_user" not in snap["profile"]
    presence = client.get("/v1/users/phin/presence").json()["data"]
    assert presence["known"] is True and presence["status"] == "online"
    profile = client.get(f"/v1/users/{USER_ID}/profile").json()["data"]
    assert profile["primary_guild"]["tag"] == "SC"
    assert profile["avatar_decoration"]["url"].startswith(
        "https://cdn.discordapp.com/avatar-decoration-presets/"
    )


def test_visibility_applies_to_api(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    csrf = login(client, runtime)
    r = client.put(
        "/api/me/visibility", json={"spotify": False, "primary_guild": False}, headers={"X-CSRF-Token": csrf}
    )
    assert r.status_code == 200, r.text
    data = client.get(f"/v1/users/{USER_ID}").json()["data"]
    assert data["spotify"] is None and data["listening_to_spotify"] is False
    assert all(a["name"] != "Spotify" for a in data["activities"])
    assert "primary_guild" not in data["discord_user"]


def test_hidden_fields_also_hide_derived_metadata(client: TestClient, runtime: Runtime) -> None:
    event = gateway_presence()
    event["activities"][-1]["platform"] = "desktop"
    call(client, seed_user, runtime, presence=event)
    headers = {"X-CSRF-Token": login(client, runtime)}
    fields = {"badges": False, "platforms": False, "primary_guild": False}
    assert client.put("/api/me/visibility", json=fields, headers=headers).status_code == 200
    data = client.get(f"/v1/users/{USER_ID}").json()["data"]
    assert data["discord_user"]["public_flags"] == 0
    assert all("platform" not in a for a in data["activities"])
    snapshot = client.get(f"/v1/users/{USER_ID}/snapshot").json()["data"]
    assert snapshot["profile"]["public_flags"] == 0 and snapshot["profile"]["badges"] == []
    assert "primary_guild" not in snapshot["profile"]["sources"]
    assert all(a["platform"] is None for a in snapshot["presence"]["activities"])
    assert client.put("/api/me/visibility", json={"status": False}, headers=headers).status_code == 200
    presence = client.get(f"/v1/users/{USER_ID}/presence").json()["data"]
    assert not presence["known"] and presence["updated_at"] is None


def test_kv_requires_matching_api_key(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    call(client, seed_user, runtime, OTHER_ID, slug="other")
    key = call(client, runtime.repo.create_api_key, USER_ID)
    auth = {"Authorization": key}
    no_permission = {
        "success": False,
        "error": {"code": "no_permission", "message": "You do not have permission to access this resource"},
    }
    r = client.put(f"/v1/users/{USER_ID}/kv/location", content="Taipei")
    assert r.status_code == 401 and r.json() == no_permission
    assert (
        client.put(f"/v1/users/{USER_ID}/kv/location", content="x", headers={"Authorization": "nope"}).json()
        == no_permission
    )
    r = client.put(f"/v1/users/{OTHER_ID}/kv/location", content="x", headers=auth)
    assert r.status_code == 401 and r.json() == no_permission

    r = client.put(f"/v1/users/{USER_ID}/kv/location", content="Taipei", headers=auth)
    assert r.status_code == 204 and r.content == b""
    r = client.patch(
        "/v1/users/@me/kv", json={"mood": "happy", "song": "x"}, headers={"Authorization": f"Bearer {key}"}
    )
    assert r.status_code == 204 and r.content == b""
    assert client.get(f"/v1/users/{USER_ID}").json()["data"]["kv"] == {
        "location": "Taipei",
        "mood": "happy",
        "song": "x",
    }
    r = client.delete("/v1/users/@me/kv/song", headers=auth)
    assert r.status_code == 204 and r.content == b""
    assert client.delete("/v1/users/@me/kv/never_set", headers=auth).status_code == 204
    assert "song" not in client.get(f"/v1/users/{USER_ID}").json()["data"]["kv"]


@pytest.mark.parametrize(
    ("method", "path", "body", "code", "message"),
    [
        ("patch", "/v1/users/@me/kv", '{"n": 1}', "kv_validation_failed", "value must be a UTF-8 string"),
        ("patch", "/v1/users/@me/kv", "[1]", "invalid_kv_value", "body must be an object"),
        ("patch", "/v1/users/@me/kv", "not json", "invalid_kv_value", "body must be an object"),
        (
            "put",
            "/v1/users/@me/kv/bad%20key",
            "x",
            "kv_validation_failed",
            "key must be alphanumeric (a-zA-Z0-9_)",
        ),
        (
            "put",
            f"/v1/users/@me/kv/{'k' * 256}",
            "x",
            "kv_validation_failed",
            "key must be 255 characters or less",
        ),
        (
            "put",
            "/v1/users/@me/kv/big",
            "x" * 30_001,
            "kv_validation_failed",
            "value must be 30000 bytes or less",
        ),
        (
            "put",
            "/v1/users/@me/kv/big",
            "\u00e9" * 15_001,
            "kv_validation_failed",
            "value must be 30000 bytes or less",
        ),
    ],
)
def test_kv_validation_matches_lanyard(
    client: TestClient, runtime: Runtime, method: str, path: str, body: str, code: str, message: str
) -> None:
    call(client, seed_user, runtime, USER_ID)
    key = call(client, runtime.repo.create_api_key, USER_ID)
    r = client.request(method.upper(), path, content=body.encode(), headers={"Authorization": key})
    assert r.status_code == 400
    assert r.json() == {"success": False, "error": {"code": code, "message": message}}


def test_kv_put_rejects_invalid_utf8(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    key = call(client, runtime.repo.create_api_key, USER_ID)
    r = client.put("/v1/users/@me/kv/raw", content=b"\xff\xfe", headers={"Authorization": key})
    assert r.json()["error"] == {"code": "kv_validation_failed", "message": "value must be a UTF-8 string"}


def test_get_me_with_api_key(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    key = call(client, runtime.repo.create_api_key, USER_ID)
    assert client.get("/v1/users/@me").json()["error"]["code"] == "no_permission"
    r = client.get("/v1/users/@me", headers={"Authorization": key})
    assert r.status_code == 200 and r.json()["data"]["discord_user"]["id"] == USER_ID
    assert r.json()["data"]["discord_status"] == "online"


def test_dashboard_requires_session_and_csrf(client: TestClient, runtime: Runtime) -> None:
    assert client.get("/api/me").status_code == 401
    call(client, seed_user, runtime, USER_ID, public=False, slug=None)
    csrf = login(client, runtime)
    me = client.get("/api/me").json()["data"]
    assert me["public"] is False and me["csrf_token"] == csrf
    assert me["links"]["api"].endswith(f"/v1/users/{USER_ID}")
    assert client.put("/api/me/publication", json={"public": True, "acknowledge": True}).status_code == 403
    r = client.put("/api/me/publication", json={"public": True}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 400 and r.json()["error"]["code"] == "consent_required"
    r = client.put(
        "/api/me/publication", json={"public": True, "acknowledge": True}, headers={"X-CSRF-Token": csrf}
    )
    assert r.status_code == 200
    me = client.get("/api/me").json()["data"]
    assert me["public"] is True and me["slug"] == "phin"  # default slug from the Discord username
    assert USER_ID in runtime.monitored
    assert client.get(f"/v1/users/{USER_ID}").status_code == 200


def test_revoking_publication_purges_presence(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    csrf = login(client, runtime)
    assert client.portal.call(runtime.store.get, USER_ID) is not None  # type: ignore[attr-defined]
    r = client.put("/api/me/publication", json={"public": False}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    assert client.portal.call(runtime.store.get, USER_ID) is None  # type: ignore[attr-defined]
    assert USER_ID not in runtime.monitored
    assert client.get(f"/v1/users/{USER_ID}").status_code == 404


def test_profile_settings_validation(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    csrf = login(client, runtime)
    h = {"X-CSRF-Token": csrf}
    assert (
        client.put(
            "/api/me/profile", json={"links": [{"label": "x", "url": "javascript:alert(1)"}]}, headers=h
        ).status_code
        == 400
    )
    assert (
        client.put("/api/me/profile", json={"declared_badges": ["not_a_badge"]}, headers=h).status_code == 400
    )
    assert client.put("/api/me/profile", json={"unknown_field": 1}, headers=h).status_code == 400
    r = client.put(
        "/api/me/profile",
        json={
            "bio": "hi <b>",
            "pronouns": "they/them",
            "declared_badges": ["guild_booster_lvl4"],
            "theme_primary_color": 0x5865F2,
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    profile = client.get(f"/v1/users/{USER_ID}/profile").json()["data"]
    assert profile["bio"] == "hi <b>"  # raw in JSON; renderers escape
    declared = [b for b in profile["badges"] if b["source"] == "user_declared"]
    assert declared and declared[0]["verified"] is False
    assert profile["sources"]["bio"] == "user"


def test_slug_rules(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, slug=None)
    call(client, seed_user, runtime, OTHER_ID, slug="taken")
    csrf = login(client, runtime)
    h = {"X-CSRF-Token": csrf}
    assert client.put("/api/me/slug", json={"slug": "dashboard"}, headers=h).status_code == 400
    assert client.put("/api/me/slug", json={"slug": "a"}, headers=h).status_code == 400
    assert client.put("/api/me/slug", json={"slug": "Taken"}, headers=h).status_code == 409
    r = client.put("/api/me/slug", json={"slug": "My.Name"}, headers=h)
    assert r.status_code == 200 and r.json()["data"]["slug"] == "my.name"


def test_api_key_flow_and_account_deletion(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    csrf = login(client, runtime)
    h = {"X-CSRF-Token": csrf}
    key = client.post("/api/me/api-key", headers=h).json()["data"]["key"]
    assert (
        client.put(f"/v1/users/{USER_ID}/kv/a", content="b", headers={"Authorization": key}).status_code
        == 204
    )
    export = client.get("/api/me/export").json()["data"]
    assert export["kv"] == {"a": "b"} and "email" not in (export["discord_user_cache"] or {})
    assert client.delete("/api/me", headers=h).status_code == 200
    assert client.get(f"/v1/users/{USER_ID}").status_code == 404
    assert (
        client.put(f"/v1/users/{USER_ID}/kv/a", content="b", headers={"Authorization": key}).status_code
        == 401
    )
    assert client.portal.call(runtime.store.get, USER_ID) is None  # type: ignore[attr-defined]


def test_rate_limit(client: TestClient, runtime: Runtime) -> None:
    client.app.state.limiters["api"].limit = 3  # type: ignore[attr-defined]
    codes = [client.get(f"/v1/users/{USER_ID}").status_code for _ in range(5)]
    assert codes[:3] == [404, 404, 404] and codes[3:] == [429, 429]
    r = client.get(f"/v1/users/{USER_ID}")
    assert r.json()["error"]["code"] == "rate_limited" and int(r.headers["retry-after"]) >= 1


def test_component_embed_endpoint_and_oembed(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    r = client.get(f"/v1/users/{USER_ID}/component-embed")
    assert r.status_code == 200 and r.headers["content-type"].startswith(
        "application/vnd.discord.component-embed+json"
    )
    assert set(r.json()) == {"component"}
    assert client.get(f"/v1/users/{OTHER_ID}/component-embed").status_code == 404
    o = client.get("/oembed", params={"url": "http://testserver/@phin"})
    assert (
        o.status_code == 200
        and o.json()["author_name"] == "Phineas"
        and o.json()["provider_name"] == "Statuscord"
    )
    assert client.get("/oembed", params={"url": "http://evil.example/@phin"}).status_code == 404
    assert client.get("/oembed", params={"url": "http://testserver/dashboard"}).status_code == 404


def test_discordbot_gets_separate_rate_limit(client: TestClient, runtime: Runtime) -> None:
    client.app.state.limiters["api"].limit = 1  # type: ignore[attr-defined]
    assert client.get(f"/v1/users/{USER_ID}").status_code == 404
    assert client.get(f"/v1/users/{USER_ID}").status_code == 429
    ua = {"User-Agent": "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)"}
    assert client.get(f"/v1/users/{USER_ID}", headers=ua).status_code == 404
