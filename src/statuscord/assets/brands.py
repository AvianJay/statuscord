"""Connection-provider brand icons (Discord ``connection.type`` -> ``brand_<type>`` Application Emoji).

Brand logos are trademarks of their owners, so the repository only carries a *manifest*
(``assets/data/brands.json``): which documented connection service maps to which pinned upstream SVG,
its sha256, license, brand color and brand-guideline notes. ``statuscord assets brands fetch``
downloads the pinned files into the (gitignored) data directory and verifies them; this module turns a
verified file into a standalone, color-configured SVG for rasterisation.

Services without a usable source are listed with ``status: "unavailable"`` and a reason. They are
reported, never replaced with look-alike artwork.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET  # noqa: S405 - input is sha256-pinned and checked for DTDs first
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal

MANIFEST_RESOURCE = "brands.json"
CANVAS = 128
MAX_SOURCE_BYTES = 64 * 1024
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,24}$")
_PATH_RE = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9eE.,\s+-]{1,20000}$")
_NUM_RE = re.compile(r"^-?(?:\d+\.?\d*|\.\d+)$")
_SVG_NS = "{http://www.w3.org/2000/svg}"

Tile = Literal["auto", "none", "light", "dark"]


class BrandError(ValueError):
    """Invalid manifest entry or a source file that does not match the pinned geometry rules."""


# --------------------------------------------------------------------------- color math (WCAG 2.x)
def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    h = color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# --------------------------------------------------------------------------- manifest
@dataclass(frozen=True, slots=True)
class BrandSource:
    provider: str
    icon: str
    url: str
    sha256: str
    license: str
    attribution: str


@dataclass(frozen=True, slots=True)
class BrandStyle:
    tile: Tile = "auto"
    glyph_scale: float | None = None  # fraction of the 128px canvas used by the glyph
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Brand:
    type: str
    name: str
    status: Literal["available", "unavailable"]
    color: str | None = None
    color_source: str = ""
    source: BrandSource | None = None
    guidelines: str | None = None
    notes: tuple[str, ...] = ()
    reason: str = ""
    style: BrandStyle = field(default_factory=BrandStyle)
    deprecated: bool = False

    @property
    def emoji_name(self) -> str:
        return brand_emoji_name(self.type)

    @property
    def available(self) -> bool:
        return self.status == "available" and self.source is not None and self.color is not None


@dataclass(frozen=True, slots=True)
class BrandManifest:
    brands: tuple[Brand, ...]
    min_contrast: float
    dark_backgrounds: tuple[str, ...]
    light_backgrounds: tuple[str, ...]
    tile_light: str
    tile_dark: str
    docs_source: str
    data: dict[str, Any]

    def get(self, connection_type: str) -> Brand | None:
        return next((b for b in self.brands if b.type == connection_type), None)

    def available(self) -> list[Brand]:
        return [b for b in self.brands if b.available]

    def unavailable(self) -> list[Brand]:
        return [b for b in self.brands if not b.available]

    def tile_for(self, brand: Brand) -> str | None:
        """Backing tile color, or ``None`` for a bare glyph.

        ``auto`` keeps the bare brand-colored glyph when it reaches ``min_contrast`` against every
        reference Discord background; otherwise it sits on a white tile (dark logos) or a black tile
        (light logos), whichever contrasts more with the brand color.
        """
        tile = brand.style.tile
        if tile == "none":
            return None
        if tile == "light":
            return self.tile_light
        if tile == "dark":
            return self.tile_dark
        assert brand.color is not None
        backgrounds = (*self.dark_backgrounds, *self.light_backgrounds)
        if min(contrast(brand.color, bg) for bg in backgrounds) >= self.min_contrast:
            return None
        light, dark = contrast(brand.color, self.tile_light), contrast(brand.color, self.tile_dark)
        return self.tile_light if light >= dark else self.tile_dark


def brand_emoji_name(connection_type: str) -> str:
    """``brand_<connection type>`` with hyphens replaced by underscores (``amazon-music`` ->
    ``brand_amazon_music``)."""
    return "brand_" + connection_type.replace("-", "_")


DISCORD_EMOJI_NAME = "brand_discord"
"""Discord's own logo on the built-in profile button. Statuscord never fetches or renders it: the
owner uploads it from https://discord.com/branding and ``assets emoji restore`` records its ID."""


def brand_emoji_names(manifest: BrandManifest | None = None) -> list[str]:
    """Every ``brand_*`` name Statuscord uses: all documented services, including unavailable ones
    (so emojis the owner uploads by hand are recognized), plus :data:`DISCORD_EMOJI_NAME`."""
    manifest = manifest or default_manifest()
    return [*(brand.emoji_name for brand in manifest.brands), DISCORD_EMOJI_NAME]


