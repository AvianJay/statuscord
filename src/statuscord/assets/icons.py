"""Platform and status icon registry (color-configurable standalone SVG).

Every icon records its provenance and license. Renderers (HTML/SVG/PNG) use these SVGs
directly; the Discord Components V2 renderer uses Application Emojis generated from them by the
``statuscord assets`` CLI (see :mod:`statuscord.assets.emoji`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from ..models.presence import Status

# Avatar status-dot colors used by the current Discord web client (build 2026-12-15), identical in
# every client theme. Source: client bundle (not an official brand spec) — see
# docs/research/discord-presence-and-profile.md §7. Themes may override them.
STATUS_COLORS: dict[str, str] = {
    Status.ONLINE: "#45a366",
    Status.IDLE: "#ffc04e",
    Status.DND: "#da3e44",
    Status.OFFLINE: "#84858d",
    "streaming": "#9147ff",
}
STATUS_COLOR_SOURCES: dict[str, str] = {
    key: "Discord web client status-dot token, verified 2026-12-16" for key in STATUS_COLORS
}


@dataclass(frozen=True, slots=True)
class PathSpec:
    d: str
    fill_rule: str | None = None
    clip_rule: str | None = None


@dataclass(frozen=True, slots=True)
class Icon:
    id: str
    label: str
    view_box: str
    paths: tuple[PathSpec, ...]
    source: str
    license: str
    original_view_box: str | None = None
    notes: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    def path_markup(self) -> str:
        """The registry's validated geometry, for standalone and nested SVG elements."""
        return "".join(
            f'<path d="{p.d}"'
            + (f' fill-rule="{p.fill_rule}"' if p.fill_rule else "")
            + (f' clip-rule="{p.clip_rule}"' if p.clip_rule else "")
            + "/>"
            for p in self.paths
        )

    def svg(
        self,
        color: str = "currentColor",
        *,
        size: int | None = None,
        title: str | None = None,
        view_box: str | None = None,
    ) -> str:
        """Standalone SVG markup. ``color`` must be a CSS color (validated by callers)."""
        dims = f' width="{size}" height="{size}"' if size else ""
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box or self.view_box}"{dims} '
            f'fill="{escape(color)}" role="img" aria-label="{escape(title or self.label)}">'
        ]
        if title:
            parts.append(f"<title>{escape(title)}</title>")
        parts.append(self.path_markup())
        parts.append("</svg>")
        return "".join(parts)

    def symbol(self, symbol_id: str) -> str:
        """``<symbol>`` for inline sprite use (``<use href="#id" fill="...">``)."""
        inner = self.path_markup()
        return f'<symbol id="{escape(symbol_id)}" viewBox="{self.view_box}">{inner}</symbol>'


# Apache-2.0 Material artwork. Web and embedded match Vencord PlatformIndicators; mobile matches
# its original 24px phone, not the later Discord mask. Keep per-icon changes and credits in NOTICE.
# See docs/assets-and-licensing.md for the pinned sources and optional local overrides.
_MATERIAL_VIEWBOX = "0 -960 960 960"
_APACHE = "Apache-2.0 (Google Material Design icons)"

