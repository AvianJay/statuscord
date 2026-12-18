"""Offline sign-in contract. No gateway, Discord account, or live HTTP requests."""

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from core_helpers import USER_ID, discord_user, make_settings
from statuscord.app import create_app
from statuscord.discord.rest import DiscordRest
from statuscord.runtime import Runtime


@pytest.mark.parametrize("profile_status", [200, 503])
def test_login_is_private_and_keeps_no_token(tmp_path, profile_status):
    application = "123456789012345678"
    settings = make_settings(
        tmp_path,
        discord_application_id=application,
        discord_client_secret=secrets.token_urlsafe(),
        discord_bot_token=None,
        discord_oauth_auto_join=True,
        discord_home_guild_ids=application,
    )
    calls = []

    def discord(request):
        path = request.url.path.removeprefix("/api/v10")
        calls.append(path)
        if path == "/oauth2/token":
            form = parse_qs(request.content.decode())
            digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
            assert challenge == params["code_challenge"][0]
            assert form["redirect_uri"] == params["redirect_uri"]
            return httpx.Response(200, json={"access_token": secrets.token_urlsafe()})
        if path == "/users/@me":
            return httpx.Response(profile_status, json=discord_user() if profile_status == 200 else {})
        pytest.fail("unexpected Discord request")

    rest = DiscordRest(application_id=application, transport=httpx.MockTransport(discord))
    runtime = Runtime.build(settings, rest=rest)
    with TestClient(create_app(runtime=runtime), follow_redirects=False) as client:
        login = client.get("/auth/login?next=/studio&join=1")
        assert login.status_code == 302
        params = parse_qs(urlsplit(login.headers["location"]).query)
        assert params["scope"] == ["identify"]  # cannot join without a configured bot
        assert params["code_challenge_method"] == ["S256"]
        assert params["prompt"] == ["none"]  # returning users skip a consent screen they already accepted
        result = client.get("/auth/callback", params={"code": "fixture", "state": params["state"][0]})
        # No revocation: it would delete the authorization that lets prompt=none skip consent.
        assert calls == ["/oauth2/token", "/users/@me"]
        if profile_status != 200:
            assert result.status_code == 502
            assert client.get("/api/me").status_code == 401
            return
        assert result.status_code == 302 and result.headers["location"] == "/studio"
        me = client.get("/api/me").json()["data"]
        assert me["user"]["id"] == USER_ID
        assert not me["public"] and not me["auto_join_available"]
        assert client.get(f"/u/{USER_ID}").status_code == 404
        response = client.post("/auth/logout", headers={"X-CSRF-Token": me["csrf_token"]})
        assert response.status_code == 200
        assert client.get("/api/me").status_code == 401