def _parse_brand(raw: dict[str, Any]) -> Brand:
    ctype = str(raw.get("type", ""))
    if not _TYPE_RE.fullmatch(ctype):
        raise BrandError(f"invalid connection type {ctype!r}")
    source = None
    if raw.get("source"):
        s = raw["source"]
        if not str(s["url"]).startswith("https://raw.githubusercontent.com/"):
            raise BrandError(f"{ctype}: sources must be pinned raw.githubusercontent.com URLs")
        if not re.fullmatch(r"[0-9a-f]{64}", str(s["sha256"])):
            raise BrandError(f"{ctype}: invalid sha256")
        source = BrandSource(
            provider=str(s["provider"]),
            icon=str(s["icon"]),
            url=str(s["url"]),
            sha256=str(s["sha256"]),
            license=str(s["license"]),
            attribution=str(s.get("attribution", "")),
        )
    color = raw.get("color")
    if color is not None and not _HEX_RE.fullmatch(str(color)):
        raise BrandError(f"{ctype}: invalid color {color!r}")
    st = raw.get("style") or {}
    tile = st.get("tile", "auto")
    if tile not in ("auto", "none", "light", "dark"):
        raise BrandError(f"{ctype}: invalid tile {tile!r}")
    scale = st.get("glyph_scale")
    if scale is not None and not 0.3 <= float(scale) <= 1.0:
        raise BrandError(f"{ctype}: glyph_scale must be between 0.3 and 1.0")
    status = raw.get("status", "available")
    if status not in ("available", "unavailable"):
        raise BrandError(f"{ctype}: invalid status {status!r}")
    if status == "available" and (source is None or color is None):
        raise BrandError(f"{ctype}: available brands need a source and a color")
    return Brand(
        type=ctype,
        name=str(raw.get("name", ctype)),
        status=status,
        color=str(color) if color else None,
        color_source=str(raw.get("color_source", "")),
        source=source,
        guidelines=raw.get("guidelines"),
        notes=tuple(str(n) for n in raw.get("notes", [])),
        reason=str(raw.get("reason", "")),
        style=BrandStyle(
            tile=tile,
            glyph_scale=float(scale) if scale is not None else None,
            reason=str(st.get("reason", "")),
        ),
        deprecated=bool(raw.get("deprecated", False)),
    )


def parse_manifest(data: dict[str, Any]) -> BrandManifest:
    brands = tuple(_parse_brand(item) for item in data.get("services", []))
    types = [b.type for b in brands]
    if len(types) != len(set(types)):
        raise BrandError("duplicate connection types in the brand manifest")
    refs = data.get("reference_backgrounds") or {}
    tiles = data.get("tiles") or {}
    return BrandManifest(
        brands=brands,
        min_contrast=float(data.get("min_contrast", 2.5)),
        dark_backgrounds=tuple(refs.get("dark", ("#313338", "#1a1a1e"))),
        light_backgrounds=tuple(refs.get("light", ("#ffffff",))),
        tile_light=str(tiles.get("light", "#ffffff")),
        tile_dark=str(tiles.get("dark", "#000000")),
        docs_source=str(data.get("docs_source", "")),
        data=data,
    )


@cache
def default_manifest() -> BrandManifest:
    text = resources.files("statuscord.assets.data").joinpath(MANIFEST_RESOURCE).read_text(encoding="utf-8")
    return parse_manifest(json.loads(text))


# --------------------------------------------------------------------------- source files
def verify_source(brand: Brand, data: bytes) -> None:
    if brand.source is None:
        raise BrandError(f"{brand.type}: no source")
    if len(data) > MAX_SOURCE_BYTES:
        raise BrandError(f"{brand.type}: source file is too large")
    digest = hashlib.sha256(data).hexdigest()
    if digest != brand.source.sha256:
        raise BrandError(
            f"{brand.type}: sha256 mismatch (expected {brand.source.sha256[:12]}…, got {digest[:12]}…)"
        )


def source_path(directory: Path, brand: Brand) -> Path:
    return directory / f"{brand.type}.svg"


@dataclass(frozen=True, slots=True)
class Geometry:
    view_box: tuple[float, float, float, float]
    shapes: tuple[str, ...]  # sanitized inner markup (geometry only, no paint)
    stroke: dict[str, str] | None  # stroke attributes for line icons (e.g. Lucide); None = filled


def _num(value: str | None, what: str) -> str:
    if value is None or not _NUM_RE.fullmatch(value.strip()):
        raise BrandError(f"invalid {what}")
    return value.strip()


