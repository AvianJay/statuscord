"""``statuscord discord ...`` — Discord application maintenance commands."""

from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any

import httpx

from ..config import Settings
from ..discord.commands import command_definitions
from ..discord.rest import DiscordHTTPError
from .common import CliError, make_rest, out


def add_discord_parser(sub: Any) -> None:
    discord = sub.add_parser("discord", help="manage the Discord application (slash commands)")
    dsub = discord.add_subparsers(dest="discord_command", metavar="{sync-commands}", required=True)
    sync = dsub.add_parser(
        "sync-commands", help="register Statuscord's global slash commands (dry run by default)"
    )
    sync.add_argument("--apply", action="store_true", help="actually overwrite the global command set")
    sync.set_defaults(handler=_sync_commands)


def _sync_commands(
    args: argparse.Namespace, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
) -> int:
    commands = command_definitions()
    out(f"{len(commands)} global command(s): " + ", ".join("/" + c["name"] for c in commands))
    if not args.apply:
        out(json.dumps(commands, indent=2))
        out("dry run — re-run with --apply to register them (replaces this application's global commands)")
        return 0

    async def run() -> list[dict[str, Any]]:
        rest = make_rest(settings, transport)
        try:
            return await rest.bulk_overwrite_global_commands(commands)
        finally:
            await rest.close()

    try:
        result = asyncio.run(run())
    except DiscordHTTPError as exc:
        raise CliError(f"Discord rejected the command registration: {exc}") from exc
    out(f"registered {len(result)} command(s)")
    return 0
