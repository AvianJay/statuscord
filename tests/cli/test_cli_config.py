"""``check-config`` redaction, ``serve`` wiring and the top-level parser."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

import statuscord
from statuscord.cli import server as server_cli
from statuscord.cli.server import redact_url

SECRET_KEY = "s3cr3t-key-value-that-is-long-enough-0123456789"
CLIENT_SECRET = "client-secret-value-XYZ"


def test_check_config_redacts_secrets(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], cli_token: str
) -> None:
    settings = make_cli_settings(
        secret_key=SECRET_KEY,
        discord_client_secret=CLIENT_SECRET,
        redis_url="redis://default:hunter2@cache.internal:6379/0",
        database_url="postgresql+asyncpg://statuscord:dbpass99@db.internal/statuscord",
    )
    result = run_cli("check-config", settings=settings)
    assert result.code == 0, result.out + result.err
    text = result.out + result.err
    for secret in (cli_token, SECRET_KEY, CLIENT_SECRET, "hunter2", "dbpass99"):
        assert secret not in text
    assert "******** (set)" in text
    assert "redis://default:****@cache.internal:6379/0" in text
    assert "statuscord:****@db.internal" in text
    assert "discord_application_id" in text and settings.discord_application_id in text
    assert "No problems found." in text


def test_check_config_reports_problems(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any]
) -> None:
    result = run_cli("check-config", settings=make_cli_settings(role="api"))
    assert result.code == 1
    assert "Problems (1)" in result.out
    assert "STATUSCORD_REDIS_URL" in result.out


def test_redact_url() -> None:
    assert redact_url("redis://:pw@localhost:6379/0") == "redis://:****@localhost:6379/0"
    assert redact_url("https://example.com/path") == "https://example.com/path"


@pytest.fixture
def fake_uvicorn(monkeypatch: pytest.MonkeyPatch) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **kw: calls.append((a, kw)))
    # Don't let the test reconfigure the root logger (pytest owns it).
    monkeypatch.setattr(server_cli, "configure_logging", lambda *a, **kw: None)
    return calls


def test_serve_runs_uvicorn_factory(run_cli: Callable[..., Any], fake_uvicorn: list[Any]) -> None:
    result = run_cli("serve", "--port", "9999")
    assert result.code == 0, result.err
    ((args, kwargs),) = fake_uvicorn
    assert args == ("statuscord.app:create_app",)
    assert kwargs["factory"] is True
    assert kwargs["port"] == 9999 and kwargs["host"] == "127.0.0.1"
    assert kwargs["proxy_headers"] is False
    assert kwargs["reload"] is False
    assert "forwarded_allow_ips" not in kwargs


def test_serve_trusts_proxy_headers_only_when_configured(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], fake_uvicorn: list[Any]
) -> None:
    settings = make_cli_settings(trust_forwarded_headers=True, host="0.0.0.0")  # noqa: S104
    result = run_cli("serve", "--reload", "--forwarded-allow-ips", "10.0.0.1", settings=settings)
    assert result.code == 0, result.err
    ((_, kwargs),) = fake_uvicorn
    assert kwargs["proxy_headers"] is True
    assert kwargs["forwarded_allow_ips"] == "10.0.0.1"
    assert kwargs["reload"] is True
    assert kwargs["host"] == "0.0.0.0"  # noqa: S104


def test_serve_aborts_on_config_problems(
    run_cli: Callable[..., Any], make_cli_settings: Callable[..., Any], fake_uvicorn: list[Any]
) -> None:
    settings = make_cli_settings(env="production", secret_key="short", public_url="http://example.com")
    result = run_cli("serve", settings=settings)
    assert result.code == 1
    assert fake_uvicorn == []
    assert "refusing to start" in result.err
    assert "STATUSCORD_SECRET_KEY" in result.err


def test_version_help_and_usage_errors(run_cli: Callable[..., Any]) -> None:
    version = run_cli("--version")
    assert version.code == 0 and statuscord.__version__ in version.out
    assert run_cli("--help").code == 0
    assert run_cli().code == 2
    assert run_cli("assets").code == 2
    assert run_cli("assets", "emoji", "frobnicate").code == 2


def test_dunder_main_is_importable() -> None:
    import statuscord.__main__ as entry

    assert entry.main is not None
