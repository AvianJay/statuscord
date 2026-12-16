"""Shields.io-style status badges as pure SVG (no foreignObject, no external references).

Text widths are estimated with a Verdana width table and pinned with ``textLength`` so the badge
looks identical regardless of the fonts installed on the viewer's machine.
"""

from __future__ import annotations

from dataclasses import dataclass

from markupsafe import escape

from ..assets.icons import PLATFORM_ICONS, STATUS_COLORS, status_shape
from .text import clean, text_width
from .viewmodel import CardVM

BADGE_STYLES = ("flat", "flat-square", "for-the-badge")
BADGE_PARTS = ("status", "activity", "custom", "platforms")
DEFAULT_SHOW = ("status", "activity", "platforms")
LABEL_BG = "#555555"
MESSAGE_BG = "#2b2d31"
MAX_MESSAGE = 64


@dataclass(frozen=True, slots=True)
class BadgeStyle:
    height: int
    font_size: float
    bold: bool
    spacing: float
    pad: float
    radius: float
    gloss: bool
    upper: bool
    icon: float


STYLES = {
    "flat": BadgeStyle(
        height=20, font_size=11, bold=False, spacing=0, pad=6, radius=3, gloss=True, upper=False, icon=11
    ),
    "flat-square": BadgeStyle(
        height=20, font_size=11, bold=False, spacing=0, pad=6, radius=0, gloss=False, upper=False, icon=11
    ),
    "for-the-badge": BadgeStyle(
        height=28, font_size=10, bold=True, spacing=1.25, pad=12, radius=4, gloss=False, upper=True, icon=13
    ),
}


def parse_show(value: str | None) -> tuple[str, ...]:
    if not value:
        return DEFAULT_SHOW
    parts = tuple(dict.fromkeys(p.strip().lower() for p in value.split(",") if p.strip() in BADGE_PARTS))
    return parts or DEFAULT_SHOW


def message_text(vm: CardVM, show: tuple[str, ...]) -> str:
    parts: list[str] = []
    if "status" in show:
        parts.append(vm.status_label)
    if "custom" in show and vm.custom_status:
        cs = vm.custom_status
        emoji = cs.emoji.name if cs.emoji and not cs.emoji.url and cs.emoji.name else ""
        text = " ".join(p for p in (emoji, cs.text) if p)
        if text:
            parts.append(text)
    if "activity" in show:
        if vm.activities:
            parts.append(vm.activities[0].summary)
        elif vm.spotify:
            parts.append(vm.t("card.track", song=vm.spotify.song))
    return clean(" · ".join(p for p in parts if p), MAX_MESSAGE)


def _text(x: float, width: float, y: float, value: str, style: BadgeStyle, fill: str = "#fff") -> str:
    """Shields' trick: draw at 10x scale for sub-pixel precise ``textLength``."""
    t = escape(value)
    common = (
        f'x="{x * 10:.0f}" textLength="{width * 10:.0f}" lengthAdjust="spacingAndGlyphs" '
        f'transform="scale(.1)"'
    )
    shadow = ""
    if style.gloss:
        shadow = (
            f'<text aria-hidden="true" {common} y="{(y + 1) * 10:.0f}" '
            f'fill="#010101" fill-opacity=".3">{t}</text>'
        )
    return f'{shadow}<text {common} y="{y * 10:.0f}" fill="{fill}">{t}</text>'


def _platform_icon(platform: str, status: str, description: str, x: float, y: float, size: float) -> str:
    icon = PLATFORM_ICONS.get(platform)
    if icon is None:
        return ""
    color = STATUS_COLORS.get(status, STATUS_COLORS["offline"])
    title = escape(description)
    # A nested viewport also handles non-zero origins (e.g. Material Symbols' y=-960).
    return (
        f'<svg x="{x:.2f}" y="{y:.2f}" width="{size}" height="{size}" '
        f'viewBox="{icon.view_box}" fill="{color}"><title>{title}</title>{icon.path_markup()}</svg>'
    )


def render_badge(
    vm: CardVM, *, style: str = "flat", label: str | None = None, show: tuple[str, ...] = DEFAULT_SHOW
) -> str:
    st = STYLES.get(style, STYLES["flat"])
    label_text = clean(vm.display_name if label is None else label, 32)
    message = message_text(vm, show) or vm.status_label
    if st.upper:
        label_text, message = label_text.upper(), message.upper()

    def tw(value: str) -> float:
        return round(text_width(value, st.font_size, table="verdana", bold=st.bold, spacing=st.spacing), 1)

    h = st.height
    label_w = tw(label_text)
    label_box = label_w + st.pad * 2 if label_text else 0.0

    dot = st.font_size * 0.75
    message_w = tw(message)
    platforms = [p for p in vm.platforms if p.id in PLATFORM_ICONS] if "platforms" in show else []
    icons_w = (len(platforms) * (st.icon + 2) + 2) if platforms else 0.0
    status_on = "status" in show
    msg_box = st.pad + (dot + 5 if status_on else 0) + message_w + icons_w + st.pad
    total = round(label_box + msg_box)
    msg_box = total - label_box

    y_text = h / 2 + st.font_size * 0.36
    parts: list[str] = []
    title = f"{label_text}: {message}" if label_text else message
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{h}" viewBox="0 0 {total} {h}" '
        f'lang="{vm.t.lang}" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>'
    )
    if st.gloss:
        parts.append(
            '<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
            '<stop offset="1" stop-opacity=".1"/></linearGradient>'
        )
    parts.append(
        f'<clipPath id="r"><rect width="{total}" height="{h}" rx="{st.radius}" fill="#fff"/></clipPath>'
    )
    parts.append('<g clip-path="url(#r)">')
    if label_box:
        parts.append(f'<rect width="{label_box:.1f}" height="{h}" fill="{LABEL_BG}"/>')
    parts.append(f'<rect x="{label_box:.1f}" width="{msg_box:.1f}" height="{h}" fill="{MESSAGE_BG}"/>')
    if st.gloss:
        parts.append(f'<rect width="{total}" height="{h}" fill="url(#s)"/>')
    parts.append("</g>")

    weight = ' font-weight="bold"' if st.bold else ""
    parts.append(
        f'<g fill="#fff" text-anchor="start" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        f'text-rendering="geometricPrecision" font-size="{st.font_size * 10:.0f}"{weight}>'
    )
    if label_text:
        parts.append(_text(st.pad, label_w, y_text, label_text, st))
    x = label_box + st.pad
    if status_on:
        color = STATUS_COLORS.get(vm.status, STATUS_COLORS["offline"])
        scale = dot / 16
        parts.append(
            f'<g transform="translate({x:.2f} {(h - dot) / 2:.2f}) scale({scale:.4f})" fill="{color}">'
            f"{status_shape(vm.status)}</g>"
        )
        x += dot + 5
    parts.append(_text(x, message_w, y_text, message, st))
    parts.append("</g>")
    x += message_w + 4
    for p in platforms:
        parts.append(
            _platform_icon(p.id, p.status, f"{p.label}: {p.status_label}", x, (h - st.icon) / 2, st.icon)
        )
        x += st.icon + 2
    parts.append("</svg>")
    return "".join(parts)
