"""Detected games: duplicate gateway entries collapse and the application icon stands in for art."""

import httpx

from statuscord.discord.cdn import Cdn
from statuscord.discord.normalize import normalize_presence
from statuscord.models.settings import Visibility
from statuscord.privacy.visibility import filter_presence
from statuscord.render.viewmodel import build_view
from statuscord.services.appicons import AppIconResolver

APP = "1580797014831005918"
ICON = "d38a2e0b553a99865fe07ce592cafcbf"


def detected(activity_id: str, start: int) -> dict:
    return {
        "id": activity_id,
        "type": 0,
        "name": "Drunken Goddess Reflux",
        "application_id": APP,
        "created_at": start,
        "timestamps": {"start": start},
    }


def presence(*activities: dict):
    raw = {"status": "online", "client_status": {"desktop": "online"}, "activities": list(activities)}
    return normalize_presence(raw, Cdn())


def resolver(calls: list[str], status: int = 200) -> AppIconResolver:
    def serve(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert "authorization" not in request.headers
        return httpx.Response(status, json={"id": APP, "icon": ICON})

    return AppIconResolver(Cdn(), transport=httpx.MockTransport(serve))


def test_duplicate_detected_game_is_listed_once():
    p = presence(detected("a", 1798421757490), detected("b", 1798421757341))
    assert len(p.activities) == 2  # raw (Lanyard) output stays faithful to the gateway
    assert [a.id for a in p.rich_activities()] == ["a"]


def test_distinct_activities_survive_dedupe():
    other = {**detected("c", 1), "details": "In a match"}
    assert len(presence(detected("a", 1), other).rich_activities()) == 2


async def test_application_icon_fills_missing_artwork():
    calls: list[str] = []
    icons = resolver(calls)
    p = await icons.enrich(presence(detected("a", 1), detected("b", 2)))
    url = f"https://cdn.discordapp.com/app-icons/{APP}/{ICON}.png?size=160"
    assert [a.application_icon_url for a in p.activities] == [url, url]
    assert p.activities[0].raw is not None and "application_icon_url" not in p.activities[0].raw
    await icons.enrich(p)
    assert calls == [f"/api/v10/applications/{APP}/rpc"]  # one lookup, then cached
    await icons.close()


async def test_activity_with_artwork_is_left_alone():
    calls: list[str] = []
    icons = resolver(calls)
    art = {**detected("a", 1), "assets": {"large_image": "565944799468945408"}}
    p = await icons.enrich(presence(art))
    assert p.activities[0].application_icon_url is None and calls == []
    await icons.close()


async def test_failed_lookup_keeps_placeholder():
    calls: list[str] = []
    icons = resolver(calls, status=500)
    p = presence(detected("a", 1))
    assert await icons.enrich(p) is p
    await icons.enrich(p)
    assert len(calls) == 1  # failures are cached briefly too
    await icons.close()


async def test_icon_reaches_the_card(runtime):
    from dataclasses import replace

    from core_helpers import USER_ID, seed_user

    await runtime.db.create_all()
    await seed_user(runtime, USER_ID)
    record = await runtime.repo.get_user(USER_ID)
    await runtime.store.set(USER_ID, presence(detected("a", 1), detected("b", 2)))
    calls: list[str] = []
    runtime.snapshots.app_icons = resolver(calls)
    vm = build_view(await runtime.snapshots.build(record))
    assert len(vm.activities) == 1
    assert vm.activities[0].large_image == f"https://cdn.discordapp.com/app-icons/{APP}/{ICON}.png?size=160"

    hidden = replace(record, visibility=Visibility(activity_details=False))
    snap = await runtime.snapshots.build(hidden)
    assert snap.presence.activities[0].application_icon_url is None  # artwork counts as a detail
    assert filter_presence(snap.presence, hidden.visibility).activities
    await runtime.stop()
