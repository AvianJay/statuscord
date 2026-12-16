"""Serve the dashboard and Card Studio (SvelteKit single-page app built into ``web/build``).

* ``/_app/**``                       build assets; ``/_app/immutable/**`` is hashed and cached for a year.
* ``/dashboard``, ``/dashboard/**``,  the SPA shell ``200.html`` (or a real file from the build with the
  ``/studio``, ``/studio/**``         same path, e.g. ``web/static/dashboard/help.png``).

The build directory is ``$STATUSCORD_WEB_BUILD_DIR`` when set, otherwise the first of
``<repo>/web/build`` (source checkout), ``statuscord/web`` (bundled into a wheel) and
``./web/build`` that contains ``200.html``. Without a build, the SPA routes answer 503 with
instructions instead of failing obscurely.

The shell is sent with a strict Content-Security-Policy. ``npm run build`` already moves SvelteKit's
inline bootstrap script into a file, so ``script-src 'self'`` suffices; any inline script that is
still present (e.g. a plain ``vite build``) is allowed by its SHA-256 hash rather than by
``'unsafe-inline'``.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
from functools import lru_cache
from html import escape
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, Response

BUILD_DIR_ENV = "STATUSCORD_WEB_BUILD_DIR"
SHELL = "200.html"
APP_DIR = "_app"

_PACKAGE_DIR = Path(__file__).resolve().parents[1]  # .../statuscord
_DEFAULT_CANDIDATES = (
    _PACKAGE_DIR.parents[1] / "web" / "build",  # source checkout: <repo>/src/statuscord -> <repo>/web/build
    _PACKAGE_DIR / "web",  # wheel that bundles the build
)

IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
REVALIDATE = "no-cache"

_CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json",
    ".map": "application/json",
    ".webmanifest": "application/manifest+json",
    ".txt": "text/plain; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".avif": "image/avif",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".wasm": "application/wasm",
}  # explicit: Windows' registry-based mimetypes may map .js to text/plain (breaks with nosniff)

_SCRIPT_RE = re.compile(rb"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_SRC_ATTR_RE = re.compile(rb"\ssrc\s*=", re.IGNORECASE)
_DATA_TYPE_RE = re.compile(rb"""\stype\s*=\s*["']?application/(?:ld\+)?json""", re.IGNORECASE)

router = APIRouter(include_in_schema=False)


# ---------------------------------------------------------------------------- build discovery


def build_dir() -> Path:
    """Directory of the SvelteKit build (may not exist)."""
    override = os.environ.get(BUILD_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    candidates = (*_DEFAULT_CANDIDATES, Path.cwd() / "web" / "build")
    for candidate in candidates:
        if (candidate / SHELL).is_file():
            return candidate.resolve()
    return _DEFAULT_CANDIDATES[0]


def safe_join(root: Path, relative: str) -> Path | None:
    """Resolve ``relative`` inside ``root``; ``None`` for traversal, hidden files or missing files."""
    if not relative or len(relative) > 1024 or "\x00" in relative or "\\" in relative or ":" in relative:
        return None
    parts = relative.split("/")
    if any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        return None
    try:
        base = root.resolve()
        candidate = (base / Path(*parts)).resolve()
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(base) or not candidate.is_file():
        return None
    return candidate


def _content_type(path: Path) -> str:
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _file(path: Path, cache_control: str) -> FileResponse:
    return FileResponse(path, media_type=_content_type(path), headers={"Cache-Control": cache_control})


# ---------------------------------------------------------------------------- shell + CSP


def inline_script_hashes(html: bytes) -> list[str]:
    """Base64 SHA-256 of every inline executable ``<script>`` (CSP hash sources)."""
    hashes: list[str] = []
    for attrs, body in _SCRIPT_RE.findall(html):
        if _SRC_ATTR_RE.search(attrs) or _DATA_TYPE_RE.search(attrs) or not body.strip():
            continue
        hashes.append(base64.b64encode(hashlib.sha256(body).digest()).decode())
    return hashes


def content_security_policy(script_hashes: list[str] | tuple[str, ...] = ()) -> str:
    script_src = " ".join(["'self'", *(f"'sha256-{h}'" for h in script_hashes)])
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src {script_src}",
            # Svelte sets style attributes, and the Card Studio preview (an srcdoc iframe, which
            # inherits this policy) is themed with inline <style>. Scripts stay locked down.
            "style-src 'self' 'unsafe-inline'",
            # Avatars, badges and album art come from Discord/Spotify CDNs; blob: for the SVG preview.
            "img-src 'self' data: blob: https:",
            "font-src 'self' data:",
            "connect-src 'self'",
            "media-src 'self'",
            "frame-src 'self'",
            "worker-src 'none'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ]
    )


