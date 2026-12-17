"""Public product fixtures: response projections, no Discord sessions or image bytes."""

import asyncio
import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from core_helpers import OTHER_ID, USER_ID, call, seed_user
from statuscord.discord.collectibles import parse_product
from statuscord.models.common import utcnow
from statuscord.models.customization import Cosmetic, ProfileImport
from statuscord.models.settings import Visibility
from statuscord.services.collectibles import PRODUCTS, CollectibleResolver

EFFECT = "1409978969670815795"
FRAME = "1574570397293088859"


def product(sku):
    path = Path(__file__).parent / "fixtures" / "collectibles" / f"{sku}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_real_product_shapes():
    raw = product(EFFECT)
    effect = parse_product(EFFECT, raw)
    item = raw["items"][0]
    assert effect.name == "Blast Off" and effect.type == "profile_effect"
    assert effect.static_frame_src == effect.still.src == item["staticFrameSrc"]
    assert effect.reduced_motion_src == item["reducedMotionSrc"]
    assert effect.thumbnail_preview_src == item["thumbnailPreviewSrc"]
    assert effect.animation_type == 1
    assert [(x.loop, x.start, x.duration, x.loop_delay, x.z_index) for x in effect.effects] == [
        (False, 0, 2000, 0, 100),
        (True, 2000, 3000, 0, 101),
    ]
    for layer, original in zip(effect.effects, item["effects"], strict=True):
        assert layer.src == original["src"]
        assert (layer.width, layer.height, layer.position.x, layer.position.y) == (450, 880, 0, 0)
    frame = parse_product(FRAME, product(FRAME))
    assert frame.name == "A Long Winter's Nap" and frame.type == "profile_frame"
    assert frame.store_listing_id == FRAME
    assert frame.item_id is frame.product_id is frame.asset is None
    assert (frame.inner_width, frame.overflow_top, frame.overflow_bottom, frame.overflow_horizontal) == (
        1200,
        295,
        206,
        41,
    )
    assert [(x.type, x.anchor, x.order, x.responsive) for x in frame.layers] == [
        ("staple", "top", "front", False),
        ("staple", "bottom", "front", False),
        ("rail", "center", "back", True),
        ("staple", "top", "back", False),
        ("staple", "bottom", "back", False),
    ]
    assert all(
        x.src == f"https://cdn.discordapp.com/media/v1/collectibles-shop/{FRAME}/{x.id}/static"
        for x in frame.layers
    )


def test_visibility_applies_before_public_lookup(client, runtime):
    requested = []

    def serve(request):
        sku = request.url.path.split("/")[-1]
        requested.append(sku)
        return httpx.Response(200, json=product(sku))

    call(client, runtime.snapshots.collectibles.close)
    runtime.snapshots.collectibles = CollectibleResolver(runtime.repo, transport=httpx.MockTransport(serve))
    call(client, seed_user, runtime)
    data = {
        "version": 2,
        "user_id": USER_ID,
        "profile_frame": {"sku_id": FRAME},
        "profile_effect": {"sku_id": EFFECT},
    }
    call(client, runtime.repo.save_extra, USER_ID, ProfileImport.model_validate(data))
    profile = f"/v1/users/{USER_ID}/profile"

    def visibility(**kwargs):
        call(client, runtime.repo.save_settings, USER_ID, visibility=Visibility(nameplate=False, **kwargs))

    visibility(profile_effect=False, profile_frame=False)
    assert client.get(profile).json()["data"]["cosmetics"] == [] and not requested
    visibility(profile_frame=False)
    visible = client.get(profile).json()["data"]["cosmetics"]
    assert requested == [EFFECT] and len(visible) == 1 and len(visible[0]["effects"]) == 2
    visibility(profile_effect=False)
    visible = client.get(profile).json()["data"]["cosmetics"]
    assert requested == [EFFECT, FRAME] and len(visible) == 1 and len(visible[0]["layers"]) == 5
    visibility()
    html = client.get(f"/embed/{USER_ID}?fragment=1").text
    assert html.count('class="sc-piece ') == 5 and html.count('class="sc-effect sc-anim"') == 2
    effect = product(EFFECT)["items"][0]
    assert effect["reducedMotionSrc"] in html
    assert effect["staticFrameSrc"] in client.get(f"/embed/{USER_ID}?animate=0").text
    assert requested == [EFFECT, FRAME]


@pytest.mark.parametrize("status", [302, 404, 429, 500])
async def test_product_failures_do_not_follow_redirects_or_replace_imports(runtime, status):
    seen = []

    def serve(request):
        seen.append(request.url)
        return httpx.Response(status, headers={"Location": "https://example.org/redirect"})

    await runtime.db.create_all()
    resolver = CollectibleResolver(runtime.repo, transport=httpx.MockTransport(serve))
    try:
        claim = Cosmetic(type="profile_frame", sku_id=FRAME, name="Local")
        assert await resolver._enrich(claim) == claim
        assert await resolver._enrich(claim) == claim
        assert seen == [httpx.URL(PRODUCTS + FRAME)]
    finally:
        await resolver.close()
        await runtime.stop()


