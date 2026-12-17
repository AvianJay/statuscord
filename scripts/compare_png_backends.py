"""Compare the Chromium and Takumi PNG backends on real card documents.

Three steps, so the renderers can be measured inside their own Docker images::

    # 1. card documents for a set of scenarios (themes, layouts, CJK, emoji, decorations, transparency),
    #    built by the real engine: Jinja templates + card.css + SafeImageFetcher (synthetic images in
    #    the formats Discord serves, via a mock transport; nothing is fetched from the network)
    uv run --with pillow python scripts/compare_png_backends.py docs out/

    # 2. rasterise them with one backend, inside the image that ships it (cold + warm latency,
    #    memory: sampled PSS of every process in the container and the cgroup peak)
    docker run --rm -v "$PWD/out:/out" -v "$PWD/scripts:/scripts:ro" statuscord:full \
        python /scripts/compare_png_backends.py bench /out --backend chromium
    docker run --rm -v "$PWD/out:/out" -v "$PWD/scripts:/scripts:ro" statuscord:takumi \
        python /scripts/compare_png_backends.py bench /out --backend takumi

    # 3. side-by-side images, pixel differences and a Markdown summary
    uv run --with pillow python scripts/compare_png_backends.py report out/

``bench`` only needs the installed ``statuscord`` package and the standard library.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import threading
import time
from pathlib import Path
from typing import Any

BACKENDS = ("chromium", "takumi")


# =========================================================================== docs
def _scenarios() -> list[dict[str, Any]]:
    return [
        {"name": "dark-full", "theme": "discord-dark"},
        {"name": "dark-decorated", "theme": "discord-dark", "profile": "decorated"},
        {
            "name": "light-decorated-cjk",
            "theme": "discord-light",
            "profile": "decorated+cjk",
            "presence": "cjk",
        },
        {"name": "discord-2020", "theme": "discord-2020"},
        {"name": "minimal", "theme": "minimal"},
        {"name": "pixel", "theme": "pixel"},
        {"name": "terminal", "theme": "terminal"},
        {"name": "windows-xp", "theme": "windows-xp"},
        {"name": "album-adaptive", "theme": "album-adaptive"},
        {"name": "transparent", "theme": "transparent", "transparent": True},
        {"name": "dark-compact", "theme": "discord-dark", "layout": "compact"},
        {
            "name": "compact-transparent-cjk",
            "theme": "discord-dark",
            "layout": "compact",
            "transparent": True,
            "profile": "cjk",
            "presence": "cjk",
        },
        {
            "name": "animated-avatar-offline",
            "theme": "discord-dark",
            "profile": "plain+animated",
            "presence": "offline",
        },
        {"name": "intl-scripts", "theme": "discord-dark", "profile": "intl"},
    ]


def _synthetic_images() -> Any:
    """httpx handler serving generated images in the formats Discord's CDNs return."""
    import io
    import math

    import httpx
    from PIL import Image, ImageDraw

    def grad(w: int, h: int, a: tuple[int, ...], b: tuple[int, ...]) -> Image.Image:
        im = Image.new("RGBA", (w, h))
        px = im.load()
        for y in range(h):
            for x in range(w):
                t = (x / max(1, w - 1) + y / max(1, h - 1)) / 2
                px[x, y] = (*(int(a[i] + (b[i] - a[i]) * t) for i in range(3)), 255)
        return im

    def enc(im: Image.Image, fmt: str, **kw: Any) -> bytes:
        buf = io.BytesIO()
        im.save(buf, fmt, **kw)
        return buf.getvalue()

    def avatar() -> bytes:
        im = grad(160, 160, (88, 101, 242), (235, 69, 158))
        d = ImageDraw.Draw(im)
        d.ellipse((45, 50, 70, 75), fill="white")
        d.ellipse((90, 50, 115, 75), fill="white")
        d.arc((45, 70, 115, 125), 20, 160, fill="white", width=8)
        return enc(im, "WEBP", quality=90)

    def banner() -> bytes:
        im = grad(600, 240, (35, 39, 42), (88, 101, 242))
        d = ImageDraw.Draw(im)
        for i in range(0, 600, 40):
            d.line((i, 0, i + 120, 240), fill=(255, 255, 255, 60), width=6)
        return enc(im, "WEBP", quality=90)

    def badge(seed: int) -> bytes:
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        colors = [(250, 166, 26), (35, 165, 90), (255, 115, 250), (0, 168, 252), (242, 63, 67)]
        d.polygon([(32, 2), (62, 32), (32, 62), (2, 32)], fill=(*colors[seed % len(colors)], 255))
        d.ellipse((22, 22, 42, 42), fill=(255, 255, 255, 230))
        return enc(im, "PNG")

    def decoration() -> bytes:  # APNG with a transparent centre, like avatar decoration presets
        frames = []
        for k in range(2):
            im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            for i in range(12):
                ang = i / 12 * 2 * math.pi + k * 0.2
                x, y = 80 + 74 * math.cos(ang), 80 + 74 * math.sin(ang)
                d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(255, 200 - i * 10, 60, 255))
            frames.append(im)
        buf = io.BytesIO()
        frames[0].save(buf, "PNG", save_all=True, append_images=frames[1:], duration=200, loop=0)
        return buf.getvalue()

    def album() -> bytes:
        im = grad(300, 300, (30, 215, 96), (20, 20, 60))
        ImageDraw.Draw(im).ellipse((75, 75, 225, 225), outline="white", width=10)
        return enc(im.convert("RGB"), "JPEG", quality=88)

    def app_asset(large: bool) -> bytes:
        if large:
            return enc(grad(128, 128, (0, 122, 204), (60, 60, 60)), "PNG")
        return enc(grad(64, 64, (255, 212, 59), (55, 118, 171)), "PNG")

    def emoji() -> bytes:
        im = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((4, 4, 44, 44), fill=(255, 204, 77, 255))
        return enc(im, "PNG")

    def gif_avatar() -> bytes:  # still frame of an animated avatar (static URL serves PNG/WebP)
        return enc(grad(160, 160, (250, 166, 26), (242, 63, 67)), "PNG")

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if "/avatars/" in p and "/a_" in p:
            body, ct = gif_avatar(), "image/png"
        elif "/avatars/" in p:
            body, ct = avatar(), "image/webp"
        elif "/banners/" in p:
            body, ct = banner(), "image/webp"
        elif "/avatar-decoration-presets/" in p:
            body, ct = decoration(), "image/png"
        elif "/badge-icons/" in p or "/clan-badges/" in p:
            body, ct = badge(sum(map(ord, p))), "image/png"
        elif "/app-assets/" in p:
            body, ct = app_asset(p.endswith("408.png")), "image/png"
        elif "/emojis/" in p:
            body, ct = emoji(), "image/png"
        elif request.url.host == "i.scdn.co":
            body, ct = album(), "image/jpeg"
        else:
            return httpx.Response(404)
        return httpx.Response(200, content=body, headers={"content-type": ct})

    return handler


