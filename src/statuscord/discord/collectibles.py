"""Project a public Discord collectible product onto one exact equipped SKU."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from ..models.customization import Cosmetic, EffectLayer, FrameLayer, LayerSource, Position, asset_url
from .cdn import DEFAULT_CDN

KINDS = {1: "profile_effect", 3: "profile_frame"}
_RASTER = r"(?:png|apng|webp|gif|jpe?g)"


def snowflake(value: object) -> str | None:
    if isinstance(value, str | int) and re.fullmatch(r"[1-9][0-9]{14,19}", str(value)) and int(value) < 2**64:
        return str(value)
    return None


def artwork_url(sku: str | None, src: str) -> str | None:
    """Canonical raster paths only. Never pass through a supplied origin, query or fragment."""
    key = urlsplit(src).path.lstrip("/")
    if ".." in key or "//" in key:
        return None
    if re.fullmatch(rf"assets/content/[a-fA-F0-9]{{64}}(?:\.{_RASTER})?", key):
        return f"{DEFAULT_CDN}/{key}"
    if re.fullmatch(rf"assets/(?:profile_effects|collectibles)/[\w./-]+\.{_RASTER}", key, re.ASCII):
        return f"{DEFAULT_CDN}/{key}"
    shop = re.fullmatch(
        r"media/v1/collectibles-shop/([0-9]{15,21})/(?:[\w-]+/)?(static|animated)", key, re.ASCII
    )
    if shop and sku == shop[1]:
        return f"{DEFAULT_CDN}/{key}"
    return None


def _image(sku: str, src: Any) -> str | None:
    if src is None:
        return None
    if not isinstance(src, str) or not (url := artwork_url(sku, asset_url(src))):
        raise ValueError("unexpected collectible artwork")
    return url


def _animation(sku: str, row: dict[str, Any]) -> EffectLayer:
    pos = row.get("position")
    if pos is not None and not isinstance(pos, dict):
        raise ValueError("invalid effect position")
    src = _image(sku, row.get("src"))
    if not src:
        raise ValueError("missing effect source")
    return EffectLayer(
        src=src,
        width=row.get("width"),
        height=row.get("height"),
        position=Position(x=pos.get("x"), y=pos.get("y")) if pos else None,
        duration=row.get("duration"),
        start=row.get("start"),
        loop=row.get("loop"),
        loop_delay=row.get("loopDelay", row.get("loop_delay")),
        z_index=row.get("zIndex", row.get("z_index")),
    )


class NumericFrameLayer(ValueError):
    """The integer-only schema does not publish enum ordinals. Need a named representation."""


def _frame_layer(sku: str, row: dict[str, Any], named: dict[str, FrameLayer]) -> FrameLayer:
    layer_id = snowflake(row.get("id"))
    if not layer_id:
        raise ValueError("invalid frame asset ID")

    def field(key: str) -> Any:
        value = row.get(key)
        if type(value) is int or (isinstance(value, str) and value.isdecimal()):
            # Match the *asset*, never guess an enum from its array index or image dimensions.
            if layer_id not in named:
                raise NumericFrameLayer
            return getattr(named[layer_id], key)
        return value

    return FrameLayer(
        id=layer_id,
        src=f"{DEFAULT_CDN}/media/v1/collectibles-shop/{sku}/{layer_id}/static",
        type=field("type"),
        order=field("order"),
        anchor=field("anchor"),
        responsive=row.get("responsive", False),
    )


def parse_product(sku: str, product: Any, *, reference: Cosmetic | None = None) -> Cosmetic:
    """Never treat a bundle, another item, or a submitted claim as the requested public product."""
    if not snowflake(sku) or not isinstance(product, dict) or snowflake(product.get("sku_id")) != sku:
        raise ValueError("product SKU mismatch")
    kind = product.get("type")
    items = product.get("items")
    if type(kind) is not int or kind not in KINDS or not isinstance(items, list):
        raise ValueError("unsupported collectible product")
    matches = [
        i
        for i in items
        if isinstance(i, dict)
        and type(i.get("type")) is int
        and i["type"] == kind
        and snowflake(i.get("sku_id")) == sku
    ]
    if len(matches) != 1:
        raise ValueError("expected one matching product item")
    item = matches[0]
    metadata: dict[str, Any] = {
        "type": KINDS[kind],
        "sku_id": sku,
        "product_id": snowflake(product.get("id")),
        "item_id": snowflake(item.get("id")),
        "store_listing_id": snowflake(product.get("store_listing_id")),
        "name": item.get("title") or product.get("name"),
        "label": item.get("accessibilityLabel") or item.get("label"),
        "description": item.get("description") or product.get("summary"),
        "asset": item.get("asset"),
    }
    layers = item.get("effects" if kind == 1 else "layers")
    if not isinstance(layers, list) or not all(isinstance(layer, dict) for layer in layers):
        raise ValueError("missing collectible layers")
    if kind == 1:
        static = _image(sku, item.get("staticFrameSrc"))
        reduced = _image(sku, item.get("reducedMotionSrc"))
        still = static or reduced
        if not layers and not still:
            raise ValueError("empty profile effect")
        metadata.update(
            animation_type=item.get("animationType"),
            static_frame_src=static,
            reduced_motion_src=reduced,
            thumbnail_preview_src=_image(sku, item.get("thumbnailPreviewSrc")),
            still=LayerSource(src=still) if still else None,
            effects=[_animation(sku, layer) for layer in layers],
        )
    else:
        if not layers:
            raise ValueError("empty profile frame")
        for key in ("inner_width", "overflow_top", "overflow_bottom", "overflow_horizontal"):
            n = item.get(key)
            if type(n) is not int or not (0 if key != "inner_width" else 1) <= n <= 65535:
                raise ValueError("missing or invalid frame geometry")
            metadata[key] = n
        named = {}
        if reference and reference.sku_id == sku and reference.type == "profile_frame":
            named = {layer.id: layer for layer in reference.layers or [] if layer.id}
        metadata["layers"] = [_frame_layer(sku, layer, named) for layer in layers]
    return Cosmetic.model_validate(metadata)
