"""Small in-process TTL cache for rendered outputs (bounded by entry count and total bytes)."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable


class TTLCache:
    def __init__(self, ttl: float = 30.0, max_entries: int = 512, max_bytes: int = 64 * 1024 * 1024) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._data: OrderedDict[str, tuple[float, bytes | str]] = OrderedDict()
        self._bytes = 0
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _size(value: bytes | str) -> int:
        return len(value) if isinstance(value, bytes) else len(value) * 2

    def get(self, key: str) -> bytes | str | None:
        item = self._data.get(key)
        if item is None:
            return None
        stamp, value = item
        if time.monotonic() - stamp > self.ttl:
            self._drop(key)
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: str, value: bytes | str) -> None:
        if self.ttl <= 0:
            return
        size = self._size(value)
        if size > self.max_bytes // 4:
            return
        self._drop(key)
        self._data[key] = (time.monotonic(), value)
        self._bytes += size
        while self._data and (len(self._data) > self.max_entries or self._bytes > self.max_bytes):
            oldest = next(iter(self._data))
            self._drop(oldest)

    def _drop(self, key: str) -> None:
        item = self._data.pop(key, None)
        if item is not None:
            self._bytes -= self._size(item[1])

    def clear(self) -> None:
        self._data.clear()
        self._bytes = 0

    def __len__(self) -> int:
        return len(self._data)

    async def get_or_create[T: (bytes, str)](self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        """Return the cached value or build it once (concurrent callers share the same build)."""
        cached = self.get(key)
        if cached is not None:
            return cached  # type: ignore[return-value]
        lock = self._locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                cached = self.get(key)
                if cached is not None:
                    return cached  # type: ignore[return-value]
                value = await factory()
                self.set(key, value)
                return value
        finally:
            if not lock.locked():
                self._locks.pop(key, None)