@pytest.mark.parametrize("bad", ["sku", "mismatched_item", "host", "duplicate", "geometry", "anchor", "type"])
def test_invalid_metadata_never_becomes_artwork(bad):
    raw = product(FRAME)
    item = raw["items"][0]
    if bad == "sku":
        raw["sku_id"] = EFFECT
    elif bad == "mismatched_item":
        item["sku_id"] = EFFECT
    elif bad == "host":
        raw = product(EFFECT)
        raw["items"][0]["effects"][0]["src"] = "https://example.org/assets/content/" + "a" * 64
    elif bad == "duplicate":
        raw["items"].append(item)
    elif bad == "geometry":
        del item["overflow_top"]
    elif bad == "anchor":
        item["layers"][0]["anchor"] = "unknown"
    else:
        raw["type"] = False
    with pytest.raises(ValueError):
        parse_product(EFFECT if bad == "host" else FRAME, raw)


async def test_shared_cache_across_legacy_imports_users_and_resolver_restart(runtime):
    requests = []

    def serve(request):
        assert request.method == "GET" and str(request.url) in (PRODUCTS + EFFECT, PRODUCTS + FRAME)
        assert not {"authorization", "cookie", "referer"} & set(request.headers)
        sku = request.url.path.split("/")[-1]
        requests.append(sku)
        return httpx.Response(200, json=product(sku), headers={"Set-Cookie": "unwanted=1; Path=/"})

    await runtime.db.create_all()
    await runtime.snapshots.collectibles.close()
    resolver = CollectibleResolver(runtime.repo, transport=httpx.MockTransport(serve))
    runtime.snapshots.collectibles = resolver
    try:
        for uid in (USER_ID, OTHER_ID):
            await seed_user(runtime, user_id=uid, slug=None)
            slots = [
                {"type": "profile_effect", "sku_id": EFFECT},
                {"type": "profile_frame", "sku_id": FRAME},
            ]
            if uid == USER_ID:
                data = {"version": 1, "cosmetics": slots}
            else:
                data = {"version": 2, "profile_frame": slots[1], "profile_effect": slots[0]}
            await runtime.repo.save_extra(uid, ProfileImport.model_validate({"user_id": uid, **data}))
            await runtime.repo.save_settings(uid, visibility=Visibility(nameplate=False))

        async def read(uid):
            snap = await runtime.snapshots.public_snapshot(uid)
            by_kind = {c.type: c for c in snap.profile.cosmetics}
            assert len(by_kind["profile_effect"].effects) == 2
            assert len(by_kind["profile_frame"].layers) == 5
            assert snap.profile.sources["cosmetics"] == "user"

        await asyncio.gather(read(USER_ID), read(OTHER_ID), read(USER_ID))
        await resolver.close()
        runtime.snapshots.collectibles = CollectibleResolver(
            runtime.repo, transport=httpx.MockTransport(serve)
        )
        await read(OTHER_ID)
        assert sorted(requests) == [EFFECT, FRAME]
        owner = await runtime.repo.get_user(OTHER_ID)
        assert owner.imported.profile_frame.layers is None and owner.imported.profile_effect.effects is None
    finally:
        await runtime.stop()


async def test_unavailable_and_stale_catalog_entries(runtime):
    requests = []

    def serve(request):
        requests.append(request.url)
        return httpx.Response(503)

    await runtime.db.create_all()
    resolver = CollectibleResolver(runtime.repo, transport=httpx.MockTransport(serve))
    try:
        effect = Cosmetic(type="profile_effect", sku_id=EFFECT)
        assert await resolver._enrich(effect) == effect
        assert await resolver._enrich(effect) == effect
        invalid = Cosmetic(type="profile_frame", sku_id="invalid")
        assert await resolver._enrich(invalid) == invalid
        assert len(requests) == 1
        frame = parse_product(FRAME, product(FRAME))
        old = utcnow() - timedelta(days=2)
        await runtime.repo.cache_collectible(FRAME, frame.model_dump(exclude_none=True), old, old)
        claim = Cosmetic(type="profile_frame", sku_id=FRAME, expires_at="2099-01-01")
        hydrated = await resolver._enrich(claim)
        assert hydrated.layers == frame.layers and hydrated.expires_at == claim.expires_at
        assert await resolver._enrich(claim) == hydrated
        assert (await runtime.repo.collectible(FRAME)).fetched_at == old
        assert len(requests) == 2
    finally:
        await resolver.close()
        await runtime.stop()


async def test_numeric_layers_matched_by_asset_id_not_guessed_ordinals(runtime):
    def serve(request):
        raw = product(FRAME)
        if not request.url.query:
            for layer in raw["items"][0]["layers"]:
                # Arbitrary sentinels, not asserted to be Discord's integer encoding.
                layer.update(type=71, order=77, anchor=91)
        else:
            raw["items"][0]["layers"].reverse()
        return httpx.Response(200, json=raw)

    await runtime.db.create_all()
    resolver = CollectibleResolver(runtime.repo, transport=httpx.MockTransport(serve))
    try:
        resolved = await resolver._enrich(Cosmetic(type="profile_frame", sku_id=FRAME))
        assert resolved == parse_product(FRAME, product(FRAME))
    finally:
        await resolver.close()
        await runtime.stop()