PLATFORM_ICONS: dict[str, Icon] = {
    "desktop": Icon(
        id="desktop",
        label="Desktop",
        view_box=_MATERIAL_VIEWBOX,
        paths=(
            PathSpec(
                "M320-120v-80h80v-80H160q-33 0-56.5-23.5T80-360v-400q0-33 23.5-56.5T160-840h640q33 0 56.5"
                " 23.5T880-760v400q0 33-23.5 56.5T800-280H560v80h80v80H320Z"
            ),
        ),
        source="Google Material Symbols 'desktop_windows' (FILL1, 24px), https://github.com/google/material-design-icons",
        license=_APACHE,
    ),
    "mobile": Icon(
        id="mobile",
        label="Mobile",
        view_box="0 0 24 24",
        paths=(
            PathSpec(
                "M15.5 1h-8A2.5 2.5 0 0 0 5 3.5v17A2.5 2.5 0 0 0 7.5 23h8a2.5 2.5 0 0 0 2.5-2.5"
                "v-17A2.5 2.5 0 0 0 15.5 1zm-4 21c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5"
                " 1.5-.67 1.5-1.5 1.5zm4.5-4H7V4h9v14z"
            ),
        ),
        source="Google Material Icons 'phone_iphone' (24px), radius-2.5 corner arcs (modified)",
        license=_APACHE,
        notes="Matches Vencord PlatformIndicators 33c33eb (original mobile icon).",
    ),
    "web": Icon(
        id="web",
        label="Web",
        view_box="0 0 24 24",
        paths=(
            PathSpec(
                "M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2Zm-1 17.93c-3.95-.49-7-"
                "3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93Zm6.9-2.54c-.26-.81-1-1.39-1.9-"
                "1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 "
                "5 7.41 0 2.08-.8 3.97-2.1 5.39Z"
            ),
        ),
        source="Google Material Icons 'public' (24px), uppercase closepath commands",
        license=_APACHE,
        notes="Matches Vencord PlatformIndicators a272554.",
    ),
    "embedded": Icon(
        id="embedded",
        label="Console / Embedded",
        view_box="0 0 24 24",
        paths=(
            PathSpec(
                "M3.06 20.4q-1.53 0-2.37-1.065T.06 16.74l1.26-9q.27-1.8 1.605-2.97T6.06 3.6h11.88q1.8 0 "
                "3.135 1.17t1.605 2.97l1.26 9q.21 1.53-.63 2.595T20.94 20.4q-.63 0-1.17-.225T18.78 19.5l-2.7-"
                "2.7H7.92l-2.7 2.7q-.45.45-.99.675t-1.17.225Zm14.94-7.2q.51 0 .855-.345T19.2 12q0-.51-.345-"
                ".855T18 10.8q-.51 0-.855.345T16.8 12q0 .51.345 .855T18 13.2Zm-2.4-3.6q.51 0 .855-.345T16.8 "
                "8.4q0-.51-.345-.855T15.6 7.2q-.51 0-.855.345T14.4 8.4q0 .51.345 .855T15.6 9.6ZM6.9 "
                "13.2h1.8v-2.1h2.1v-1.8h-2.1v-2.1h-1.8v2.1h-2.1v1.8h2.1v2.1Z"
            ),
        ),
        source="Google Material Symbols 'sports_esports' (FILL1), cropped and scaled x0.03 (modified)",
        license=_APACHE,
        original_view_box=_MATERIAL_VIEWBOX,
        notes="Matches Vencord PlatformIndicators a272554. Experimental; shown only when reported.",
    ),
    "vr": Icon(
        id="vr",
        label="VR",
        view_box=_MATERIAL_VIEWBOX,
        paths=(
            PathSpec(
                "M300-240q-66 0-113-47t-47-113v-163q0-51 32-89.5t82-47.5q57-11 113-15.5t113-4.5q57 0 "
                "113.5 4.5T706-700q50 10 82 48t32 89v163q0 66-47 113t-113 47h-40q-13 "
                "0-26-1.5t-25-6.5l-64-22q-12-5-25-5t-25 5l-64 22q-12 5-25 6.5t-26 1.5h-40Zm0-80h40q7 0 "
                "13.5-1t12.5-3q29-9 56.5-19t57.5-10q30 0 58 9.5t56 19.5q6 2 12.5 3t13.5 1h40q33 0 "
                "56.5-23.5T740-400v-163q0-22-14-38t-35-21q-52-11-104.5-14.5T480-640q-54 0-106 4t-105 "
                "14q-21 4-35 20.5T220-563v163q0 33 23.5 56.5T300-320ZM40-400v-160h60v160H40Zm820 "
                "0v-160h60v160h-60Zm-560 80q-33 0-56.5-23.5T220-400v-163q0-22 14-38.5t35-20.5q53-10 "
                "105-14t106-4q54 0 106.5 3.5T691-622q21 5 35 21t14 38v163q0 33-23.5 56.5T660-320h-40q-7 "
                "0-13.5-1t-12.5-3q-28-10-56-19.5t-58-9.5q-30 0-57.5 10T366-324q-6 2-12.5 3t-13.5 1h-40Z"
            ),
        ),
        source="Google Material Symbols 'head_mounted_device' (FILL1, 24px), https://github.com/google/material-design-icons",
        license=_APACHE,
        notes="Shown when the gateway reports client_status.vr (documented since 2026-08-03).",
    ),
}


