"""Text helpers shared by every renderer: sanitising, width estimation and time formatting.

Width estimation is used wherever the output has a fixed size that must be known before a
browser lays it out (SVG cards, shields-style badges). It is deliberately conservative: it is
better to leave a few pixels of slack than to clip text.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

# Characters that are not allowed in XML 1.0 documents (SVG output must stay well-formed), plus
# the private-use range the markdown renderer reserves for placeholders.
_INVALID_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff￾￿-]")
# Bidirectional *override/isolate* controls can visually reorder surrounding markup text.
_BIDI_CONTROLS = re.compile("[‪-‮⁦-⁩]")


def clean(text: object, limit: int = 512, *, multiline: bool = False) -> str:
    """Normalise user/provider supplied text for display (never returns markup)."""
    if text is None:
        return ""
    value = _BIDI_CONTROLS.sub("", _INVALID_CHARS.sub("", str(text)))
    if not multiline:
        value = " ".join(value.split())
    else:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    if len(value) > limit:
        value = value[: max(0, limit - 1)].rstrip() + "…"
    return value


# --------------------------------------------------------------------------- width tables
# Advance widths in 1/1000 em. ``VERDANA`` matches the font used by shields.io-style badges;
# ``SANS`` approximates the card font stack (gg sans / Noto Sans / Helvetica / Arial).
VERDANA: dict[str, int] = {
    " ": 352, "!": 394, '"': 459, "#": 818, "$": 636, "%": 1076, "&": 727, "'": 269, "(": 454, ")": 454,
    "*": 636, "+": 818, ",": 364, "-": 454, ".": 364, "/": 454, ":": 454, ";": 454, "<": 818, "=": 818,
    ">": 818, "?": 545, "@": 1000, "[": 454, "\\": 454, "]": 454, "^": 818, "_": 636, "`": 636, "{": 635,
    "|": 454, "}": 635, "~": 818, "·": 364, "•": 500, "…": 818,
    "A": 684, "B": 686, "C": 698, "D": 771, "E": 632, "F": 575, "G": 775, "H": 751, "I": 421, "J": 455,
    "K": 693, "L": 557, "M": 843, "N": 748, "O": 787, "P": 603, "Q": 787, "R": 695, "S": 684, "T": 616,
    "U": 732, "V": 684, "W": 989, "X": 685, "Y": 615, "Z": 685,
    "a": 601, "b": 623, "c": 521, "d": 623, "e": 596, "f": 352, "g": 623, "h": 633, "i": 274, "j": 344,
    "k": 592, "l": 274, "m": 973, "n": 633, "o": 607, "p": 623, "q": 623, "r": 427, "s": 521, "t": 394,
    "u": 633, "v": 592, "w": 818, "x": 592, "y": 592, "z": 525,
    **{d: 636 for d in "0123456789"},
}  # fmt: skip

SANS: dict[str, int] = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191, "(": 333, ")": 333,
    "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584,
    ">": 584, "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333, "{": 334,
    "|": 260, "}": 334, "~": 584, "·": 278, "•": 350, "…": 1000,
    "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278, "J": 500,
    "K": 667, "L": 556, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611,
    "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
    "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222, "j": 222,
    "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278,
    "u": 556, "v": 500, "w": 722, "x": 500, "y": 500, "z": 500,
    **{d: 556 for d in "0123456789"},
}  # fmt: skip

_TABLES = {"verdana": (VERDANA, 650), "sans": (SANS, 600)}


def char_width(ch: str, table: str = "sans") -> int:
    widths, fallback = _TABLES[table]
    if ch in widths:
        return widths[ch]
    if unicodedata.combining(ch) or ch in "​‌‍️︎":
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1000
    if ord(ch) >= 0x1F000:  # emoji / pictographs
        return 1150
    if unicodedata.category(ch) == "So":
        return 1000
    return fallback


def text_width(
    text: str, size: float, *, table: str = "sans", bold: bool = False, spacing: float = 0.0
) -> float:
    """Estimated advance width of ``text`` in px at ``size`` px."""
    units = sum(char_width(ch, table) for ch in text)
    width = units * size / 1000.0
    if bold:
        width *= 1.08
    return width + spacing * len(text)


def wrap_lines(text: str, size: float, max_width: float, *, table: str = "sans", bold: bool = False) -> int:
    """Estimate how many lines ``text`` occupies when wrapped at ``max_width`` px (pre-wrap)."""
    if not text:
        return 0
    total = 0
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            total += 1
            continue
        line = 0.0
        lines = 1
        for word in re.split(r"(\s+)", paragraph):
            if not word:
                continue
            w = text_width(word, size, table=table, bold=bold)
            if line + w <= max_width or line == 0 and w <= max_width:
                line += w
                continue
            if word.isspace():
                continue
            if w > max_width:  # long word: breaks anywhere (word-wrap: break-word)
                for ch in word:
                    cw = char_width(ch, table) * size / 1000.0
                    if line + cw > max_width:
                        lines += 1
                        line = 0.0
                    line += cw
                continue
            lines += 1
            line = w
        total += lines
    return total


# --------------------------------------------------------------------------- time
def format_clock(ms: int) -> str:
    """``m:ss`` or ``h:mm:ss`` (Discord's activity timer format)."""
    seconds = max(0, int(ms // 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_date(value: datetime, *, lang: str = "en") -> str:
    """``Dec 16, 2015`` — the format Discord uses for "Member Since"."""
    if lang in ("zh-TW", "ja"):
        return f"{value.year}年{value.month}月{value.day}日"
    return f"{value.strftime('%b')} {value.day}, {value.year}"


def color_hex(value: int | None) -> str | None:
    """``0xRRGGBB`` integer to ``#rrggbb`` (``None`` for invalid input)."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFFFF:
        return None
    return f"#{value:06x}"


def relative_luminance(hex_color: str) -> float:
    """WCAG relative luminance of ``#rrggbb``."""
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
