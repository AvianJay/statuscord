# Takumi as a browser-free PNG backend: evaluation report

- **Prepared:** 2026-12-17, for Statuscord.
- **Evaluated:** [Takumi](https://github.com/kane50613/takumi) CLI **0.3.4** (`takumi-cli@0.3.4`, released
  2026-12-12), prebuilt static musl binaries from the GitHub release. License MIT OR Apache-2.0; parts of
  `takumi-core` follow Chromium/Skia algorithms (BSD-3-Clause notices in `LICENSE-CHROMIUM`).
- **Compared with:** the existing Chromium backend (Playwright, `statuscord:full` image).
- **Hardware for the numbers below:** `avianjay-ue3`, Ubuntu 26.04 **aarch64**, 2 vCPUs, 11 GB RAM, Docker 29.8.
  The production container was running on the same host, so treat timings as indicative.

## 1. Summary

**Recommendation:** keep Chromium as the default (`full` image) for now, and offer Takumi as an opt-in
backend (`STATUSCORD_PNG_BACKEND=takumi`, `takumi` image) until a period of real-profile use confirms parity.
On the 14 scenarios below, Takumi renders the same layout with the same fonts. It is about 3.5× faster
warm, more than 12× faster cold, and uses about a quarter of the memory. Its image is 5× smaller.

| | Chromium (`full`) | Takumi (`takumi`) |
| --- | --- | --- |
| Docker image (arm64) | **2.37 GB** | **471 MB** (`slim` without PNG: 354 MB) |
| First render in a fresh process | 1013–1059 ms (browser launch) | 84–102 ms |
| Warm render, median / p95 (14 scenarios × 10) | 280–283 ms / 563–568 ms | 79–80 ms / 162–165 ms |
| Peak PSS of the whole container during the run | 440–455 MiB | 111 MiB |
| cgroup `memory.peak` (includes page cache) | 260–278 MiB | 97–98 MiB |
| Largest single renderer process | — (several browser processes) | 75.5 MiB RSS |
| Runtime dependencies | Playwright, Node driver, Chromium, `--with-deps` system libraries, ~170 MB of fonts | One 9.3 MB static binary and 61 MB of fonts |

Two rounds were run per backend; ranges show both. The baseline PSS of the Python process before rendering was 34–35 MiB in both cases.

## 2. How it is integrated

`STATUSCORD_PNG_BACKEND=takumi` selects `statuscord.render.takumi.TakumiRasterizer`. Nothing else in the renderer changes:

* **Same document as Chromium.** `RenderEngine.png_document()` renders the Jinja card fragment
  with the bundled `card.css`, the validated theme tokens and the view model. It inlines every image as a
  `data:` URI through the existing `SafeImageFetcher` (allowlisted hosts, DNS/SSRF checks, size limits,
  cache). Takumi adds one rule, which caps the card at 2400 CSS px as Chromium's screenshot clip does.
* **One native process per render.** The renderer runs
  `takumi image - -o - --format png --width W --dpr 2 --selector .sc-root --font …`. The document goes in on
  standard input and the PNG comes back on standard output.
  * `--dpr 2` gives 2× output.
  * `--selector .sc-root` crops to the card, so the height follows the content as Chromium's bounding-box
    clip does.
  * Transparent themes stay transparent because the page paints no background.
* **Why not a persistent process?** The CLI has no server mode. A long-lived renderer would mean
  maintaining a Rust (or Node) program around the `takumi` crate. The per-process cost is small (§4), so
  that was not worth it.
* **Fonts.** Takumi never reads system fonts. `STATUSCORD_TAKUMI_FONTS` lists font files or directories.
  * **Defaults:** the Debian Noto packages. The `takumi` image ships a curated copy in
    `/opt/takumi/fonts`.
  * **Order:** Takumi resolves generic families (`sans-serif`, `monospace`) to the first registered font,
    so directories are ordered sans → CJK/scripts → serif → mono → math/symbols → emoji.
  * **Per-card selection:** Takumi reads every font it is given on each run. Script, CJK, math, symbol and
    emoji fonts are therefore passed only when the card's text contains characters from their Unicode
    blocks. This cut warm latency from 102 to 80 ms and peak PSS from 147 to 111 MiB.

### Security

* Takumi **never loads `http`/`https` URLs**. A document read from standard input may read **no files**,
  because no `--root` or `--allow-read` is passed, so a `file:` reference would stop the render with exit
  code 3. Remote content reaches the renderer only through `SafeImageFetcher`.
* **No JavaScript runs.** Takumi has no script engine. The Jinja templates escape user content, as for every other output.
* **Minimal child environment.** The child process gets only `PATH`, `LANG` and, on Windows, the
  temp/system variables. The bot token and other `STATUSCORD_*` secrets never reach it; a test asserts this.
* **Limits.** A 10 s timeout kills the process, also when the request is cancelled. Output is capped at
  32 MiB and must be a PNG. `STATUSCORD_RENDER_MAX_CONCURRENCY` bounds parallel processes.
* **Verified binary.** The Docker build downloads the pinned release and checks its SHA-256 against
  digests that match GitHub's published asset digests.

## 3. Visual parity

Method: `scripts/compare_png_backends.py` builds card documents with the real engine. The images are
synthetic but use the formats Discord serves: WebP avatars and banners, an APNG decoration, PNG badges and a
JPEG album cover. Each backend rasterises the documents inside its own image with the same Noto fonts, and
the script writes side-by-side images with pixel statistics.