def _snapshot(sc: dict[str, Any], now_ms: int) -> Any:
    from tests.render.conftest import (  # the test suite's fixtures (repository checkout)
        NOW_MS,
        USER_ID,
        decorated_profile,
        make_presence,
        make_snapshot,
    )

    from statuscord.models import ActivityTimestamps, CustomStatus, Emoji, ImageRef, Status

    cdn = "https://cdn.discordapp.com"
    kind, pres_kind = sc.get("profile", ""), sc.get("presence", "")
    prof: dict[str, Any] = {
        "avatar": ImageRef(
            url=f"{cdn}/avatars/{USER_ID}/abcdef.webp?size=160",
            static_url=f"{cdn}/avatars/{USER_ID}/abcdef.webp?size=160",
        ),
    }
    if "decorated" in kind:
        prof.update(decorated_profile())
    if "cjk" in kind:
        bio = "正在打造 **Statuscord** ✨ — 你的狀態，隨處可見。\n日本語もOK・한국어도 🎮🎧"
        name = "小鳥 Avian 🐦"
        prof.update({"global_name": name, "display_name": name, "pronouns": "他們/they", "bio": bio})
    if "intl" in kind:
        name = "𝓐𝓿𝓲𝓪𝓷 ✦ ⓢⓒ"
        bio = (
            "مرحبا بالعالم · שלום · สวัสดี · नमस्ते · Γειά σου · Привет · Բարեւ · გამარჯობა\n∑ x² ≤ ∞ · 🏳️‍🌈 👩‍💻"
        )
        prof.update({"global_name": name, "display_name": name, "bio": bio})
    if "plain" in kind:
        prof.update({"badges": [], "bio": None, "links": [], "primary_guild": None, "pronouns": None})
    if "animated" in kind:
        base_url = f"{cdn}/avatars/{USER_ID}/a_123456"
        prof["avatar"] = ImageRef(
            url=f"{base_url}.gif?size=160", static_url=f"{base_url}.png?size=160", animated=True
        )
    pres: dict[str, Any] = {}
    if pres_kind == "cjk":
        pres.update(
            {
                "custom_status": CustomStatus(text="寫程式中 ☕ coding", emoji=Emoji(name="🔥")),
                "status": Status.DND,
                "platforms": {"mobile": Status.DND},
            }
        )
    if pres_kind == "offline":
        pres.update(
            {
                "status": Status.OFFLINE,
                "platforms": {},
                "activities": [],
                "custom_status": None,
                "spotify": None,
            }
        )
    # Shift the fixture's timestamps so timers and the Spotify bar read the same at `now_ms`.
    base = make_presence(**pres)
    shift = now_ms - NOW_MS
    for activity in base.activities:
        if activity.timestamps and activity.timestamps.start:
            activity.timestamps = ActivityTimestamps(start=activity.timestamps.start + shift)
    if base.spotify and base.spotify.timestamps:
        ts = base.spotify.timestamps
        base.spotify.timestamps = ActivityTimestamps(start=(ts.start or 0) + shift, end=(ts.end or 0) + shift)
    snap = make_snapshot(profile=prof, presence=pres)
    return snap.model_copy(update={"presence": base})


