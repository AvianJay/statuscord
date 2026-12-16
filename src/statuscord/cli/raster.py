"""SVG -> PNG rasterisation of emoji assets and the ``assets render`` command.

PNG output needs the optional ``resvg-py`` dependency (``uv sync --extra assets``).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import struct
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..assets.emoji import EmojiSpec, canonical_emoji_specs
from ..config import Settings
from .common import CliError, out

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
EMOJI_SIZE = 128
MAX_EMOJI_BYTES = 256 * 1024  # Discord limit for (application) emoji uploads
MIN_RENDER_SIZE = 16
MAX_RENDER_SIZE = 1024


def rasterize(svg: str, size: int) -> bytes:
    """Render ``svg`` to a ``size`` x ``size`` PNG."""
    try:
        import resvg_py
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise CliError(
            "PNG rendering needs resvg-py: install it with `uv sync --extra assets` "
            "(or `pip install 'statuscord[assets]'`), or use --format svg"
        ) from exc
    try:
        data = resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size, skip_system_fonts=True)
    except ValueError as exc:
        raise CliError(f"failed to rasterise SVG: {exc}") from exc
    return bytes(data)


def png_dimensions(data: bytes) -> tuple[int, int]:
    """(width, height) from the IHDR chunk; raises ``ValueError`` if ``data`` is not a PNG."""
    if len(data) < 24 or data[:8] != PNG_MAGIC or data[12:16] != b"IHDR":
        raise ValueError("not a PNG image")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def png_data_uri(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


@dataclass(frozen=True, slots=True)
class RenderedEmoji:
    spec: EmojiSpec
    png: bytes

    @property
    def sha256(self) -> str:
        return sha256_hex(self.png)


def render_emoji_png(spec: EmojiSpec, size: int = EMOJI_SIZE) -> RenderedEmoji:
    """Render one canonical emoji and check it is a ``size`` x ``size`` PNG under the upload limit."""
    data = rasterize(spec.svg(size), size)
    dims = png_dimensions(data)
    if dims != (size, size):
        raise CliError(f"{spec.name}: rendered {dims[0]}x{dims[1]}, expected {size}x{size}")
    if size == EMOJI_SIZE and len(data) >= MAX_EMOJI_BYTES:
        raise CliError(f"{spec.name}: PNG is {len(data)} bytes, Discord requires < {MAX_EMOJI_BYTES}")
    return RenderedEmoji(spec=spec, png=data)


# --------------------------------------------------------------------------- assets render
def _render_size(value: str) -> int:
    try:
        size = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid size {value!r}") from exc
    if not MIN_RENDER_SIZE <= size <= MAX_RENDER_SIZE:
        raise argparse.ArgumentTypeError(f"size must be between {MIN_RENDER_SIZE} and {MAX_RENDER_SIZE}")
    return size


def add_render_parser(sub: Any) -> None:
    p = sub.add_parser(
        "render",
        help="render all platform/status emoji images to files",
        description="Render every canonical emoji (platform x status and status-only "
        "indicators) to PNG and/or SVG files plus a manifest.json.",
    )
    p.add_argument("--out", metavar="DIR", help="output directory (default: <data_dir>/assets/emoji)")
    p.add_argument(
        "--size", type=_render_size, default=EMOJI_SIZE, help="square size in pixels (default: 128)"
    )
    p.add_argument(
        "--format",
        choices=("png", "svg", "both"),
        default="png",
        dest="fmt",
        help="file format(s) to write (default: png)",
    )
    p.add_argument(
        "--brands",
        action="store_true",
        help="render the brand_<type> connection emojis instead (needs `assets brands fetch`)",
    )
    p.add_argument(
        "--brand-dir", metavar="DIR", help="brand source directory (default: <data_dir>/assets/brands)"
    )
    p.set_defaults(handler=cmd_render)


def cmd_render(args: argparse.Namespace, settings: Settings, **_: Any) -> int:
    brands = getattr(args, "brands", False)
    default_out = settings.data_dir / "assets" / ("brand-emoji" if brands else "emoji")
    out_dir = Path(args.out) if args.out else default_out
    size: int = args.size
    if brands:
        from .brands_cmd import brand_specs_or_fail

        specs = brand_specs_or_fail(settings, getattr(args, "brand_dir", None))
    else:
        specs = canonical_emoji_specs()
    formats = ("png", "svg") if args.fmt == "both" else (args.fmt,)
    out_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for spec in specs:
        svg = spec.svg(size)
        for fmt in formats:
            data = rasterize(svg, size) if fmt == "png" else svg.encode("utf-8")
            if fmt == "png":
                png_dimensions(data)  # sanity check
            file_name = f"{spec.name}.{fmt}"
            (out_dir / file_name).write_bytes(data)
            entries.append(
                {
                    "name": spec.name,
                    "file": file_name,
                    "format": fmt,
                    "sha256": sha256_hex(data),
                    "bytes": len(data),
                    "size": size,
                    "kind": spec.kind,
                    "platform": spec.platform,
                    "status": spec.status,
                }
            )

    manifest = {
        "version": 1,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "size": size,
        "formats": list(formats),
        "emojis": entries,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    names = len({e["name"] for e in entries})
    out(f"Rendered {names} emojis ({', '.join(formats)}, {size}x{size}) to {out_dir}")
    out(f"Manifest: {out_dir / 'manifest.json'}")
    return 0
