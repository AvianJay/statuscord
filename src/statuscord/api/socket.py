"""Real-time subscriptions over WebSocket using Lanyard's protocol.

Protocol (matches Lanyard's server behavior, not just its README; see docs/api.md):

* server → ``{"op": 1, "d": {"heartbeat_interval": 30000}}`` (Hello)
* client → ``{"op": 2, "d": {"subscribe_to_id": "..."}}`` / ``subscribe_to_ids: [...]`` (Initialize).
  May be repeated; each Initialize adds subscriptions and gets its own ``INIT_STATE`` for the IDs it named.
* client → ``{"op": 3}`` (Heartbeat). No acknowledgement. The connection is closed after
  ``IDLE_TIMEOUT_S`` seconds without *any* client frame.
* client → ``{"op": 4, "d": {"unsubscribe_from_id"|"unsubscribe_from_ids"|"unsubscribe_from_all": ...}}``
  (Unsubscribe). Unknown shapes are ignored.
* server → ``{"op": 0, "t": "INIT_STATE" | "PRESENCE_UPDATE", "d": {...}}`` (Event, no ``seq``)
* ``?compression=zlib_json`` sends each message as an independent zlib-compressed binary frame.
* Close codes 4004 ``unknown_opcode``, 4005 ``requires_data_object``, 4006 ``invalid_payload``.

Statuscord differences/extensions (Lanyard clients ignore them):

* ``subscribe_to_all`` is refused (4010): Statuscord does not offer a firehose of every user.
* ``PRESENCE_UPDATE`` for multi-ID connections carries an extra top-level ``user_id`` (also available as
  ``d.discord_user.id``, which is what Lanyard clients use).
* ``?format=statuscord`` delivers the normalized Statuscord snapshot instead of Lanyard's shape; in this
  mode events also carry a per-connection ``seq``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import zlib
from dataclasses import dataclass, field
from enum import IntEnum
from typing import TYPE_CHECKING, Any

from starlette.websockets import WebSocket, WebSocketDisconnect, WebSocketState

from ..models.presence import Presence
from ..models.snapshot import UserSnapshot
from ..presence.bus import Event, EventType
from ..security.ratelimit import client_ip
from .lanyard import lanyard_presence

if TYPE_CHECKING:
    from ..runtime import Runtime

log = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_MS = 30_000
IDLE_TIMEOUT_S = 60.0
MAX_MESSAGE_BYTES = 64 * 1024


class Op(IntEnum):
    EVENT = 0
    HELLO = 1
    INITIALIZE = 2
    HEARTBEAT = 3
    UNSUBSCRIBE = 4


class Close(IntEnum):
    # Lanyard
    UNKNOWN_OPCODE = 4004
    REQUIRES_DATA_OBJECT = 4005
    INVALID_PAYLOAD = 4006
    # Statuscord
    IDLE_TIMEOUT = 4008
    TOO_MANY_CONNECTIONS = 4009
    SUBSCRIBE_TO_ALL_UNSUPPORTED = 4010
    TOO_MANY_SUBSCRIPTIONS = 4011
    PAYLOAD_TOO_LARGE = 4012


CLOSE_REASONS: dict[Close, str] = {
    Close.UNKNOWN_OPCODE: "unknown_opcode",
    Close.REQUIRES_DATA_OBJECT: "requires_data_object",
    Close.INVALID_PAYLOAD: "invalid_payload",
    Close.IDLE_TIMEOUT: "idle_timeout",
    Close.TOO_MANY_CONNECTIONS: "too_many_connections",
    Close.SUBSCRIBE_TO_ALL_UNSUPPORTED: "subscribe_to_all_unsupported",
    Close.TOO_MANY_SUBSCRIPTIONS: "too_many_subscriptions",
    Close.PAYLOAD_TOO_LARGE: "payload_too_large",
}


@dataclass(eq=False)
class Connection:
    ws: WebSocket
    ip: str
    native: bool = False
    zlib: bool = False
    ids: set[str] = field(default_factory=set)
    multi: bool = False  # subscribed with subscribe_to_ids at least once
    seq: int = 0
    last_seen: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def send(self, message: dict[str, Any]) -> None:
        text = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        async with self.lock:
            if self.ws.application_state != WebSocketState.CONNECTED:
                return
            if self.zlib:
                await self.ws.send_bytes(zlib.compress(text.encode()))
            else:
                await self.ws.send_text(text)

    async def event(self, name: str, data: Any) -> None:
        message: dict[str, Any] = {"op": Op.EVENT, "t": name, "d": data}
        if self.native:
            self.seq += 1
            message["seq"] = self.seq
        await self.send(message)

    async def close(self, code: Close) -> None:
        with contextlib.suppress(Exception):
            await self.ws.close(code=code, reason=CLOSE_REASONS[code])


class SocketHub:
    def __init__(self, runtime: Runtime) -> None:
        self.rt = runtime
        self.connections: set[Connection] = set()
        self.by_user: dict[str, set[Connection]] = {}
        self._per_ip: dict[str, int] = {}

    # ------------------------------------------------------------------ serialization
    def _payload(self, conn: Connection, snapshot: UserSnapshot) -> dict[str, Any]:
        if conn.native:
            return snapshot.model_dump(mode="json")
        return lanyard_presence(snapshot)

    async def _snapshot(self, user_id: str) -> UserSnapshot | None:
        return await self.rt.snapshots.public_snapshot(user_id)

    # ------------------------------------------------------------------ connection lifecycle
    async def handle(self, ws: WebSocket) -> None:
        settings = self.rt.settings
        ip = client_ip(ws, settings.trust_forwarded_headers)
        await ws.accept()
        if self._per_ip.get(ip, 0) >= settings.websocket_max_connections_per_ip:
            # Accept first so the client sees the close code instead of a bare HTTP 403.
            await ws.close(code=Close.TOO_MANY_CONNECTIONS, reason=CLOSE_REASONS[Close.TOO_MANY_CONNECTIONS])
            return
        conn = Connection(
            ws=ws,
            ip=ip,
            native=ws.query_params.get("format") == "statuscord",
            zlib=ws.query_params.get("compression") == "zlib_json",
        )
        self.connections.add(conn)
        self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        watchdog = asyncio.create_task(self._watchdog(conn))
        try:
            await conn.send({"op": Op.HELLO, "d": {"heartbeat_interval": HEARTBEAT_INTERVAL_MS}})
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                conn.last_seen = time.monotonic()  # any client frame keeps the connection alive
                raw = message.get("text")
                if raw is None and message.get("bytes") is not None:
                    raw = message["bytes"].decode("utf-8", "replace")
                if raw is None:
                    continue
                if len(raw) > MAX_MESSAGE_BYTES:
                    await conn.close(Close.PAYLOAD_TOO_LARGE)
                    break
                if not await self._on_message(conn, raw):
                    break
        except WebSocketDisconnect:
            pass
        except Exception:
            log.exception("websocket handler error")
        finally:
            watchdog.cancel()
            self._drop(conn)

    def _drop(self, conn: Connection) -> None:
        self.connections.discard(conn)
        for uid in conn.ids:
            subs = self.by_user.get(uid)
            if subs:
                subs.discard(conn)
                if not subs:
                    del self.by_user[uid]
        remaining = self._per_ip.get(conn.ip, 1) - 1
        if remaining <= 0:
            self._per_ip.pop(conn.ip, None)
        else:
            self._per_ip[conn.ip] = remaining

    async def _watchdog(self, conn: Connection) -> None:
        try:
            while True:
                await asyncio.sleep(min(5.0, IDLE_TIMEOUT_S / 4))
                if time.monotonic() - conn.last_seen > IDLE_TIMEOUT_S:
                    await conn.close(Close.IDLE_TIMEOUT)
                    return
        except asyncio.CancelledError:
            return

    async def _on_message(self, conn: Connection, raw: str) -> bool:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            await conn.close(Close.INVALID_PAYLOAD)
            return False
        op = msg.get("op")
        if op == Op.HEARTBEAT and not isinstance(op, bool):
            return True
        if op == Op.INITIALIZE and not isinstance(op, bool):
            data = msg.get("d")
            if not isinstance(data, dict) or not data:
                await conn.close(Close.REQUIRES_DATA_OBJECT)
                return False
            return await self._initialize(conn, data)
        if op == Op.UNSUBSCRIBE and not isinstance(op, bool):
            data = msg.get("d")
            if isinstance(data, dict):
                self._unsubscribe(conn, data)
            return True
        await conn.close(Close.UNKNOWN_OPCODE)
        return False

    def _unsubscribe(self, conn: Connection, data: dict[str, Any]) -> None:
        if data.get("unsubscribe_from_all") is True:
            ids = list(conn.ids)
        elif "unsubscribe_from_ids" in data:
            ids = _ids(data.get("unsubscribe_from_ids"))
        elif "unsubscribe_from_id" in data:
            ids = _ids([data.get("unsubscribe_from_id")])
        else:
            return  # unknown shape: ignored, like Lanyard
        for uid in ids:
            conn.ids.discard(uid)
            subs = self.by_user.get(uid)
            if subs is not None:
                subs.discard(conn)
                if not subs:
                    del self.by_user[uid]

    async def _initialize(self, conn: Connection, data: dict[str, Any]) -> bool:
        if "subscribe_to_ids" in data:
            many = data["subscribe_to_ids"]
            if not isinstance(many, list):
                await conn.close(Close.INVALID_PAYLOAD)
                return False
            ids, single = _ids(many), False
        elif "subscribe_to_id" in data:
            ids, single = _ids([data["subscribe_to_id"]]), True
        elif data.get("subscribe_to_all") is True:
            await conn.close(Close.SUBSCRIBE_TO_ALL_UNSUPPORTED)
            return False
        else:
            await conn.close(Close.INVALID_PAYLOAD)
            return False
        if len(conn.ids | set(ids)) > self.rt.settings.websocket_max_subscriptions:
            await conn.close(Close.TOO_MANY_SUBSCRIPTIONS)
            return False

        for uid in ids:
            conn.ids.add(uid)
            self.by_user.setdefault(uid, set()).add(conn)
        if not single:
            conn.multi = True

        if single:
            # Unknown, invalid or non-public IDs get an empty object, like Lanyard's unmonitored users.
            snapshot = await self._snapshot(ids[0]) if ids else None
            await conn.event("INIT_STATE", self._payload(conn, snapshot) if snapshot else {})
        else:
            state: dict[str, Any] = {}
            for uid in ids:
                snapshot = await self._snapshot(uid)
                if snapshot is not None:
                    state[uid] = self._payload(conn, snapshot)
            await conn.event("INIT_STATE", state)
        return True

    # ------------------------------------------------------------------ fan-out
    async def on_event(self, event: Event) -> None:
        subs = self.by_user.get(event.user_id)
        if not subs:
            return
        record = await self.rt.snapshots.public_record(event.user_id)
        withdrawn = record is None
        if record is None:
            if event.type not in (EventType.PUBLICATION, EventType.DELETED):
                return
            # The user withdrew consent: send one final "offline" state, then stop.
            snapshot = await self._withdrawn_snapshot(event.user_id)
            if snapshot is None:
                return
        else:
            if event.type == EventType.PRESENCE and not record.visibility.status:
                return  # Even an offline event would reveal when the hidden presence changed.
            if event.type == EventType.KV and not record.visibility.kv:
                return
            snapshot = await self.rt.snapshots.build(record)
        lanyard_cache: dict[str, Any] | None = None
        native_cache: dict[str, Any] | None = None
        for conn in list(subs):
            if withdrawn:
                self._unsubscribe(conn, {"unsubscribe_from_id": event.user_id})
            if conn.native:
                native_cache = native_cache or snapshot.model_dump(mode="json")
                data = dict(native_cache)
            else:
                lanyard_cache = lanyard_cache or lanyard_presence(snapshot)
                data = dict(lanyard_cache)
            if conn.multi:
                data["user_id"] = event.user_id
            try:
                await conn.event("PRESENCE_UPDATE", data)
            except Exception:
                log.debug("failed to deliver presence update", exc_info=True)

    async def _withdrawn_snapshot(self, user_id: str) -> UserSnapshot | None:
        from ..models.common import snowflake_to_datetime
        from ..models.profile import Profile

        cdn = self.rt.cdn
        url = cdn.default_avatar(user_id)
        profile = Profile.model_validate(
            {
                "id": user_id,
                "username": "",
                "display_name": "",
                "created_at": snowflake_to_datetime(user_id),
                "avatar": {"url": url, "static_url": url},
            }
        )
        return UserSnapshot(user_id=user_id, profile=profile, presence=Presence.offline())

    async def close_all(self) -> None:
        for conn in list(self.connections):
            with contextlib.suppress(Exception):
                await conn.ws.close(code=1001, reason="server shutting down")


def _ids(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    out = []
    for value in values[:1000]:
        text = str(value) if isinstance(value, str | int) and not isinstance(value, bool) else ""
        if text.isdigit() and 15 <= len(text) <= 21:
            out.append(text)
    return out