def parse_geometry(svg_text: str) -> Geometry:
    """Extract geometry from a single-color icon SVG (Simple Icons / Font Awesome / Lucide).

    Only ``path`` and ``circle`` elements with plain numeric attributes are kept; everything else
    (scripts, styles, links, gradients, embedded images) makes the file invalid.
    """
    lowered = svg_text.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise BrandError("DTDs are not allowed in icon sources")
    try:
        root = ET.fromstring(svg_text)  # noqa: S314 - pinned by sha256, DTDs rejected above
    except ET.ParseError as exc:
        raise BrandError(f"invalid SVG: {exc}") from exc
    if root.tag not in (f"{_SVG_NS}svg", "svg"):
        raise BrandError("root element is not <svg>")
    parts = (root.get("viewBox") or "").replace(",", " ").split()
    if len(parts) != 4:
        raise BrandError("missing viewBox")
    vb = tuple(float(_num(p, "viewBox")) for p in parts)
    if vb[2] <= 0 or vb[3] <= 0:
        raise BrandError("invalid viewBox size")

    stroke = None
    if (root.get("stroke") or "none") != "none":
        stroke = {
            "stroke-width": _num(root.get("stroke-width", "1"), "stroke-width"),
            "stroke-linecap": root.get("stroke-linecap", "butt"),
            "stroke-linejoin": root.get("stroke-linejoin", "miter"),
        }
        if stroke["stroke-linecap"] not in ("butt", "round", "square") or stroke["stroke-linejoin"] not in (
            "miter",
            "round",
            "bevel",
        ):
            raise BrandError("unsupported stroke style")

    shapes: list[str] = []
    for el in root:
        tag = el.tag.removeprefix(_SVG_NS)
        if tag == "title":
            continue
        if tag == "path":
            d = (el.get("d") or "").strip()
            if not _PATH_RE.fullmatch(d):
                raise BrandError("invalid path data")
            rule = el.get("fill-rule")
            if rule not in (None, "nonzero", "evenodd"):
                raise BrandError("invalid fill-rule")
            shapes.append(f'<path d="{d}"' + (f' fill-rule="{rule}"' if rule else "") + "/>")
        elif tag == "circle":
            cx, cy, r = (_num(el.get(a), a) for a in ("cx", "cy", "r"))
            shapes.append(f'<circle cx="{cx}" cy="{cy}" r="{r}"/>')
        else:
            raise BrandError(f"unsupported element <{tag}>")
        if len(el):
            raise BrandError("nested elements are not supported")
    if not shapes:
        raise BrandError("no drawable geometry")
    return Geometry(view_box=vb, shapes=tuple(shapes), stroke=stroke)  # type: ignore[arg-type]


def _fmt(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def compose_svg(
    brand: Brand, geometry: Geometry, manifest: BrandManifest, *, size: int | None = CANVAS
) -> str:
    """Standalone SVG on a transparent 128x128 canvas: brand-colored glyph, optional backing tile."""
    assert brand.color is not None
    tile = manifest.tile_for(brand)
    scale_frac = brand.style.glyph_scale or (0.625 if tile else 0.875)
    box = CANVAS * scale_frac
    minx, miny, w, h = geometry.view_box
    k = box / max(w, h)
    tx = (CANVAS - w * k) / 2 - minx * k
    ty = (CANVAS - h * k) / 2 - miny * k
    dims = f' width="{size}" height="{size}"' if size else ""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS} {CANVAS}"{dims}>']
    if tile:
        out.append(f'<rect width="{CANVAS}" height="{CANVAS}" rx="28" fill="{tile}"/>')
    transform = f"translate({_fmt(tx)} {_fmt(ty)}) scale({_fmt(k)})"
    if geometry.stroke:
        s = geometry.stroke
        paint = (
            f'fill="none" stroke="{brand.color}" stroke-width="{s["stroke-width"]}" '
            f'stroke-linecap="{s["stroke-linecap"]}" stroke-linejoin="{s["stroke-linejoin"]}"'
        )
    else:
        paint = f'fill="{brand.color}"'
    out.append(f'<g transform="{transform}" {paint}>{"".join(geometry.shapes)}</g>')
    out.append("</svg>")
    return "".join(out)


def load_brand_svg(
    brand: Brand, directory: Path, manifest: BrandManifest | None = None, *, size: int | None = CANVAS
) -> str:
    """Read the fetched source for ``brand``, verify its pinned hash and compose the emoji SVG."""
    manifest = manifest or default_manifest()
    path = source_path(directory, brand)
    try:
        data = path.read_bytes()
    except FileNotFoundError as exc:
        raise BrandError(f"{brand.type}: {path} not found (run `statuscord assets brands fetch`)") from exc
    verify_source(brand, data)
    return compose_svg(brand, parse_geometry(data.decode("utf-8")), manifest, size=size)
