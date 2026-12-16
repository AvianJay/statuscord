"""Slash commands handled over the gateway (INTERACTION_CREATE) and answered via REST callbacks.

Commands (register with ``statuscord discord sync-commands``):

* ``/presence [user]`` — Components V2 presence card of a user who published their presence.
* ``/statuscord`` — ephemeral links to the dashboard and the user's own profile.

Users who have not opted in are never shown, even to members of the same server.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from .components import build_presence_components, message_payload
from .rest import DiscordHTTPError

if TYPE_CHECKING:
    from ..runtime import Runtime

log = logging.getLogger(__name__)

APPLICATION_COMMAND = 2
CHANNEL_MESSAGE_WITH_SOURCE = 4

# Installable in guilds and user-installed (integration_types 0 and 1) in any context.
COMMANDS: list[dict[str, Any]] = [
    {
        "name": "presence",
        "type": 1,
        "description": "Show a Statuscord presence card",
        "options": [{"type": 6, "name": "user", "description": "User (defaults to you)", "required": False}],
        "integration_types": [0, 1],
        "contexts": [0, 1, 2],
    },
    {
        "name": "statuscord",
        "type": 1,
        "description": "Links to your Statuscord dashboard and profile",
        "integration_types": [0, 1],
        "contexts": [0, 1, 2],
    },
]


def command_definitions() -> list[dict[str, Any]]:
    return [dict(c) for c in COMMANDS]


class CommandHandler:
    def __init__(self, runtime: Runtime) -> None:
        self.rt = runtime

    async def handle(self, interaction: dict[str, Any]) -> None:
        if interaction.get("type") != APPLICATION_COMMAND or self.rt.rest is None:
            return
        data = interaction.get("data") or {}
        name = data.get("name")
        try:
            if name == "presence":
                payload = await self._presence(interaction, data)
            elif name == "statuscord":
                payload = self._links(interaction)
            else:
                return
            await self.rt.rest.interaction_callback(
                str(interaction["id"]),
                str(interaction["token"]),
                {"type": CHANNEL_MESSAGE_WITH_SOURCE, "data": payload},
            )
        except DiscordHTTPError as exc:
            log.warning(
                "interaction response failed", extra={"command": name, "status": exc.status, "code": exc.code}
            )
        except Exception:
            log.exception("interaction handler crashed", extra={"command": name})

    @staticmethod
    def _invoker(interaction: dict[str, Any]) -> str | None:
        user = (interaction.get("member") or {}).get("user") or interaction.get("user") or {}
        return str(user["id"]) if user.get("id") else None

    async def _presence(self, interaction: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
        target = None
        for option in data.get("options") or []:
            if option.get("name") == "user":
                target = str(option.get("value"))
        target = target or self._invoker(interaction)
        snapshot = await self.rt.snapshots.public_snapshot(target) if target else None
        if snapshot is None:
            return {
                "flags": 1 << 6,
                "content": "This user has not published their presence on Statuscord.",
                "allowed_mentions": {"parse": []},
            }
        url = self.rt.profile_url(snapshot.user_id, snapshot.slug)
        components = build_presence_components(snapshot, profile_url=url, emojis=self.rt.emojis())
        return message_payload(components)

    def _links(self, interaction: dict[str, Any]) -> dict[str, Any]:
        base = self.rt.settings.public_url
        uid = self._invoker(interaction)
        text = (
            f"**Statuscord** — publish your Discord presence anywhere (opt-in).\n"
            f"Dashboard: {base}/dashboard\n"
        )
        if uid:
            text += f"Your profile (once published): {base}/u/{uid}"
        return {"flags": 1 << 6, "content": text, "allowed_mentions": {"parse": []}}
