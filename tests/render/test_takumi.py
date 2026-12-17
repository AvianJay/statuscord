"""Takumi PNG backend: CLI contract (stand-in process), sandboxing, fonts, and the shared document."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import zlib
from pathlib import Path

import pytest

from core_helpers import USER_ID, call, gateway_presence, seed_user
from statuscord.models import AvatarDecoration, ImageRef
from statuscord.render.png import PngUnavailable
from statuscord.render.takumi import DOCUMENT_CSS, TakumiRasterizer, png_size, resolve_fonts

# A stand-in for the takumi CLI. The child environment is filtered, so behaviour comes from mode.json
# next to the script, and what the process saw is written to record.json.
FAKE_CLI = r"""
import json, os, struct, sys, time, zlib
here = os.path.dirname(os.path.abspath(__file__))
mode = json.load(open(os.path.join(here, "mode.json")))["mode"]
if sys.argv[1:] == ["--version"]:
    print("takumi 0.0.0-test")
    sys.exit(0)
document = sys.stdin.buffer.read()
with open(os.path.join(here, "record.json"), "w", encoding="utf-8") as fh:
    json.dump({"argv": sys.argv[1:], "env": sorted(os.environ), "document": document.decode()}, fh)
if mode == "fail":
    sys.stderr.write("error: the document tried to read a file outside the granted directories\n")
    sys.exit(3)
if mode == "garbage":
    sys.stdout.buffer.write(b"not a png")
    sys.exit(0)
if mode == "sleep":
    time.sleep(30)
width = int(sys.argv[sys.argv.index("--width") + 1]) * 2
def chunk(kind, data):
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)
raw = b"".join(b"\x00" + b"\x00" * 4 * width for _ in range(8))
header = chunk(b"IHDR", struct.pack(">IIBBBBB", width, 8, 8, 6, 0, 0, 0))
sys.stderr.write("warning: ignored the property `widht`\n")
body = chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
sys.stdout.buffer.write(b"\x89PNG\r\n\x1a\n" + header + body)
"""


class FakeCli:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.script = folder / "fake_takumi.py"
        self.script.write_text(FAKE_CLI, encoding="utf-8")
        self.mode("ok")

    def mode(self, mode: str) -> None:
        (self.folder / "mode.json").write_text(json.dumps({"mode": mode}), encoding="utf-8")

    def rasterizer(self, **kwargs) -> TakumiRasterizer:
        return TakumiRasterizer(command=[sys.executable, str(self.script)], **kwargs)

    def record(self) -> dict:
        return json.loads((self.folder / "record.json").read_text(encoding="utf-8"))


@pytest.fixture
def fake_cli(tmp_path: Path) -> FakeCli:
    folder = tmp_path / "cli"
    folder.mkdir()
    return FakeCli(folder)


async def test_cli_contract_and_sandbox(fake_cli, tmp_path, monkeypatch):
    monkeypatch.setenv("STATUSCORD_DISCORD_BOT_TOKEN", "must-not-reach-the-child")
    fonts = [tmp_path / "NotoSans-Regular.ttf", tmp_path / "NotoColorEmoji.ttf"]
    png = await fake_cli.rasterizer(fonts=fonts).render("<p>hello 你好 🎮</p>", 300)
    assert png_size(png) == (600, 8)
    seen = fake_cli.record()
    argv = seen["argv"]
    assert argv[:4] == ["image", "-", "-o", "-"]
    flags = dict(zip(argv[4::2], argv[5::2], strict=False))
    assert flags["--format"] == "png" and flags["--width"] == "300" and flags["--dpr"] == "2"
    assert flags["--selector"] == ".sc-root"
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--font"] == [str(f) for f in fonts]
    # The document comes from stdin and may read no directory; takumi never fetches URLs itself.
    assert "--root" not in argv and "--allow-read" not in argv
    assert seen["document"] == "<p>hello 你好 🎮</p>"
    assert "STATUSCORD_DISCORD_BOT_TOKEN" not in seen["env"]
    assert not [k for k in seen["env"] if k.startswith("STATUSCORD_")]


@pytest.mark.parametrize("mode", ["fail", "garbage"])
async def test_failures_raise_png_unavailable(fake_cli, mode):
    fake_cli.mode(mode)
    with pytest.raises(PngUnavailable):
        await fake_cli.rasterizer().render("<p>x</p>", 300)


async def test_timeout_kills_the_process(fake_cli):
    fake_cli.mode("sleep")
    with pytest.raises(PngUnavailable, match="timed out"):
        await fake_cli.rasterizer(timeout=1.0).render("<p>x</p>", 300)


async def test_missing_executable_and_version(fake_cli, tmp_path):
    missing = TakumiRasterizer(executable=str(tmp_path / "no-such-takumi"))
    with pytest.raises(PngUnavailable, match="not found"):
        await missing.render("<p>x</p>", 300)
    assert await missing.version() is None
    assert await fake_cli.rasterizer().version() == "takumi 0.0.0-test"


def test_font_resolution_order(tmp_path):
    folder = tmp_path / "fonts"
    folder.mkdir()
    names = [
        "NotoColorEmoji.ttf",
        "NotoSansMono-Regular.ttf",
        "NotoSerif-Regular.ttf",
        "NotoSansCJK-Regular.ttc",
        "NotoSans-Bold.ttf",
        "NotoSans-Regular.ttf",
        "README.txt",
    ]
    for name in names:
        (folder / name).write_bytes(b"")
    order = [p.name for p in resolve_fonts([str(folder)])]
    # Sans first (takumi answers generic families with the first font), colour emoji last.
    assert order == [
        "NotoSans-Bold.ttf",
        "NotoSans-Regular.ttf",
        "NotoSansCJK-Regular.ttc",
        "NotoSerif-Regular.ttf",
        "NotoSansMono-Regular.ttf",
        "NotoColorEmoji.ttf",
    ]
    explicit = resolve_fonts([str(folder / "NotoColorEmoji.ttf"), str(tmp_path / "missing.ttf"), str(folder)])
    assert explicit[0].name == "NotoColorEmoji.ttf" and len(explicit) == 6


def test_fonts_are_chosen_per_document(tmp_path):
    names = [
        "NotoSans-Regular.ttf",
        "NotoSansCJK-Regular.ttc",
        "NotoSansArabic-Regular.ttf",
        "NotoSansMath-Regular.ttf",
        "NotoColorEmoji.ttf",
        "Custom.ttf",
    ]
    rasterizer = TakumiRasterizer(fonts=[tmp_path / n for n in names])

    def chosen(text: str) -> list[str]:
        return [p.name for p in rasterizer.fonts_for(f'<div style="--x:1">{text}</div>')]

    base = ["NotoSans-Regular.ttf", "Custom.ttf"]
    assert chosen("hello café — “quotes” …") == base
    assert chosen("你好・한국어") == ["NotoSans-Regular.ttf", "NotoSansCJK-Regular.ttc", "Custom.ttf"]
    assert chosen("مرحبا") == ["NotoSans-Regular.ttf", "NotoSansArabic-Regular.ttf", "Custom.ttf"]
    assert chosen("𝓯𝓪𝓷𝓬𝔂") == ["NotoSans-Regular.ttf", "NotoSansMath-Regular.ttf", "Custom.ttf"]
    assert chosen("🛠️") == ["NotoSans-Regular.ttf", "NotoColorEmoji.ttf", "Custom.ttf"]


def test_png_document_inlines_still_frames(render_client, snapshot_factory):
    """PNGs render ``animate=False``: the decoration and an animated avatar's still frame are inlined."""
    client, rt = render_client
    engine = rt.renderer
    cdn = "https://cdn.discordapp.com"
    snap = snapshot_factory(
        profile={
            "avatar": ImageRef(
                url=f"{cdn}/avatars/{USER_ID}/a_1.gif?size=160",
                static_url=f"{cdn}/avatars/{USER_ID}/a_1.png?size=160",
                animated=True,
            ),
            "avatar_decoration": AvatarDecoration(asset="d", url=f"{cdn}/avatar-decoration-presets/d.png"),
        }
    )
    html, width = client.portal.call(engine.png_document, snap, engine.options())  # type: ignore[attr-defined]
    assert width == 300
    assert re.search(r'<image class="sc-avatar-img" href="data:image/png;base64,', html)
    assert re.search(r'<image class="sc-deco-img" href="data:image/png;base64,', html)
    assert not re.search(r'<(?:img|image|source)\b[^>]*\b(?:src|href|srcset)="(?!data:image/)', html)
    assert DOCUMENT_CSS not in html  # the Chromium document

    engine.png = TakumiRasterizer()
    html, _ = client.portal.call(engine.png_document, snap, engine.options())  # type: ignore[attr-defined]
    assert f"<style>{DOCUMENT_CSS}</style>" in html