| Scenario | Chromium px | Takumi px | Pixels > 16/255 apart | Mean abs. diff |
| --- | --- | --- | --- | --- |
| dark-full | 600×1260 | 600×1259 | 4.49% | 4.99 |
| dark-decorated (banner, decoration, profile colours) | 600×1268 | 600×1267 | 5.31% | 5.58 |
| light-decorated-cjk | 600×1264 | 600×1264 | 6.93% | 6.06 |
| discord-2020 | 500×1256 | 500×1255 | 5.19% | 4.49 |
| minimal | 640×1016 | 640×1016 | 4.74% | 4.76 |
| pixel (hard shadow) | 652×1170 | 652×1169 | 3.96% | 4.33 |
| terminal | 680×1072 | 680×1071 | 4.75% | 4.04 |
| windows-xp | 640×990 | 640×989 | 7.01% | 8.67 |
| album-adaptive (blurred backdrop) | 600×1260 | 600×1259 | 4.84% | 6.45 |
| transparent | 600×1072 | 600×1071 | 5.32% | 8.60 |
| dark-compact | 680×940 | 680×939 | 5.36% | 5.95 |
| compact-transparent-cjk | 680×936 | 680×936 | 5.40% | 7.56 |
| animated-avatar-offline | 600×424 | 600×424 | 0.69% | 0.76 |
| intl-scripts (Arabic, Hebrew, Thai, Devanagari, Greek, Cyrillic, Armenian, Georgian, 𝓜𝓪𝓽𝓱 text, ZWJ emoji) | 600×1256 | 600×1256 | 4.55% | 5.41 |

Most differing pixels are glyph anti-aliasing and a cumulative sub-pixel line-height difference. Takumi
cards are often 0.5 CSS px shorter, which shifts everything below by a device pixel. On inspection the
following render the same:
* layout, wrapping and ellipsis;
* masks: the banner and activity-art cut-outs and the SVG avatar mask with its status cut-out;
* gradients, `box-shadow`, `text-shadow`, `filter: blur()` on the album backdrop, and `repeating-linear-gradient` progress bars;
* `-webkit-line-clamp`, `object-fit`, `calc()`/`var()`, attribute selectors and pseudo-elements;
* bidi text, colour emoji including ZWJ sequences, and transparency.

### Compatibility fixes made

| Issue | Fix |
| --- | --- |
| `word-wrap` is not supported (warning) | Removed it from `card.css`. The `overflow-wrap: anywhere` that followed already overrode it in browsers. |
| `filter` on an SVG `<image>` (terminal avatar tint) was ignored | The filter now applies to the avatar `<svg>`. It looks the same in browsers because the image covers the SVG. |
| Generic `monospace` resolved to the first sans font (pixel theme) | Added `"Noto Sans Mono"` to the `mono`, `terminal` and `pixel` stacks. Chromium in the `full` image now uses the same font, and other browsers keep their earlier choices. |
| Missing scripts (Takumi has no system fallback) | The image ships Noto Sans for 18 scripts plus Math, Symbols and Symbols2. They are loaded per card (see §2). |

### Remaining differences (not fixed)

* **Line-break edge cases.** Colour emoji advance widths differ by a pixel or two. A line that exactly
  fills its box can wrap in one renderer and not the other; seen once, in a custom-status bubble.
* **CJK glyph variants.** Chromium and Takumi pick different faces of the Noto Sans CJK collection for
  `lang="en"` pages. Fullwidth punctuation such as `，` sits centred (TC style) in one and bottom-left
  (SC/JP style) in the other.
* **System font aliases.** In the `full` image, fontconfig maps `Arial`/`Tahoma`/`Courier New` to
  Liberation fonts. Takumi uses Noto Sans for those stacks, which changes the look of the Windows XP
  theme slightly. Chromium also picks Noto Naskh Arabic and Noto Serif Georgian where Takumi uses the
  Noto Sans families.

## 4. Latency detail

The table above uses warm renders. Each scenario is rendered 1 + 10 times, sequentially, in one container
per backend. For a single Latin-only card, Takumi's own process time was:

| Fonts passed | Best of 6 |
| --- | --- |
| Noto Sans (4 files) | 59 ms |
| + emoji | 69 ms |
| + CJK (2 TTC files, 39 MB) | 84 ms |
| all of the above + mono + serif | 93 ms |

Process start-up is negligible next to font loading, which is why fonts are selected per card. Chromium's
warm cost is dominated by creating a fresh, isolated, JavaScript-disabled context and page per render. That
isolation is a deliberate security choice and stays.

## 5. Reproduce

```bash
uv run --with pillow python scripts/compare_png_backends.py docs out/
docker build --target takumi -t statuscord:takumi .
docker run --rm -v "$PWD/out:/out" -v "$PWD/scripts:/scripts:ro" statuscord:full \
    python /scripts/compare_png_backends.py bench /out --backend chromium --runs 10
docker run --rm -v "$PWD/out:/out" -v "$PWD/scripts:/scripts:ro" statuscord:takumi \
    python /scripts/compare_png_backends.py bench /out --backend takumi --runs 10
uv run --with pillow python scripts/compare_png_backends.py report out/   # out/compare/*.png, out/report.md
```

The `out/` directory must be writable by the container user (uid 10001), for example `chmod -R a+rwX out`.
To use code newer than the `full` image, mount `src/` and set `PYTHONPATH=/src`.

## 6. Before switching the default

* Render a sample of real opted-in profiles with both backends, using `bench` on documents saved from
  production, and review the side-by-side images.
* Check the PNGs in Discord, X/Twitter and Slack unfurls (Open Graph).
* Watch Takumi releases. The CLI is young (0.3.x) and moves fast. Bump `TAKUMI_VERSION` and both SHA-256
  values together, then re-run the comparison.
