"""Minimal Discord HTTP API client (bot + OAuth2) built on httpx.

Only official, documented endpoints are used. User-account endpoints (e.g. ``/users/{id}/profile``)
are deliberately not implemented: Statuscord never uses user tokens.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any
from urllib.parse import urlencode

import httpx

from .. import __version__

log = logging.getLogger(__name__)

USER_AGENT = f"DiscordBot (https://github.com/AvianJay/statuscord, {__version__})"


class DiscordHTTPError(Exception):
    def __init__(self, status: int, body: Any, *, method: str = "", path: str = "") -> None:
        code = body.get("code") if isinstance(body, dict) else None
        message = body.get("message") if isinstance(body, dict) else str(body)[:200]
        super().__init__(f"{method} {path} -> HTTP {status} ({code}): {message}")
        self.status = status
        self.body = body
        self.code = code


class DiscordRest:
    def __init__(
        self,
        *,
        api_base: str = "https://discord.com/api/v10",
        bot_token: str | None = None,
        application_id: str | None = None,
        client_secret: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.bot_token = bot_token
        self.application_id = application_id
        self.client_secret = client_secret
        self._client = httpx.AsyncClient(
            base_url=self.api_base,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            transport=transport,
            follow_redirects=False,
        )

    async def close(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------ core
    async def request(
        self,
        method: str,
        path: str,
        *,
        auth: str | None = "bot",
        bearer: str | None = None,
        json: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        retries: int = 2,
    ) -> Any:
        # Interaction callbacks include a private value in the URL. Never use that URL in diagnostics.
        diagnostic_path = "/interactions/…/callback" if path.startswith("/interactions/") else path
        hdrs = dict(headers or {})
        if auth == "bot":
            if not self.bot_token:
                raise RuntimeError("Discord bot token is not configured")
            hdrs["Authorization"] = f"Bot {self.bot_token}"
        elif auth == "bearer" and bearer:
            hdrs["Authorization"] = f"Bearer {bearer}"
        elif auth == "basic":
            creds = f"{self.application_id}:{self.client_secret}".encode()
            hdrs["Authorization"] = "Basic " + base64.b64encode(creds).decode()

        for attempt in range(retries + 1):
            resp = await self._client.request(method, path, json=json, data=data, headers=hdrs)
            if resp.status_code == 429 and attempt < retries:
                retry_after = 1.0
                try:
                    retry_after = float(resp.json().get("retry_after", 1.0))
                except (ValueError, AttributeError):
                    retry_after = float(resp.headers.get("Retry-After", "1") or 1)
                if retry_after > 30:
                    raise DiscordHTTPError(
                        429,
                        {"message": f"rate limited; retry after {retry_after:.0f}s"},
                        method=method,
                        path=diagnostic_path,
                    )
                log.warning(
                    "discord rate limited", extra={"path": diagnostic_path, "retry_after": retry_after}
                )
                await asyncio.sleep(retry_after)
                continue
            if resp.status_code == 204:
                return None
            body: Any
            try:
                body = resp.json()
            except ValueError:
                body = resp.text
            if resp.status_code >= 400:
                raise DiscordHTTPError(resp.status_code, body, method=method, path=diagnostic_path)
            return body
        raise DiscordHTTPError(429, {"message": "rate limited"}, method=method, path=diagnostic_path)

    # ------------------------------------------------------------------ users
    async def get_user(self, user_id: str) -> dict[str, Any]:
        return await self.request("GET", f"/users/{user_id}")

    async def get_guild_member(self, guild_id: int | str, user_id: str) -> dict[str, Any] | None:
        try:
            return await self.request("GET", f"/guilds/{guild_id}/members/{user_id}")
        except DiscordHTTPError as exc:
            if exc.status == 404:
                return None
            raise

    async def add_guild_member(self, guild_id: int | str, user_id: str, access_token: str) -> bool:
        """Add a user to a guild with their OAuth2 token (requires the ``guilds.join`` scope).

        Returns True if the user was added, False if they were already a member."""
        result = await self.request(
            "PUT", f"/guilds/{guild_id}/members/{user_id}", json={"access_token": access_token}
        )
        return result is not None

    # ------------------------------------------------------------------ oauth2
    def authorize_url(self, *, redirect_uri: str, scopes: list[str], state: str, code_challenge: str) -> str:
        query = urlencode(
            {
                "client_id": self.application_id,
                "response_type": "code",
                "redirect_uri": redirect_uri,
                "scope": " ".join(scopes),
                "state": state,
                "prompt": "consent",
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://discord.com/oauth2/authorize?{query}"

    async def exchange_code(self, *, code: str, redirect_uri: str, code_verifier: str) -> dict[str, Any]:
        return await self.request(
            "POST",
            "/oauth2/token",
            auth="basic",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    async def revoke_token(self, token: str) -> None:
        try:
            await self.request(
                "POST",
                "/oauth2/token/revoke",
                auth="basic",
                data={"token": token, "token_type_hint": "access_token"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except (DiscordHTTPError, httpx.HTTPError):
            log.warning("failed to revoke oauth token")

    async def get_current_user(self, access_token: str) -> dict[str, Any]:
        return await self.request("GET", "/users/@me", auth="bearer", bearer=access_token)

    # ------------------------------------------------------------------ application emojis
    async def list_application_emojis(self) -> list[dict[str, Any]]:
        body = await self.request("GET", f"/applications/{self.application_id}/emojis")
        items = body.get("items") if isinstance(body, dict) else body
        if not isinstance(items, list):
            raise DiscordHTTPError(502, {"message": "invalid application emoji inventory"})
        return items

    async def create_application_emoji(self, name: str, image_data_uri: str) -> dict[str, Any]:
        return await self.request(
            "POST",
            f"/applications/{self.application_id}/emojis",
            json={"name": name, "image": image_data_uri},
        )

    # ------------------------------------------------------------------ interactions & commands
    async def interaction_callback(self, interaction_id: str, token: str, payload: dict[str, Any]) -> None:
        await self.request(
            "POST", f"/interactions/{interaction_id}/{token}/callback", auth=None, json=payload
        )

    async def bulk_overwrite_global_commands(self, commands: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return await self.request("PUT", f"/applications/{self.application_id}/commands", json=commands)
