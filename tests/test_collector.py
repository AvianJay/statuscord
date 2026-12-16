import pytest

from core_helpers import OTHER_ID, USER_ID, gateway_presence
from statuscord.discord.cdn import Cdn
from statuscord.discord.collector import PresenceCollector
from statuscord.models import Status
from statuscord.presence.bus import Event, EventType, MemoryEventBus
from statuscord.presence.monitor import MonitoredUsers
from statuscord.presence.store import MemoryPresenceStore


@pytest.fixture
def setup():
    store, bus, monitored = MemoryPresenceStore(), MemoryEventBus(), MonitoredUsers([USER_ID])
    events: list[Event] = []

    async def record(event: Event) -> None:
        events.append(event)

    bus.subscribe(record)
    collector = PresenceCollector(
        store=store, bus=bus, monitored=monitored, cdn=Cdn(), home_guild_ids=[1111111111111111111]
    )
    return collector, store, events, monitored


async def test_unmonitored_presence_is_dropped(setup) -> None:
    collector, store, events, _ = setup
    await collector.handle_dispatch("PRESENCE_UPDATE", gateway_presence(OTHER_ID))
    assert await store.get(OTHER_ID) is None
    assert events == []
    assert collector.stats["dropped_unmonitored"] == 1


async def test_monitored_presence_is_stored_and_published(setup) -> None:
    collector, store, events, _ = setup
    await collector.handle_dispatch("PRESENCE_UPDATE", gateway_presence())
    stored = await store.get(USER_ID)
    assert stored is not None and stored.status == Status.ONLINE
    assert [e.type for e in events] == [EventType.PRESENCE]


async def test_duplicate_presence_from_other_guild_not_republished(setup) -> None:
    collector, _, events, _ = setup
    await collector.handle_dispatch("PRESENCE_UPDATE", gateway_presence())
    await collector.handle_dispatch("PRESENCE_UPDATE", gateway_presence())
    assert len(events) == 1


async def test_presence_from_unwatched_guild_ignored(setup) -> None:
    collector, store, _, _ = setup
    raw = gateway_presence()
    raw["guild_id"] = "2222222222222222222"
    await collector.handle_dispatch("PRESENCE_UPDATE", raw)
    assert await store.get(USER_ID) is None


async def test_guild_create_requests_missing_monitored_users(setup) -> None:
    collector, store, _, monitored = setup
    monitored.add(OTHER_ID)
    requested: list[tuple[int, list[str]]] = []

    async def request(guild_id: int, ids: list[str]) -> None:
        requested.append((guild_id, ids))

    collector.request_members = request
    await collector.handle_dispatch(
        "GUILD_CREATE", {"id": "1111111111111111111", "presences": [gateway_presence()], "members": []}
    )
    assert await store.get(USER_ID) is not None
    assert requested == [(1111111111111111111, [OTHER_ID])]


async def test_member_remove_forgets_presence(setup) -> None:
    collector, store, events, _ = setup
    await collector.handle_dispatch("PRESENCE_UPDATE", gateway_presence())
    await collector.handle_dispatch(
        "GUILD_MEMBER_REMOVE", {"guild_id": "1111111111111111111", "user": {"id": USER_ID}}
    )
    assert await store.get(USER_ID) is None
    assert len(events) == 2


async def test_user_fields_in_presence_trigger_profile_hook(setup) -> None:
    collector, _, _, _ = setup
    seen: list[tuple[str, dict]] = []

    async def hook(uid: str, user: dict) -> None:
        seen.append((uid, user))

    collector.on_user_update = hook
    raw = gateway_presence()
    raw["user"] = {"id": USER_ID, "username": "newname", "avatar": "abc"}
    await collector.handle_dispatch("PRESENCE_UPDATE", raw)
    assert seen and seen[0][1]["username"] == "newname"
