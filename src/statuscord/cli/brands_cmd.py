"""``statuscord assets brands`` — connection-provider brand icons for ``brand_<type>`` emojis.

* ``list``  shows every documented Discord connection service, its pinned source, license, guideline
  notes and whether the verified file is present locally.
* ``fetch`` downloads the pinned sources into ``<data_dir>/assets/brands`` and verifies their sha256.

Rendering and uploading reuse ``assets render --brands`` and ``assets emoji sync --brands``.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from pathlib import Path
from typing import Any

import httpx

from ..assets.brands import MAX_SOURCE_BYTES, BrandError, default_manifest, source_path, verify_source
from ..config import Settings
from .common import CliError, err, out

USER_AGENT = "statuscord-assets (+https://github.com/AvianJay/statuscord)"


def brand_dir(settings: Settings, override: str | Path | None) -> Path:
    return Path(override) if override else settings.data_dir / "assets" / "brands"


def cmd_list(args: argparse.Namespace, settings: Settings, **_: Any) -> int:
    manifest = default_manifest()
    directory = brand_dir(settings, args.dir)
    out(f"Discord connection services ({manifest.docs_source})")
    out(f"Local sources: {directory}")
    out("")
    for brand in manifest.brands:
        if brand.available:
            assert brand.source is not None
            path = source_path(directory, brand)
            state = "missing"
            if path.is_file():
                try:
                    verify_source(brand, path.read_bytes())
                    state = "verified"
                except BrandError:
                    state = "MISMATCH"
            tile = manifest.tile_for(brand) or "none"
            out(
                f"  {brand.emoji_name:<20} {brand.name:<20} {brand.source.provider}:{brand.source.icon} "
                f"{brand.color} tile={tile} [{state}]"
            )
            if args.verbose:
                out(f"      license: {brand.source.license}")
                if brand.guidelines:
                    out(f"      guidelines: {brand.guidelines}")
                for note in brand.notes:
                    out(f"      note: {note}")
        else:
            out(f"  {brand.emoji_name:<20} {brand.name:<20} UNAVAILABLE: {brand.reason}")
    available, unavailable = manifest.available(), manifest.unavailable()
    out("")
    out(
        f"{len(available)} available, {len(unavailable)} unavailable "
        f"({', '.join(b.type for b in unavailable) or 'none'})"
    )
    return 0


async def _fetch(directory: Path, transport: httpx.AsyncBaseTransport | None) -> tuple[int, list[str]]:
    manifest = default_manifest()
    fetched = 0
    problems: list[str] = []
    async with httpx.AsyncClient(
        transport=transport, timeout=20, follow_redirects=False, headers={"User-Agent": USER_AGENT}
    ) as client:
        for brand in manifest.available():
            assert brand.source is not None
            target = source_path(directory, brand)
            if target.is_file():
                try:
                    verify_source(brand, target.read_bytes())
                    out(f"  ok      {brand.type:<14} already verified")
                    fetched += 1
                    continue
                except BrandError:
                    pass
            try:
                response = await client.get(brand.source.url)
                data = response.content
                if response.status_code != 200:
                    raise BrandError(f"{brand.type}: HTTP {response.status_code}")
                if len(data) > MAX_SOURCE_BYTES:
                    raise BrandError(f"{brand.type}: response too large")
                verify_source(brand, data)
            except (httpx.HTTPError, BrandError) as exc:
                problems.append(str(exc))
                out(f"  FAILED  {brand.type:<14} {exc}")
                continue
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
            fetched += 1
            out(
                f"  fetched {brand.type:<14} {brand.source.provider}:{brand.source.icon} "
                f"sha256 {hashlib.sha256(data).hexdigest()[:12]}"
            )
    return fetched, problems


def cmd_fetch(
    args: argparse.Namespace, settings: Settings, transport: httpx.AsyncBaseTransport | None = None, **_: Any
) -> int:
    directory = brand_dir(settings, args.dir)
    out(f"Fetching pinned brand sources into {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    fetched, problems = asyncio.run(_fetch(directory, transport))
    unavailable = default_manifest().unavailable()
    out("")
    out(
        f"{fetched} verified; {len(problems)} failed; {len(unavailable)} unavailable by policy "
        f"({', '.join(b.type for b in unavailable) or 'none'}) - see `statuscord assets brands list -v`"
    )
    if problems:
        for problem in problems:
            err(f"error: {problem}")
        return 1
    return 0


def add_brands_parser(sub: Any) -> None:
    brands = sub.add_parser("brands", help="connection-provider brand icons (brand_<type> emojis)")
    bsub = brands.add_subparsers(dest="brands_command", metavar="{list,fetch}", required=True)

    p = bsub.add_parser("list", help="show documented connection services, sources, licenses and status")
    p.add_argument("--dir", metavar="DIR", help="brand source directory (default: <data_dir>/assets/brands)")
    p.add_argument("-v", "--verbose", action="store_true", help="also show licenses and guideline notes")
    p.set_defaults(handler=cmd_list)

    p = bsub.add_parser("fetch", help="download the pinned brand SVGs and verify their sha256")
    p.add_argument("--dir", metavar="DIR", help="brand source directory (default: <data_dir>/assets/brands)")
    p.set_defaults(handler=cmd_fetch)


def brand_specs_or_fail(settings: Settings, directory: str | Path | None):  # type: ignore[no-untyped-def]
    """Specs for ``--brands`` options; raises :class:`CliError` if any available source is missing."""
    from ..assets.emoji import brand_emoji_specs

    specs, problems = brand_emoji_specs(brand_dir(settings, directory))
    if problems:
        raise CliError(
            "brand sources are missing or invalid (run `statuscord assets brands fetch`):\n  "
            + "\n  ".join(problems)
        )
    return specs
