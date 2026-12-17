"""PNG rasterisation with headless Chromium (Playwright).

The browser is started lazily and shared. Every render gets a fresh, isolated context with
JavaScript disabled, the network emulated offline and every request aborted — the document only
contains ``data:`` URIs (inlined by the engine), so nothing can be fetched from the page.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

log = logging.getLogger(__name__)

RENDER_TIMEOUT_MS = 10_000
LAUNCH_TIMEOUT_MS = 30_000
MAX_HEIGHT = 2400


class PngUnavailable(RuntimeError):
    pass


async def _block(route: Any) -> None:
    await route.abort()


class ChromiumRasterizer:
    document_css = ""

    def __init__(self, *, executable: str | None = None, max_concurrency: int = 2) -> None:
        self.executable = executable
        self._sem = asyncio.Semaphore(max(1, max_concurrency))
        self._lock = asyncio.Lock()
        self._pw: Any = None
        self._browser: Any = None
        self._failed: str | None = None

    async def _ensure(self) -> Any:
        if self._browser is not None and self._browser.is_connected():
            return self._browser
        async with self._lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser
            try:
                from playwright.async_api import async_playwright
            except ImportError as exc:  # optional dependency
                raise PngUnavailable("playwright is not installed") from exc
            try:
                if self._pw is None:
                    self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(
                    executable_path=self.executable or None,
                    headless=True,
                    timeout=LAUNCH_TIMEOUT_MS,
                    args=[
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        "--no-first-run",
                        "--disable-background-networking",
                        "--disable-extensions",
                    ],
                )
            except Exception as exc:
                self._failed = str(exc)
                log.warning("chromium unavailable", extra={"error": str(exc)[:300]})
                raise PngUnavailable("Chromium could not be started") from exc
            return self._browser

    async def render(self, html: str, width: int, *, selector: str = ".sc-root") -> bytes:
        async with self._sem:
            browser = await self._ensure()
            context = await browser.new_context(
                viewport={"width": max(64, width), "height": 400},
                device_scale_factor=2,
                java_script_enabled=False,
                offline=True,
                service_workers="block",
                accept_downloads=False,
            )
            try:
                await context.route("**/*", _block)
                page = await context.new_page()
                page.set_default_timeout(RENDER_TIMEOUT_MS)
                await page.set_content(html, wait_until="load", timeout=RENDER_TIMEOUT_MS)
                element = page.locator(selector).first
                box = await element.bounding_box()
                if box is None:
                    raise PngUnavailable("nothing to render")
                height = min(MAX_HEIGHT, max(1, int(box["height"] + 0.999)))
                await page.set_viewport_size({"width": max(64, width), "height": height})
                return await page.screenshot(
                    type="png",
                    omit_background=True,
                    clip={"x": 0, "y": 0, "width": float(width), "height": float(height)},
                    animations="disabled",
                    timeout=RENDER_TIMEOUT_MS,
                )
            except PngUnavailable:
                raise
            except Exception as exc:
                log.warning("png render failed", extra={"error": str(exc)[:300]})
                raise PngUnavailable("PNG rendering failed") from exc
            finally:
                await context.close()

    async def close(self) -> None:
        browser, pw = self._browser, self._pw
        self._browser = self._pw = None
        try:
            if browser is not None:
                await browser.close()
        except Exception:  # pragma: no cover - best effort shutdown
            log.debug("browser close failed", exc_info=True)
        try:
            if pw is not None:
                await pw.stop()
        except Exception:  # pragma: no cover
            log.debug("playwright stop failed", exc_info=True)
