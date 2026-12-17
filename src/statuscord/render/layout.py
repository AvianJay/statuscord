"""Size estimation for fixed-size SVG output.

An SVG used as ``<img>`` needs its size up front, but its HTML content is laid out by the
viewer's browser. These functions mirror the metrics in ``static/card.css`` (line heights, paddings,
gaps) and estimate text wrapping with :mod:`.text` width tables. Estimates err on the large side;
the card stretches to fill the SVG (``.sc-fill``), so slack
shows up as a little extra bottom padding rather than as clipping.
"""

from __future__ import annotations

import math
from typing import Any

from . import markdown
from .text import text_width, wrap_lines
from .viewmodel import ActivityVM, CardVM, SpotifyVM

SLACK = 4


class Metrics:
    def __init__(self, o: dict[str, Any]) -> None:
        t = o["tokens"]
        self.o = o
        self.fs = float(t["font_size"])
        self.a = float(t["avatar_size"])
        self.banner = float(t["banner_height"])
        self.width = float(o["width"])
        self.pad = float(o["pad"])
        self.variant = o["variant"]
        self.compact = o["layout"] == "compact"
        self.body_line = self.fs * 1.2857
        self.small_line = self.fs * 0.8571 * 1.3333
        tall = 1.4286 if self.variant == "classic" else 1.7143
        self.name_row = self.fs * tall
        self.subline_min = self.fs * tall
        self.tag_h = self.fs * 1.7143
        self.art = 48.0 if self.compact else 64.0
        if self.variant == "xp":
            self.surface_v = 14 + 10 + 6 + 2  # padding + margin-top + border
            self.surface_heading = False
        elif self.variant == "pixel":
            self.surface_v = (8 if self.compact else 12) * 2 + 8
            self.surface_heading = True
        else:
            self.surface_v = (8 if self.compact else 12) * 2
            self.surface_heading = True
        self.button_h = 23.0 if self.variant == "xp" else 32.0


def _badge_width(vm: CardVM, m: Metrics) -> int:
    count = min(len(vm.badges), m.o["max_badges"])
    more = len(vm.badges) - count
    counter = 10 + text_width(f"+{more}", m.fs * 0.8571, bold=True) + SLACK if more else 0
    return math.ceil(4 + count * 24 + counter)


def _subline_height(vm: CardVM, m: Metrics, avail: float) -> float:
    items = [text_width(vm.handle, m.fs)]
    if vm.pronouns:
        items.append(6.0)  # dot + margins
        items.append(text_width(vm.pronouns, m.fs))
    tag_index = -1
    if vm.server_tag and m.o.get("server_tag", True):
        tag_index = len(items)
        items.append(
            16 + (m.fs + 4 if vm.server_tag.badge_url else 0) + text_width(vm.server_tag.tag, m.fs, bold=True)
        )
    badge_index = -1
    if m.o["inline_badges"] and vm.badges:
        badge_index = len(items)
        items.append(_badge_width(vm, m))
    rows: list[list[int]] = [[]]
    line = 0.0
    for i, w in enumerate(items):
        w = min(w, avail)
        needed = w if not rows[-1] else line + 6 + w
        if rows[-1] and needed > avail:
            rows.append([i])
            line = w
        else:
            rows[-1].append(i)
            line = needed
    height = sum(
        max(m.tag_h if tag_index in row else m.body_line, 24 if badge_index in row else 0) for row in rows
    ) + 2 * (len(rows) - 1)
    return max(m.subline_min, height)


def _names_height(vm: CardVM, m: Metrics, avail: float) -> float:
    h = m.name_row + _subline_height(vm, m, avail)
    o = m.o
    if (o["inline_custom_status"] and vm.custom_status) or o["status_word"]:
        h += (8 if o["header_mode"] == "center" else 4) + m.body_line + 1
    return h


def activity_height(a: ActivityVM, m: Metrics) -> float:
    lines = (1 if a.details else 0) + (1 if a.state or a.party else 0)
    if a.timer_text and a.progress is None:
        lines += 1
    row = max(m.art, m.body_line + lines * m.small_line)
    h = m.surface_v + row
    if m.surface_heading:
        h += m.small_line + 8
    if a.progress is not None:
        h += 8 + m.small_line
    if a.buttons and m.o["buttons"]:
        n = len(a.buttons)
        h += 8 + n * m.button_h + (n - 1) * 8
    return h


def spotify_height(s: SpotifyVM, m: Metrics) -> float:
    lines = (1 if s.artists else 0) + (1 if s.album else 0)
    row = max(m.art, m.body_line + lines * m.small_line)
    h = m.surface_v + row
    if m.surface_heading:
        h += m.small_line + 8
    if s.progress is not None:
        h += 8 + m.small_line
    return h


