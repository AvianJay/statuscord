"""Registry of users whose presence may be collected and published (explicit opt-in only)."""

from __future__ import annotations

from collections.abc import Iterable


class MonitoredUsers:
    """In-memory set of opted-in user IDs, kept in sync through bus events.

    Presence for anyone not in this set is dropped on arrival — being a member of a watched
    guild never authorizes tracking on its own.
    """

    def __init__(self, ids: Iterable[str] = ()) -> None:
        self._ids: set[str] = set(ids)

    def __contains__(self, user_id: object) -> bool:
        return user_id in self._ids

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, user_id: str) -> None:
        self._ids.add(user_id)

    def discard(self, user_id: str) -> None:
        self._ids.discard(user_id)

    def replace(self, ids: Iterable[str]) -> None:
        self._ids = set(ids)

    def snapshot(self) -> frozenset[str]:
        return frozenset(self._ids)