async def cmd_docs(out: Path) -> None:
    from types import SimpleNamespace

    import httpx

    from statuscord.config import Settings
    from statuscord.models.settings import CardConfig
    from statuscord.render.engine import RenderEngine
    from statuscord.render.png import ChromiumRasterizer
    from statuscord.render.takumi import TakumiRasterizer
    from statuscord.security.fetch import SafeImageFetcher

    out.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240 - one-off developer script
    settings = Settings(_env_file=None, env="test", data_dir=out, secret_key="x" * 40)  # type: ignore[call-arg]
    engine = RenderEngine(SimpleNamespace(settings=settings))  # type: ignore[arg-type]
    engine.fetcher = SafeImageFetcher(
        settings.allowed_asset_hosts, transport=httpx.MockTransport(_synthetic_images()), check_dns=False
    )
    now_ms = 1765800100000
    meta = {}
    for sc in _scenarios():
        layout, transparent = sc.get("layout", "profile"), sc.get("transparent", False)
        card = CardConfig(theme=sc["theme"], layout=layout, transparent=transparent)
        opts = engine.options(card)
        snapshot = _snapshot(sc, now_ms)
        for backend, rasterizer in (("chromium", ChromiumRasterizer()), ("takumi", TakumiRasterizer())):
            engine.png = rasterizer
            html, width = await engine.png_document(snapshot, opts, now_ms=now_ms)
            (out / f"{sc['name']}.{backend}.html").write_text(html, encoding="utf-8")
        meta[sc["name"]] = {"width": width, "theme": sc["theme"], "layout": card.layout}
        print(f"{sc['name']}: {width}px, {len(html) // 1024} KiB")
    (out / "scenarios.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    await engine.fetcher.close()


# =========================================================================== bench
def _pss_kib() -> int:
    """Proportional set size of every process visible here (the whole container), in KiB."""
    total = 0
    if not os.path.isdir("/proc"):  # not Linux: memory figures are not collected
        return 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/smaps_rollup", encoding="ascii") as fh:
                for line in fh:
                    if line.startswith("Pss:"):
                        total += int(line.split()[1])
                        break
        except OSError:
            continue
    return total


class _Sampler(threading.Thread):
    def __init__(self, interval: float = 0.01) -> None:
        super().__init__(daemon=True)
        self.interval, self.peak, self._stop_event = interval, 0, threading.Event()

    def run(self) -> None:
        while not self._stop_event.is_set():
            self.peak = max(self.peak, _pss_kib())
            time.sleep(self.interval)

    def stop(self) -> int:
        self._stop_event.set()
        self.join()
        return self.peak


def _cgroup(name: str) -> int | None:
    try:
        return int(Path(f"/sys/fs/cgroup/{name}").read_text().strip())
    except (OSError, ValueError):
        return None


async def cmd_bench(out: Path, backend: str, runs: int) -> None:
    from statuscord.config import Settings
    from statuscord.render.png import ChromiumRasterizer
    from statuscord.render.takumi import TakumiRasterizer, configured_fonts

    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    if backend == "takumi":
        fonts = configured_fonts(settings.takumi_fonts)
        rasterizer: Any = TakumiRasterizer(
            executable=settings.takumi_executable, fonts=fonts, max_concurrency=1
        )
        version = await rasterizer.version()
    else:
        rasterizer = ChromiumRasterizer(executable=settings.chromium_executable, max_concurrency=1)
        version = None
    meta = json.loads((out / "scenarios.json").read_text(encoding="utf-8"))
    (out / "png").mkdir(exist_ok=True)
    baseline = _pss_kib()
    sampler = _Sampler()
    sampler.start()
    results: dict[str, Any] = {}
    started = time.perf_counter()
    for i, (name, info) in enumerate(meta.items()):
        html = (out / f"{name}.{backend}.html").read_text(encoding="utf-8")
        times = []
        for _ in range(runs + 1):
            t = time.perf_counter()
            png = await rasterizer.render(html, info["width"])
            times.append((time.perf_counter() - t) * 1000)
        (out / "png" / f"{name}.{backend}.png").write_bytes(png)
        results[name] = {
            "first_ms": round(times[0], 1),
            "warm_ms": [round(x, 1) for x in times[1:]],
            "bytes": len(png),
            "cold": i == 0,
        }
        print(f"{name}: first {times[0]:.0f} ms, warm median {statistics.median(times[1:] or times):.0f} ms")
    total = time.perf_counter() - started
    peak_pss = sampler.stop()
    await rasterizer.close()
    warm = [x for r in results.values() for x in r["warm_ms"]]
    summary: dict[str, Any] = {
        "backend": backend,
        "version": version,
        "runs_per_scenario": runs,
        "cold_first_render_ms": results[next(iter(results))]["first_ms"],
        "warm_median_ms": round(statistics.median(warm), 1) if warm else None,
        "warm_p95_ms": round(sorted(warm)[int(len(warm) * 0.95) - 1], 1) if len(warm) >= 20 else None,
        "total_s": round(total, 2),
        "baseline_pss_mib": round(baseline / 1024, 1),
        "peak_pss_mib": round(peak_pss / 1024, 1),
        "cgroup_peak_mib": round(v / 2**20, 1) if (v := _cgroup("memory.peak")) else None,
        "scenarios": results,
    }
    if backend == "takumi" and sys.platform != "win32":
        import resource

        max_rss_kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        summary["takumi_process_max_rss_mib"] = round(max_rss_kib / 1024, 1)
    (out / f"bench-{backend}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "scenarios"}, indent=2))


# =========================================================================== report
def cmd_report(out: Path) -> None:
    from PIL import Image, ImageChops, ImageDraw

    def checker(w: int, h: int) -> Image.Image:
        im = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        d = ImageDraw.Draw(im)
        for y in range(0, h, 16):
            for x in range(0, w, 16):
                if (x // 16 + y // 16) % 2:
                    d.rectangle((x, y, x + 15, y + 15), fill=(222, 222, 222, 255))
        return im

    meta = json.loads((out / "scenarios.json").read_text(encoding="utf-8"))
    benches = {b: json.loads(p.read_text()) for b in BACKENDS if (p := out / f"bench-{b}.json").exists()}
    rows = []
    (out / "compare").mkdir(exist_ok=True)
    for name in meta:
        a_path, b_path = out / "png" / f"{name}.chromium.png", out / "png" / f"{name}.takumi.png"
        if not (a_path.exists() and b_path.exists()):
            continue
        a, b = Image.open(a_path).convert("RGBA"), Image.open(b_path).convert("RGBA")
        w, h = min(a.width, b.width), min(a.height, b.height)
        diff = ImageChops.difference(a.crop((0, 0, w, h)), b.crop((0, 0, w, h)))
        hist = diff.convert("L").histogram()
        pixels = w * h
        changed = sum(hist[16:]) / pixels * 100  # pixels differing by more than 16/255
        mean = sum(i * n for i, n in enumerate(hist)) / pixels
        canvas = checker(a.width + b.width + 24, max(a.height, b.height) + 28)
        canvas.alpha_composite(a, (0, 28))
        canvas.alpha_composite(b, (a.width + 24, 28))
        d = ImageDraw.Draw(canvas)
        d.text((4, 8), f"chromium {a.width}x{a.height}", fill=(0, 0, 0, 255))
        d.text((a.width + 28, 8), f"takumi {b.width}x{b.height}", fill=(0, 0, 0, 255))
        canvas.convert("RGB").save(out / "compare" / f"{name}.png")
        timing = {bk: statistics.median(benches[bk]["scenarios"][name]["warm_ms"] or [0]) for bk in benches}
        rows.append(
            (
                name,
                f"{a.width}x{a.height}",
                f"{b.width}x{b.height}",
                f"{changed:.2f}%",
                f"{mean:.2f}",
                *(f"{timing.get(bk, 0):.0f}" for bk in BACKENDS),
            )
        )
    header = (
        "Scenario | Chromium px | Takumi px | Pixels >16/255 apart | Mean abs diff | Chromium ms | Takumi ms"
    )
    lines = [f"| {header} |", "| --- | --- | --- | --- | --- | --- | --- |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    lines.append("")
    keys = (
        "version",
        "cold_first_render_ms",
        "warm_median_ms",
        "warm_p95_ms",
        "baseline_pss_mib",
        "peak_pss_mib",
        "cgroup_peak_mib",
        "takumi_process_max_rss_mib",
    )
    lines += ["| Metric | " + " | ".join(benches) + " |", "| --- |" + " --- |" * len(benches)]
    lines += [f"| {k} | " + " | ".join(str(benches[b].get(k, "")) for b in benches) + " |" for k in keys]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    formatter = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=formatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("docs").add_argument("out", type=Path)
    bench = sub.add_parser("bench")
    bench.add_argument("out", type=Path)
    bench.add_argument("--backend", choices=BACKENDS, required=True)
    bench.add_argument("--runs", type=int, default=5, help="warm renders per scenario after the first")
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.command == "docs":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # tests.render.conftest fixtures
        asyncio.run(cmd_docs(args.out))
    elif args.command == "bench":
        asyncio.run(cmd_bench(args.out, args.backend, max(0, args.runs)))
    else:
        cmd_report(args.out)


if __name__ == "__main__":
    main()