@pytest.fixture
def takumi_client(tmp_path):
    from render.conftest import _client

    yield from _client(tmp_path, png_backend="takumi")


def test_png_route_with_takumi(takumi_client, fake_cli):
    client, rt = takumi_client
    rt.renderer.png = fake_cli.rasterizer()
    call(client, seed_user, rt, presence=gateway_presence())
    assert f"/card/{USER_ID}.png" in client.get("/@phin").text.split("</head>")[0]
    res = client.get(f"/card/{USER_ID}.png")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"
    assert png_size(res.content)[0] == 600
    assert '<div class="sc-root sc-static"' in fake_cli.record()["document"]
    fake_cli.mode("fail")
    assert client.get(f"/card/{USER_ID}.png?theme=minimal").status_code == 503


def _real_takumi() -> str | None:
    return os.environ.get("STATUSCORD_TEST_TAKUMI") or shutil.which("takumi")


@pytest.mark.skipif(_real_takumi() is None, reason="takumi CLI not installed (set STATUSCORD_TEST_TAKUMI)")
def test_real_takumi_renders_a_transparent_card(takumi_client, snapshot_factory):
    from statuscord.render.takumi import configured_fonts

    client, rt = takumi_client
    engine = rt.renderer
    engine.png = TakumiRasterizer(
        executable=_real_takumi(), fonts=configured_fonts(os.environ.get("STATUSCORD_TEST_TAKUMI_FONTS", ""))
    )
    opts = engine.options(theme="transparent", transparent=True)
    png = client.portal.call(engine.card_png, snapshot_factory(), opts)  # type: ignore[attr-defined]
    width, height = png_size(png)
    assert width == 600 and 400 < height <= 2 * 2400
    assert _first_pixel_alpha(png) == 0  # transparent background outside the rounded corner


def _first_pixel_alpha(png: bytes) -> int:
    """Alpha of pixel (0, 0) of an 8-bit RGBA PNG (every filter type leaves the first pixel as is)."""
    assert png[24:26] == bytes([8, 6]), "expected 8-bit RGBA"
    pos, idat = 8, b""
    while pos < len(png):
        length = int.from_bytes(png[pos : pos + 4], "big")
        if png[pos + 4 : pos + 8] == b"IDAT":
            idat += png[pos + 8 : pos + 8 + length]
        pos += 12 + length
    return zlib.decompressobj().decompress(idat, 8)[4]
