"""Shared fixtures for core tests (each test gets an isolated SQLite file and runtime)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from core_helpers import make_settings
from statuscord.app import create_app
from statuscord.config import Settings
from statuscord.runtime import Runtime
from statuscord.services import appicons


@pytest.fixture(autouse=True)
def _offline_app_icons(monkeypatch: pytest.MonkeyPatch) -> None:
    """Application icon lookups never reach discord.com from the test suite."""
    monkeypatch.setattr(appicons, "TRANSPORT", httpx.MockTransport(lambda request: httpx.Response(404)))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def runtime(settings: Settings) -> Runtime:
    return Runtime.build(settings)


@pytest.fixture
def client(runtime: Runtime) -> Iterator[TestClient]:
    app = create_app(runtime=runtime)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def portal(client: TestClient):  # type: ignore[no-untyped-def]
    """Run coroutines on the app's event loop: ``portal.call(coro_fn, *args)``."""
    return client.portal  # type: ignore[attr-defined]
