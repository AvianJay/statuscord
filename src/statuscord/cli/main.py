"""``statuscord`` command line entry point.

Commands::

    statuscord serve [--host H] [--port P] [--reload]
    statuscord check-config
    statuscord assets render [--out DIR] [--size 128] [--format png|svg|both] [--brands]
    statuscord assets brands list [-v] | fetch
    statuscord assets emoji list [--registry PATH]
    statuscord assets emoji sync [--apply] [--names a,b | --brands] [--registry PATH]
    statuscord assets emoji restore [--apply] [--registry PATH]
    statuscord assets emoji import (--file FILE | --set name=id[:animated] ...) [--registry PATH]
    statuscord discord sync-commands [--apply]

See docs/assets-cli.md.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any

import httpx
from pydantic import ValidationError

from .. import __version__
from ..config import Settings, load_settings
from .brands_cmd import add_brands_parser
from .common import CliError, err, setup_cli_logging
from .discord_cmd import add_discord_parser
from .emoji_cmd import add_emoji_parser
from .raster import add_render_parser
from .server import add_check_config_parser, add_serve_parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="statuscord",
        description="Statuscord: your presence. Everywhere. Configuration comes from STATUSCORD_* "
        "environment variables or a .env file in the working directory.",
    )
    parser.add_argument("--version", action="version", version=f"statuscord {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="{serve,check-config,assets,discord}", required=True)

    add_serve_parser(sub)
    add_check_config_parser(sub)

    assets = sub.add_parser("assets", help="render icons and manage Discord Application Emojis")
    asub = assets.add_subparsers(dest="assets_command", metavar="{render,brands,emoji}", required=True)
    add_render_parser(asub)
    add_brands_parser(asub)
    add_emoji_parser(asub)
    add_discord_parser(sub)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Run the CLI and return the exit status.

    ``settings`` and ``transport`` are injection points for tests (``transport`` replaces the network
    for Discord API calls).
    """
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help / --version / usage errors
        return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 2)

    if settings is None:
        try:
            settings = load_settings()
        except ValidationError as exc:
            err("error: invalid configuration:")
            for problem in exc.errors():
                loc = ".".join(str(p) for p in problem.get("loc", ()))
                err(f"  - STATUSCORD_{loc.upper()}: {problem.get('msg')}")
            return 2

    if args.command != "serve":
        setup_cli_logging()
    if settings.icon_set_file and args.command != "serve":  # `serve` loads it in Runtime.build
        from ..assets.icons import load_icon_set

        try:
            load_icon_set(settings.icon_set_file)
        except (OSError, ValueError) as exc:
            err(f"error: cannot load STATUSCORD_ICON_SET_FILE: {exc}")
            return 2
    handler: Any = args.handler
    try:
        return int(handler(args, settings, transport=transport))
    except CliError as exc:
        err(f"error: {exc}")
        return 1
    except KeyboardInterrupt:
        err("interrupted")
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
