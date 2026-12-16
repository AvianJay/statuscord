"""FastAPI application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from . import __version__
from .api import auth, linkpreview, me, v1, webapp
from .api.deps import ApiError, api_error_handler
from .api.socket import SocketHub
from .config import Settings, load_settings
from .runtime import Runtime
from .security.ratelimit import RateLimiter

log = logging.getLogger(__name__)

PUBLIC_API_PREFIXES = ("/v1/",)


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        path = request.url.path
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if path.startswith(PUBLIC_API_PREFIXES):
            response.headers.setdefault("Access-Control-Allow-Origin", "*")
            response.headers.setdefault("Access-Control-Expose-Headers", "Retry-After")
        if not (path.startswith("/embed/") or path.startswith("/widget/")):
            # Everything except the embeddable pages refuses to be framed (clickjacking).
            response.headers.setdefault("X-Frame-Options", "DENY")
        return response


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    settings = settings or (runtime.settings if runtime else load_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        rt = app.state.runtime
        await rt.start()
        try:
            yield
        finally:
            await rt.stop()

    app = FastAPI(
        title="Statuscord",
        version=__version__,
        summary="Your presence. Everywhere.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
    )
    rt = runtime or Runtime.build(settings)
    app.state.runtime = rt
    app.state.limiters = {
        "api": RateLimiter(settings.rate_limit_per_minute),
        "kv": RateLimiter(max(10, settings.rate_limit_per_minute // 2)),
        "render": RateLimiter(settings.render_rate_limit_per_minute),
        "auth": RateLimiter(20),
        "dashboard": RateLimiter(240),
        # Discord's unfurler (UA contains "Discordbot") gets a separate, larger per-IP budget so link
        # previews keep working; the UA can be spoofed, so it is still rate limited.
        "crawler": RateLimiter(300),
    }
    rt.hub = SocketHub(rt)

    from .render.engine import RenderEngine  # local import: rendering pulls in templates

    rt.renderer = RenderEngine(rt)

    from .discord.commands import CommandHandler

    if settings.discord_commands_enabled and rt.rest is not None:
        rt.commands = CommandHandler(rt)

    app.add_middleware(SecurityHeaders)
    app.add_exception_handler(ApiError, api_error_handler)

    @app.options("/v1/{path:path}", include_in_schema=False)
    async def preflight(path: str) -> Response:  # CORS preflight for the public API (KV writes)
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, PUT, PATCH, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Authorization, Content-Type",
                "Access-Control-Max-Age": "86400",
            },
        )

    app.include_router(linkpreview.router)
    app.include_router(v1.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(webapp.router)

    from .render import routes as render_routes

    app.include_router(render_routes.router)

    @app.websocket("/socket")
    async def socket(ws: WebSocket) -> None:
        await rt.hub.handle(ws)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> JSONResponse:
        return JSONResponse({"status": "ok", "version": __version__})

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> JSONResponse:
        info = rt.health()
        ready = True
        if rt.settings.runs_collector and rt.gateway is not None:
            ready = info["collector"]["connected"]
        return JSONResponse({"ready": ready, **info}, status_code=200 if ready else 503)

    return app