def _badges_height(count: int, more: bool, avail: float) -> float:
    items = count + (1 if more else 0)
    per_row = max(1, int((avail - 6 + 2) // 24))
    rows = max(1, math.ceil(items / per_row))
    return rows * 22 + (rows - 1) * 2 + 2


def _links_height(vm: CardVM, m: Metrics, avail: float) -> float:
    rows, line = 1, 0.0
    for link in vm.links:
        w = min(avail, 10 + 14 + 6 + text_width(link.label, m.fs * 0.8571) + 10)
        if line and line + 6 + w > avail:
            rows += 1
            line = w
        else:
            line = w if not line else line + 6 + w
    return m.small_line + 8 + rows * 28 + (rows - 1) * 6


def _section_height(name: str, vm: CardVM, m: Metrics, avail: float) -> float | None:
    o = m.o
    if name == "badges":
        if not vm.badges or o["inline_badges"]:
            return None
        shown = min(len(vm.badges), o["max_badges"])
        return _badges_height(shown, len(vm.badges) > shown, avail)
    if name == "custom_status":
        if not vm.custom_status or o["cs_elsewhere"]:
            return None
        return 4 + m.body_line + 1
    if name == "bio":
        if not vm.bio:
            return None
        plain = markdown.plain_text(vm.bio)
        lines = wrap_lines(plain, m.fs, avail - 2)
        if o["bio_clamp"]:
            lines = min(lines, o["bio_clamp"])
        extra = 4 if markdown.image_urls(vm.bio) else 0
        return lines * m.body_line + extra
    if name == "activities":
        acts = vm.activities[: o["max_activities"]]
        if not acts:
            return None
        return sum(activity_height(a, m) for a in acts) + 12 * (len(acts) - 1)
    if name == "spotify":
        return spotify_height(vm.spotify, m) if vm.spotify else None
    if name == "platforms":
        if not vm.platforms or o["inline_platforms"]:
            return None
        return m.small_line + 8 + max(16.0, m.small_line)
    if name == "links":
        return _links_height(vm, m, avail) if vm.links else None
    if name == "member_since":
        return m.small_line + 8 + max(16.0, m.small_line)
    return None


def estimate_card_height(vm: CardVM, o: dict[str, Any]) -> tuple[int, int]:
    """``(width, height)`` in px for the card described by render options ``o``."""
    m = Metrics(o)
    inner_w = m.width - (4 if o["themed"] else 0)
    avail = inner_w - 2 * m.pad
    children: list[float] = []
    if m.variant == "xp":
        children.append(30)
    elif m.variant == "terminal":
        children.append(26)

    if o["has_header"]:
        mode = o["header_mode"]
        if mode == "banner":
            children.append(m.banner + m.a * 0.4375)
        elif mode == "row":
            names = _names_height(vm, m, avail - m.a - 12)
            children.append(m.pad + max(m.a, names))
        else:
            children.append(20 + m.a + 12 + _names_height(vm, m, avail) + 16)

    sections: list[float] = []
    if o["has_header"] and o["header_mode"] == "banner":
        sections.append(_names_height(vm, m, avail))
    for name in o["sections"]:
        h = _section_height(name, vm, m, avail)
        if h is not None:
            sections.append(h)
    gap = 8 if m.compact else 12
    body = 4 + 8 + sum(sections) + gap * max(0, len(sections) - 1)
    children.append(body)
    total = sum(children) + 8 * (len(children) - 1) + 4
    if o["themed"]:
        total += 4
    if frame := o["frame"]:
        return frame.width, int(math.ceil(total + SLACK)) + frame.top + frame.bottom
    return int(m.width), int(math.ceil(total + SLACK))


def estimate_widget_size(vm: CardVM, name: str, o: dict[str, Any]) -> tuple[int, int]:
    m = Metrics(o)
    fs = m.fs
    if name == "status":
        w = 12 + 12 + 8 + text_width(vm.status_label, fs, bold=True) + 12
        if vm.platforms:
            n = len(vm.platforms)
            w += 8 + 2 + n * fs * 1.1429 + (n - 1) * 2
        return int(math.ceil(w + SLACK)), 32
    if name == "platforms":
        if not vm.platforms:
            return int(24 + text_width("Not connected", fs * 0.8571) + SLACK), 32
        w = (
            24
            + sum(16 + 4 + text_width(p.label, fs * 0.8571) for p in vm.platforms)
            + 10 * (len(vm.platforms) - 1)
        )
        return int(math.ceil(w + SLACK)), 32
    if name == "avatar":
        size = int(math.ceil(m.a * 1.2))
        return size, size
    if name == "custom_status":
        cs = vm.custom_status
        if not cs:
            return int(28 + text_width("No custom status", fs * 0.8571) + SLACK), 36
        w = 28 + (fs * 1.2857 + 4 if cs.emoji else 0) + text_width(cs.text, fs)
        return int(min(480, math.ceil(w + SLACK))), 36
    if name == "activity":
        h = activity_height(vm.activities[0], m) if vm.activities else m.surface_v + m.small_line
        return int(m.width), int(math.ceil(h + 2))
    if name == "spotify":
        h = spotify_height(vm.spotify, m) if vm.spotify else m.surface_v + m.small_line
        return int(m.width), int(math.ceil(h + 2))
    if name == "badges":
        if not vm.badges:
            return int(14 + text_width("No badges", fs * 0.8571) + SLACK), 24
        return _badge_width(vm, m), 24
    raise ValueError(f"unknown widget {name!r}")
