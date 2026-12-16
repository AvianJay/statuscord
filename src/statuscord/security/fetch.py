"""SSRF-safe image fetching for server-side rendering (SVG inlining, PNG rasterisation).

Rules:

* ``https`` only, default port only, no credentials in the URL;
* host must be on the configured allowlist (exact match);
* every resolved address must be globally routable (no loopback/private/link-local/...);
* redirects are re-validated hop by hop (max 3);
* bodies are streamed with a hard byte limit;
* only raster images are accepted (PNG, JPEG, GIF, WebP) — verified by magic bytes, never SVG.
"""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import logging
import socket
import time
from collections import OrderedDict
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

log = logging.getLogger(__name__)

_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


class FetchError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class FetchedImage:
    content: bytes
    content_type: str

    def data_uri(self) -> str:
        return f"data:{self.content_type};base64,{base64.b64encode(self.content).decode()}"


def sniff_image_type(data: bytes) -> str | None:
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_url(url: str, allowed_hosts: frozenset[str]) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise FetchError("only https URLs are allowed")
    if parts.username or parts.password:
        raise FetchError("credentials in URL are not allowed")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host or host not in allowed_hosts:
        raise FetchError(f"host not allowed: {host!r}")
    if parts.port not in (None, 443):
        raise FetchError("non-default ports are not allowed")
    return host


async def ensure_public_host(host: str) -> None:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"cannot resolve {host}") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global or address.is_multicast:
            raise FetchError(f"{host} resolves to a non-public address")


class SafeImageFetcher:
    def __init__(
        self,
        allowed_hosts: frozenset[str],
        *,
        max_bytes: int = 8 * 1024 * 1024,
        cache_ttl: float = 600.0,
        cache_max_bytes: int = 64 * 1024 * 1024,
        concurrency: int = 8,
        transport: httpx.AsyncBaseTransport | None = None,
        check_dns: bool = True,
    ) -> None:
        self.allowed_hosts = allowed_hosts
        self.max_bytes = max_bytes
        self.cache_ttl = cache_ttl
        self.cache_max_bytes = cache_max_bytes
        self.check_dns = check_dns
        self._sem = asyncio.Semaphore(concurrency)
        self._cache: OrderedDict[str, tuple[float, FetchedImage]] = OrderedDict()
        self._cache_bytes = 0
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,
            headers={
                "User-Agent": "Statuscord-ImageFetcher/0.1",
                "Accept": "image/png,image/jpeg,image/gif,image/webp",
            },
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _cache_get(self, url: str) -> FetchedImage | None:
        item = self._cache.get(url)
        if item is None:
            return None
        stamp, image = item
        if time.monotonic() - stamp > self.cache_ttl:
            self._cache.pop(url, None)
            self._cache_bytes -= len(image.content)
            return None
        self._cache.move_to_end(url)
        return image

    def _cache_put(self, url: str, image: FetchedImage) -> None:
        if len(image.content) > self.cache_max_bytes // 4:
            return
        old = self._cache.pop(url, None)
        if old:
            self._cache_bytes -= len(old[1].content)
        self._cache[url] = (time.monotonic(), image)
        self._cache_bytes += len(image.content)
        while self._cache_bytes > self.cache_max_bytes and self._cache:
            _, (_, evicted) = self._cache.popitem(last=False)
            self._cache_bytes -= len(evicted.content)

    async def fetch(self, url: str) -> FetchedImage:
        cached = self._cache_get(url)
        if cached is not None:
            return cached
        async with self._sem:
            current = url
            for _hop in range(4):
                host = validate_url(current, self.allowed_hosts)
                if self.check_dns:
                    await ensure_public_host(host)
                async with self._client.stream("GET", current) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308):
                        location = resp.headers.get("location")
                        if not location:
                            raise FetchError("redirect without location")
                        current = urljoin(current, location)
                        continue
                    if resp.status_code != 200:
                        raise FetchError(f"upstream returned HTTP {resp.status_code}")
                    declared = resp.headers.get("content-length")
                    if declared and declared.isdigit() and int(declared) > self.max_bytes:
                        raise FetchError("image too large")
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > self.max_bytes:
                            raise FetchError("image too large")
                        chunks.append(chunk)
                data = b"".join(chunks)
                mime = sniff_image_type(data)
                if mime is None:
                    raise FetchError("not a supported raster image")
                image = FetchedImage(data, mime)
                self._cache_put(url, image)
                return image
            raise FetchError("too many redirects")

    async def data_uri(self, url: str | None) -> str | None:
        """Best-effort inline data URI; returns ``None`` (never raises) when the image is unavailable."""
        if not url:
            return None
        try:
            return (await self.fetch(url)).data_uri()
        except (FetchError, httpx.HTTPError) as exc:
            log.debug("image fetch failed", extra={"url": url, "error": str(exc)})
            return None
