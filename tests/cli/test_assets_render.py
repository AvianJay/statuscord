"""``statuscord assets render``: files for every canonical emoji, valid PNGs, manifest."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from statuscord.assets.emoji import canonical_emoji_names, canonical_emoji_specs
from statuscord.cli.raster import MAX_EMOJI_BYTES, png_data_uri, png_dimensions, render_emoji_png


def test_render_png_all_names(
    tmp_path: Path, run_cli: Callable[..., Any], read_png_size: Callable[[bytes], tuple[int, int]]
) -> None:
    out_dir = tmp_path / "out"
    result = run_cli("assets", "render", "--out", str(out_dir))
    assert result.code == 0, result.err

    expected = set(canonical_emoji_names())
    pngs = {p.stem for p in out_dir.glob("*.png")}
    assert pngs == expected
    assert not list(out_dir.glob("*.svg"))
    for name in expected:
        data = (out_dir / f"{name}.png").read_bytes()
        assert read_png_size(data) == (128, 128)
        assert len(data) < MAX_EMOJI_BYTES

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["size"] == 128
    assert {e["name"] for e in manifest["emojis"]} == expected
    for entry in manifest["emojis"]:
        data = (out_dir / entry["file"]).read_bytes()
        assert entry["bytes"] == len(data)
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["size"] == 128


def test_render_both_formats_custom_size(
    tmp_path: Path, run_cli: Callable[..., Any], read_png_size: Callable[[bytes], tuple[int, int]]
) -> None:
    out_dir = tmp_path / "both"
    result = run_cli("assets", "render", "--out", str(out_dir), "--size", "64", "--format", "both")
    assert result.code == 0, result.err
    names = set(canonical_emoji_names())
    assert {p.stem for p in out_dir.glob("*.svg")} == names
    assert read_png_size((out_dir / "mobile_dnd.png").read_bytes()) == (64, 64)
    svg = (out_dir / "status_idle.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and 'width="64"' in svg
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["emojis"]) == 2 * len(names)


def test_render_default_out_dir_is_under_data_dir(cli_settings, run_cli: Callable[..., Any]) -> None:  # type: ignore[no-untyped-def]
    result = run_cli("assets", "render", "--format", "svg")
    assert result.code == 0, result.err
    assert (cli_settings.data_dir / "assets" / "emoji" / "manifest.json").exists()


def test_render_rejects_bad_size(run_cli: Callable[..., Any]) -> None:
    assert run_cli("assets", "render", "--size", "5").code == 2
    assert run_cli("assets", "render", "--size", "abc").code == 2


def test_rendered_emoji_upload_payload() -> None:
    spec = canonical_emoji_specs()[0]
    rendered = render_emoji_png(spec)
    assert png_dimensions(rendered.png) == (128, 128)
    assert len(rendered.sha256) == 64
    assert png_data_uri(rendered.png).startswith("data:image/png;base64,iVBORw0KGgo")