@lru_cache(maxsize=4)
def _load_shell(path: str, _mtime_ns: int, _size: int) -> tuple[bytes, str]:
    html = Path(path).read_bytes()
    return html, content_security_policy(inline_script_hashes(html))


def _shell_response(root: Path) -> Response:
    shell = root / SHELL
    try:
        stat = shell.stat()
        html, csp = _load_shell(str(shell), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return not_built_response(root)
    return Response(
        html,
        media_type="text/html; charset=utf-8",
        headers={
            "Cache-Control": REVALIDATE,
            "Content-Security-Policy": csp,
            "Cross-Origin-Opener-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
            "X-Frame-Options": "DENY",
        },
    )


_NOT_BUILT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dashboard not built - Statuscord</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0d1a1f;color:#e3eef0;
font:16px/1.55 system-ui,sans-serif}}main{{max-width:34rem;padding:1.5rem}}
h1{{font-size:1.5rem;margin:0 0 .75rem}}code,pre{{font-family:ui-monospace,monospace}}
pre{{background:#0a151a;border:1px solid #24404a;border-radius:10px;
padding:.75rem 1rem;overflow-x:auto}}p{{color:#9ab2b9}}</style></head>
<body><main><h1>The dashboard is not built</h1>
<p>Statuscord's API is running. To build the dashboard, run this from the repository root:</p>
<pre><code>cd web &amp;&amp; npm ci &amp;&amp; npm run build</code></pre>
<p>Then reload this page. Expected build directory: <code>{path}</code>
(override with <code>{env}</code>).</p></main></body></html>
"""


def not_built_response(root: Path) -> HTMLResponse:
    body = _NOT_BUILT.format(path=escape(str(root)), env=BUILD_DIR_ENV)
    return HTMLResponse(
        body,
        status_code=503,
        headers={
            "Cache-Control": "no-store",
            "Retry-After": "60",
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
            ),
        },
    )


# ---------------------------------------------------------------------------- routes


@router.api_route("/_app/{path:path}", methods=["GET", "HEAD"])
async def app_asset(path: str) -> Response:
    root = build_dir()
    found = safe_join(root / APP_DIR, path)
    if found is None:
        return Response(
            "Not Found", status_code=404, media_type="text/plain", headers={"Cache-Control": "no-store"}
        )
    cache = IMMUTABLE_CACHE if path.startswith("immutable/") else REVALIDATE
    return _file(found, cache)


async def _spa(section: str, path: str = "") -> Response:
    root = build_dir()
    if not (root / SHELL).is_file():
        return not_built_response(root)
    if path:
        # Real files from the build win over the shell (e.g. web/static/dashboard/help.png).
        found = safe_join(root, f"{section}/{path}")
        if found is not None and found.suffix.lower() != ".html":
            return _file(found, REVALIDATE)
    return _shell_response(root)


@router.api_route("/dashboard", methods=["GET", "HEAD"])
async def dashboard() -> Response:
    return await _spa("dashboard")


@router.api_route("/dashboard/{path:path}", methods=["GET", "HEAD"])
async def dashboard_deep(path: str) -> Response:
    return await _spa("dashboard", path)


@router.api_route("/studio", methods=["GET", "HEAD"])
async def studio() -> Response:
    return await _spa("studio")


@router.api_route("/studio/{path:path}", methods=["GET", "HEAD"])
async def studio_deep(path: str) -> Response:
    return await _spa("studio", path)
