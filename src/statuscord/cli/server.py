"""``statuscord serve`` and ``statuscord check-config``."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import SecretStr

from ..assets.emoji import EmojiRegistry
from ..config import PngBackend, Settings
from ..logsetup import configure_logging
from .common import err, out

APP_FACTORY = "statuscord.app:create_app"
REDACTED = "******** (set)"
NOT_SET = "(not set)"
_SENSITIVE_HINTS = ("token", "secret", "password", "passwd", "api_key", "private")


# =========================================================================== serve
def add_serve_parser(sub: Any) -> None:
    p = sub.add_parser(
        "serve",
        help="run the HTTP/WebSocket server (uvicorn)",
        description="Start Statuscord with uvicorn. Host/port default to STATUSCORD_HOST/STATUSCORD_PORT.",
    )
    p.add_argument("--host", help="bind address (default: STATUSCORD_HOST)")
    p.add_argument("--port", type=int, help="bind port (default: STATUSCORD_PORT)")
    p.add_argument("--reload", action="store_true", help="auto-reload on code changes (development only)")
    p.add_argument(
        "--forwarded-allow-ips",
        metavar="IPS",
        help="proxies trusted for X-Forwarded-* when STATUSCORD_TRUST_FORWARDED_HEADERS=true "
        "(default: $FORWARDED_ALLOW_IPS or 127.0.0.1)",
    )
    p.set_defaults(handler=cmd_serve)


def cmd_serve(args: argparse.Namespace, settings: Settings, **_: Any) -> int:
    configure_logging(settings.log_level, settings.log_format)
    problems = settings.validate_for_runtime()
    if problems:
        err("error: refusing to start, the configuration has problems:")
        for problem in problems:
            err(f"  - {problem}")
        err("Run `statuscord check-config` to review the effective configuration.")
        return 1

    import uvicorn

    host = args.host or settings.host
    port = args.port if args.port is not None else settings.port
    options: dict[str, Any] = {
        "factory": True,
        "host": host,
        "port": port,
        "reload": bool(args.reload),
        # uvicorn trusts proxy headers by default; only do so when explicitly configured.
        "proxy_headers": settings.trust_forwarded_headers,
        "access_log": False,  # /auth/callback query strings include short-lived OAuth codes
        "log_config": None,  # keep Statuscord's logging configuration
        "log_level": settings.log_level.lower(),
    }
    if settings.trust_forwarded_headers and args.forwarded_allow_ips:
        options["forwarded_allow_ips"] = args.forwarded_allow_ips
    uvicorn.run(APP_FACTORY, **options)
    return 0


# =========================================================================== check-config
def redact_url(value: str) -> str:
    """Hide the password part of ``scheme://user:password@host/...`` URLs."""
    try:
        parts = urlsplit(value)
    except ValueError:
        return value
    if parts.password is None:
        return value
    user = parts.username or ""
    host = parts.hostname or ""
    if parts.port is not None:
        host = f"{host}:{parts.port}"
    return urlunsplit(parts._replace(netloc=f"{user}:****@{host}"))


def display_value(name: str, value: Any) -> str:
    if isinstance(value, SecretStr):
        return REDACTED if value.get_secret_value() else NOT_SET
    if value is None:
        return NOT_SET
    if value == "":
        return "(empty)"
    if any(hint in name.lower() for hint in _SENSITIVE_HINTS):
        return REDACTED if str(value) else NOT_SET
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value.value) if hasattr(value, "value") else str(value)
    return redact_url(text) if "://" in text else text


def png_renderer(settings: Settings) -> str:
    """One-line PNG backend status (no process is started)."""
    if settings.png_backend == PngBackend.TAKUMI:
        from ..render.takumi import configured_fonts

        exe = shutil.which(settings.takumi_executable or "takumi")
        fonts = configured_fonts(settings.takumi_fonts)
        return f"takumi CLI {Path(exe).as_posix() if exe else 'NOT FOUND'}, {len(fonts)} font file(s)"
    if settings.png_backend == PngBackend.CHROMIUM:
        return "chromium (Playwright)"
    return "disabled"


def add_check_config_parser(sub: Any) -> None:
    p = sub.add_parser(
        "check-config",
        help="print the effective configuration (secrets redacted)",
        description="Print the effective configuration with secrets redacted and list "
        "problems. Exit status 1 if there are problems.",
    )
    p.set_defaults(handler=cmd_check_config)


def cmd_check_config(args: argparse.Namespace, settings: Settings, **_: Any) -> int:
    fields = type(settings).model_fields
    width = max(len(name) for name in fields) + 2
    out("Effective configuration (environment variables use the STATUSCORD_ prefix):")
    for name in fields:
        out(f"  {name:<{width}}{display_value(name, getattr(settings, name))}")

    registry_file = settings.effective_emoji_registry_path
    if registry_file.exists():
        registry = EmojiRegistry.load(registry_file)
        registry_state = f"{len(registry)} entries" + (
            f", {len(registry.warnings)} warning(s)" if registry.warnings else ""
        )
    else:
        registry_state = "missing; Components V2 output falls back to text"
    derived = {
        "png_renderer": png_renderer(settings),
        "effective_api_url": settings.effective_api_url,
        "effective_database_url": settings.effective_database_url,
        "effective_emoji_registry_path": f"{registry_file.as_posix()} ({registry_state})",
        "oauth_enabled": settings.oauth_enabled,
        "collector_configured": settings.collector_configured,
        "runs_api": settings.runs_api,
        "runs_collector": settings.runs_collector,
    }
    out("")
    out("Derived:")
    dwidth = max(len(name) for name in derived) + 2
    for name, value in derived.items():
        out(f"  {name:<{dwidth}}{display_value(name, value)}")

    problems = settings.validate_for_runtime()
    out("")
    if problems:
        out(f"Problems ({len(problems)}):")
        for problem in problems:
            out(f"  - {problem}")
        return 1
    out("No problems found.")
    return 0