def load_icon_set(path: str | Path) -> list[str]:
    """Override platform icons from a local JSON icon set (e.g. a private Discord-reference set that
    must not be redistributed). Format: ``{"icons": {"desktop": {"view_box", "paths": [{"d", "fill_rule"?,
    "clip_rule"?}], "source", "license", "original_view_box"?}}}``. Returns the overridden ids."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    changed: list[str] = []
    for icon_id, spec in (data.get("icons") or {}).items():
        if icon_id not in PLATFORM_ICONS or not isinstance(spec, dict):
            continue
        paths = tuple(
            PathSpec(str(p["d"]), p.get("fill_rule"), p.get("clip_rule"))
            for p in spec.get("paths", [])
            if p.get("d")
        )
        view_box = str(spec.get("view_box", ""))
        if (
            not paths
            or not _VIEWBOX_RE.fullmatch(view_box)
            or any(
                not _PATH_RE.fullmatch(p.d) or p.fill_rule not in _RULES or p.clip_rule not in _RULES
                for p in paths
            )
        ):
            raise ValueError(f"invalid icon definition for {icon_id!r}")
        PLATFORM_ICONS[icon_id] = Icon(
            id=icon_id,
            label=PLATFORM_ICONS[icon_id].label,
            view_box=view_box,
            paths=paths,
            source=str(spec.get("source", "local icon set")),
            license=str(spec.get("license", "unknown")),
            original_view_box=spec.get("original_view_box"),
            notes=str(spec.get("notes", "")),
        )
        changed.append(icon_id)
    return changed


_VIEWBOX_RE = re.compile(r"^-?[\d.]+ -?[\d.]+ [\d.]+ [\d.]+$")
_RULES = (None, "nonzero", "evenodd")
_PATH_RE = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9eE.,\s+-]{1,20000}$")


# Status indicator shapes: original Statuscord geometry (simple primitives) in a 0 0 16 16 box,
# proportioned like Discord's indicators. Licensed with the project (GPL-3.0-or-later).
_STATUS_SHAPES: dict[str, str] = {
    "online": '<circle cx="8" cy="8" r="8"/>',
    # Crescent: the 8px circle minus a 6px circle centered at (4, 4).
    "idle": '<path d="M8.49 .01A8 8 0 1 1 .01 8.49 6 6 0 0 0 8.49 .01Z"/>',
    "dnd": '<path fill-rule="evenodd"'
    ' d="M8 16A8 8 0 1 0 8 0a8 8 0 0 0 0 16ZM4 6a2 2 0 1 0 0 4h8a2 2 0 1 0 0-4H4Z"/>',
    "offline": '<path fill-rule="evenodd"'
    ' d="M8 16A8 8 0 1 0 8 0a8 8 0 0 0 0 16Zm0-4a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z"/>',
    "streaming": '<path fill-rule="evenodd" d="M8 16A8 8 0 1 0 8 0a8 8 0 0 0 0 16ZM5.6 4v8l6.93-4L5.6 4Z"/>',
}


def status_svg(status: str, color: str | None = None, *, size: int | None = None) -> str:
    shape = _STATUS_SHAPES.get(status, _STATUS_SHAPES["offline"])
    fill = escape(color or STATUS_COLORS.get(status, STATUS_COLORS[Status.OFFLINE]))
    dims = f' width="{size}" height="{size}"' if size else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"{dims} fill="{fill}" role="img" '
        f'aria-label="{escape(status)}">{shape}</svg>'
    )


def status_shape(status: str) -> str:
    """Inner SVG markup (0 0 16 16 coordinate space) for composing into larger SVGs."""
    return _STATUS_SHAPES.get(status, _STATUS_SHAPES["offline"])


def platform_svg(platform: str, status: str, *, size: int | None = None) -> str | None:
    icon = PLATFORM_ICONS.get(platform)
    if icon is None:
        return None
    color = STATUS_COLORS.get(status, STATUS_COLORS[Status.OFFLINE])
    return icon.svg(color, size=size, title=f"{icon.label}: {status}")


def emoji_name(platform: str, status: str) -> str:
    """Canonical Application Emoji name, e.g. ``desktop_online``."""
    return f"{platform}_{status}"
