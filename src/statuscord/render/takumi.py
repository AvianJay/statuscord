"""PNG rasterisation with the native Takumi CLI — no browser, no JavaScript runtime.

Takumi (https://github.com/kane50613/takumi, MIT OR Apache-2.0) lays out HTML and CSS with a Rust
port of Blink's layout code. Every render runs one short-lived native process::

    takumi image - -o - --format png --width W --dpr 2 --selector .sc-root --font FILE ...

Security model (the document is the same one Chromium gets, see ``RenderEngine.png_document``):

* every image is already inlined as a ``data:`` URI by
  :class:`~statuscord.security.fetch.SafeImageFetcher` (allowlisted hosts, SSRF checks, size
  limits, cache) — takumi itself never loads ``http``/``https`` URLs;
* the document is read from standard input and no ``--root``/``--allow-read`` is passed, so it may
  read no file at all (a ``file:`` reference stops the render with exit code 3);
* fonts are named on the command line, since takumi never reads system fonts. takumi reads every
  font it is given on each run, so script, CJK and emoji fonts are only passed when the document's
  text contains characters from their Unicode blocks (:data:`CONDITIONAL_FONTS`);
* the child gets a minimal environment (no Discord token or other secrets), a timeout and an
  output size limit.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from collections.abc import Iterable, Sequence
from pathlib import Path

from .png import MAX_HEIGHT, PngUnavailable

log = logging.getLogger(__name__)

RENDER_TIMEOUT = 10.0
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
FONT_SUFFIXES = frozenset({".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"})

# Debian/Ubuntu package paths (fonts-noto-core, fonts-noto-cjk, fonts-noto-color-emoji), in fallback
# order. takumi resolves generic families (sans-serif, monospace...) to the first registered font,
# so Noto Sans must come first; the colour emoji font wins for emoji wherever it is in the list.
# Scripts with a Noto Sans family in fonts-noto-core that the image ships (Regular, and Bold if present).
NOTO_SCRIPTS = ("Arabic", "Hebrew", "Armenian", "Georgian", "Ethiopic", "Devanagari", "Bengali", "Gurmukhi",
                "Gujarati", "Tamil", "Telugu", "Kannada", "Malayalam", "Sinhala", "Thai", "Lao", "Myanmar",
                "Khmer")  # fmt: skip
DEFAULT_FONTS: tuple[str, ...] = tuple(
    f"/usr/share/fonts/{name}"
    for name in (
        "truetype/noto/NotoSans-Regular.ttf",
        "truetype/noto/NotoSans-Bold.ttf",
        "truetype/noto/NotoSans-Italic.ttf",
        "truetype/noto/NotoSans-BoldItalic.ttf",
        "opentype/noto/NotoSansCJK-Regular.ttc",
        "opentype/noto/NotoSansCJK-Bold.ttc",
        *(f"truetype/noto/NotoSans{script}-{w}.ttf" for script in NOTO_SCRIPTS for w in ("Regular", "Bold")),
        "truetype/noto/NotoSerif-Regular.ttf",
        "truetype/noto/NotoSerif-Bold.ttf",
        "truetype/noto/NotoSerif-Italic.ttf",
        "truetype/noto/NotoSerif-BoldItalic.ttf",
        "truetype/noto/NotoSansMono-Regular.ttf",
        "truetype/noto/NotoSansMono-Bold.ttf",
        "truetype/noto/NotoSansMath-Regular.ttf",
        "truetype/noto/NotoSansSymbols-Regular.ttf",
        "truetype/noto/NotoSansSymbols2-Regular.ttf",
        "truetype/noto/NotoColorEmoji.ttf",
    )
)

Ranges = tuple[tuple[int, int], ...]
_CJK: Ranges = ((0x1100, 0x11FF), (0x2E80, 0x9FFF), (0xA960, 0xA97F), (0xAC00, 0xD7FF), (0xF900, 0xFAFF),
                (0xFE10, 0xFE1F), (0xFE30, 0xFE4F), (0xFF00, 0xFFEF), (0x1B000, 0x1B16F), (0x1F200, 0x1F2FF),
                (0x20000, 0x3FFFF))  # fmt: skip
# Generous on purpose: a false positive costs a few milliseconds, a false negative an empty box.
_EMOJI: Ranges = ((0xA9, 0xA9), (0xAE, 0xAE), (0x200D, 0x200D), (0x203C, 0x203C), (0x2049, 0x2049),
                  (0x20E3, 0x20E3), (0x2122, 0x2122), (0x2139, 0x2139), (0x2194, 0x21FF), (0x2300, 0x23FF),
                  (0x24C2, 0x24C2), (0x25A0, 0x27BF), (0x2900, 0x297F), (0x2B00, 0x2BFF), (0x3030, 0x3030),
                  (0x303D, 0x303D), (0x3297, 0x3299), (0xFE0F, 0xFE0F), (0x1F000, 0x1FAFF),
                  (0xE0020, 0xE007F))  # fmt: skip

# Font files that are passed to takumi only when the text needs them, keyed by a word in the family
# part of the file name (NotoSansArabic-Bold.ttf -> "notosansarabic"). Every other font is always passed.
CONDITIONAL_FONTS: tuple[tuple[str, Ranges], ...] = (
    ("emoji", _EMOJI),
    ("cjk", _CJK),
    ("math", ((0x2100, 0x214F), (0x2200, 0x22FF), (0x27C0, 0x27EF), (0x2980, 0x2AFF), (0x1D400, 0x1D7FF))),
    ("symbols", ((0x2100, 0x214F), (0x2190, 0x21FF), (0x2300, 0x23FF), (0x2460, 0x24FF), (0x2500, 0x2BFF),
                 (0x1F100, 0x1F1FF), (0x1F650, 0x1F67F), (0x1F700, 0x1F8FF), (0x1FB00, 0x1FBFF))),
    ("arabic", ((0x0600, 0x06FF), (0x0750, 0x077F), (0x0870, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))),
    ("hebrew", ((0x0590, 0x05FF), (0xFB1D, 0xFB4F))),
    ("armenian", ((0x0530, 0x058F), (0xFB13, 0xFB17))),
    ("georgian", ((0x10A0, 0x10FF), (0x1C90, 0x1CBF), (0x2D00, 0x2D2F))),
    ("ethiopic", ((0x1200, 0x139F), (0x2D80, 0x2DDF), (0xAB00, 0xAB2F))),
    ("devanagari", ((0x0900, 0x097F), (0xA8E0, 0xA8FF))),
    ("bengali", ((0x0980, 0x09FF),)),
    ("gurmukhi", ((0x0A00, 0x0A7F),)),
    ("gujarati", ((0x0A80, 0x0AFF),)),
    ("tamil", ((0x0B80, 0x0BFF),)),
    ("telugu", ((0x0C00, 0x0C7F),)),
    ("kannada", ((0x0C80, 0x0CFF),)),
    ("malayalam", ((0x0D00, 0x0D7F),)),
    ("sinhala", ((0x0D80, 0x0DFF),)),
    ("thai", ((0x0E00, 0x0E7F),)),
    ("lao", ((0x0E80, 0x0EFF),)),
    ("myanmar", ((0x1000, 0x109F), (0xA9E0, 0xA9FF), (0xAA60, 0xAA7F))),
    ("khmer", ((0x1780, 0x17FF), (0x19E0, 0x19FF))),
)  # fmt: skip

# Only in documents rendered by takumi. Chromium clamps the screenshot to MAX_HEIGHT itself.
DOCUMENT_CSS = f".sc-root{{max-height:{MAX_HEIGHT}px;overflow:hidden}}"

# The child process sees only these variables (the server environment holds Discord credentials).
_ENV_ALLOWLIST = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")


def _family(path: Path) -> str:
    return path.stem.split("-")[0].lower()  # NotoSansCJK-Bold -> notosanscjk


def font_ranges(path: Path) -> Ranges:
    """Unicode ranges that make ``path`` worth loading; empty when it is always loaded."""
    family = _family(path)
    if family.endswith(("jp", "kr", "sc", "tc", "hk")):
        return _CJK
    for word, ranges in CONDITIONAL_FONTS:
        if word in family:
            return ranges
    return ()


def _font_rank(path: Path) -> int:
    """Fallback order inside a font directory: text sans first, emoji last."""
    family = _family(path)
    if "emoji" in family:
        return 5
    if "math" in family or "symbols" in family:
        return 4
    if "mono" in family:
        return 3
    if "serif" in family and "sans" not in family:
        return 2
    return 1 if font_ranges(path) else 0


def resolve_fonts(entries: Iterable[str]) -> list[Path]:
    """Font files from ``entries`` (files or directories), keeping order and dropping duplicates.

    A directory contributes its font files ranked by :func:`_font_rank`. Missing paths are skipped.
    """
    fonts: dict[Path, None] = {}
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        path = Path(entry).expanduser()
        if path.is_dir():
            found = [p for p in path.iterdir() if p.is_file() and p.suffix.lower() in FONT_SUFFIXES]
            for font in sorted(found, key=lambda p: (_font_rank(p), p.name.lower())):
                fonts.setdefault(font, None)
        elif path.is_file() and path.suffix.lower() in FONT_SUFFIXES:
            fonts.setdefault(path, None)
    return list(fonts)


def configured_fonts(setting: str) -> list[Path]:
    """``STATUSCORD_TAKUMI_FONTS`` (comma separated) or the Debian/Ubuntu defaults."""
    entries = [e for e in setting.split(",") if e.strip()] if setting.strip() else list(DEFAULT_FONTS)
    return resolve_fonts(entries)


def _child_env() -> dict[str, str]:
    env = {key: os.environ[key] for key in _ENV_ALLOWLIST if key in os.environ}
    env["LANG"] = "C.UTF-8"
    return env


def text_codepoints(document: str) -> set[int]:
    """Non-ASCII code points in ``document`` (data: URIs, CSS and markup are ASCII)."""
    return {cp for cp in map(ord, set(document)) if cp > 0x7F}


def png_size(data: bytes) -> tuple[int, int]:
    if not data.startswith(PNG_MAGIC) or len(data) < 24 or data[12:16] != b"IHDR":
        raise PngUnavailable("takumi did not return a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


class TakumiRasterizer:
    """Rasterise card documents with the ``takumi`` CLI (one process per render)."""

    document_css = DOCUMENT_CSS

    def __init__(
        self,
        *,
        executable: str | None = None,
        fonts: Sequence[Path] = (),
        max_concurrency: int = 2,
        timeout: float = RENDER_TIMEOUT,
        command: Sequence[str] | None = None,
    ) -> None:
        """``command`` replaces the resolved executable (tests run a stand-in through Python)."""
        self.executable = executable or "takumi"
        self.fonts = [(Path(font), font_ranges(Path(font))) for font in fonts]
        self.timeout = timeout
        self._command = list(command) if command else None
        self._sem = asyncio.Semaphore(max(1, max_concurrency))
        self._warned_fonts = False

    def command(self) -> list[str]:
        if self._command:
            return list(self._command)
        found = shutil.which(self.executable)
        if not found:
            raise PngUnavailable("the takumi CLI was not found (set STATUSCORD_TAKUMI_EXECUTABLE)")
        return [found]

    def fonts_for(self, document: str) -> list[Path]:
        """The configured fonts, minus conditional ones the document's text does not need."""
        needed = text_codepoints(document)
        return [
            font
            for font, ranges in self.fonts
            if not ranges or any(lo <= cp <= hi for cp in needed for lo, hi in ranges)
        ]

    def argv(self, width: int, selector: str, document: str = "") -> list[str]:
        args = [*self.command(), "image", "-", "-o", "-", "--format", "png",
                "--width", str(max(64, int(width))), "--dpr", "2", "--selector", selector]  # fmt: skip
        for font in self.fonts_for(document):
            args += ["--font", str(font)]
        return args

    async def version(self) -> str | None:
        """``takumi --version`` (``None`` when the CLI cannot be started)."""
        try:
            proc = await asyncio.create_subprocess_exec(
                *self.command(), "--version",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, env=_child_env(),
            )  # fmt: skip
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=self.timeout)
        except (OSError, NotImplementedError, PngUnavailable, TimeoutError):
            return None
        if proc.returncode != 0:
            return None
        return out.decode(errors="replace").strip() or None

    async def render(self, html: str, width: int, *, selector: str = ".sc-root") -> bytes:
        if not self.fonts and not self._warned_fonts:
            self._warned_fonts = True
            log.warning("takumi: no fonts configured; text falls back to the built-in Latin font")
        argv = self.argv(width, selector, html)
        async with self._sem:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=_child_env(),
                )
            except (OSError, NotImplementedError) as exc:  # NotImplementedError: Windows selector loop
                log.warning("takumi could not be started", extra={"error": str(exc)[:300]})
                raise PngUnavailable("takumi could not be started") from exc
            try:
                body = html.encode("utf-8")
                out, err = await asyncio.wait_for(proc.communicate(body), timeout=self.timeout)
            except TimeoutError as exc:
                await _reap(proc)
                log.warning("takumi render timed out", extra={"timeout": self.timeout})
                raise PngUnavailable("PNG rendering timed out") from exc
            except BaseException:  # cancelled (the client went away): never leak the child
                await _reap(proc)
                raise
        stderr = err.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            first = stderr.splitlines()[0][:300] if stderr else ""
            log.warning("takumi render failed", extra={"returncode": proc.returncode, "error": first})
            raise PngUnavailable("PNG rendering failed")
        if stderr:
            log.debug("takumi warnings", extra={"warnings": stderr[:1000]})
        if len(out) > MAX_OUTPUT_BYTES:
            raise PngUnavailable("PNG output too large")
        png_size(out)
        return out

    async def close(self) -> None:
        """Nothing to release: each render owns (and reaps) its own process."""


async def _reap(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is None:
        try:
            proc.kill()
        except ProcessLookupError:  # pragma: no cover - exited in between
            pass
        await proc.wait()
