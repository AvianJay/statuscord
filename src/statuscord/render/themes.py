"""Declarative themes.

A theme is a JSON document (``render/themes/*.json``) holding *values* for a fixed set of design
tokens. Every value is validated against :data:`TOKEN_SCHEMA` and turned into a CSS custom
property (``--sc-<token>``) by this module — themes and user overrides can never contribute raw
CSS, HTML or JavaScript. Visual differences that need real CSS rules (the Windows XP title bar,
terminal scanlines...) live in ``static/card.css`` behind the allowlisted ``variant`` token.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from importlib import resources
from typing import Any, Literal

TokenType = Literal["color", "length", "font", "choice"]

COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
LENGTH_RE = re.compile(r"^(\d{1,4})(?:\.(\d{1,2}))?(?:px)?$")
THEME_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")

# Fonts are referenced by id; only these stacks can ever reach CSS. No font files are bundled. The Noto
# families are what the Docker images install (the takumi renderer never falls back to system fonts).
FONT_STACKS: dict[str, str] = {
    "discord": '"gg sans","Noto Sans","Helvetica Neue",Helvetica,Arial,sans-serif',
    "system": 'system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans","Helvetica Neue",Arial,sans-serif',
    "rounded": 'ui-rounded,"SF Pro Rounded",Nunito,"Varela Round","Noto Sans",Arial,sans-serif',
    "serif": 'Georgia,"Times New Roman","Noto Serif",serif',
    "mono": '"gg mono","Source Code Pro",Consolas,"DejaVu Sans Mono","Noto Sans Mono","Liberation Mono",'
            "Menlo,monospace",
    "terminal": '"Cascadia Mono","JetBrains Mono","Fira Code","Source Code Pro",Consolas,"DejaVu Sans Mono",'
                '"Noto Sans Mono",Menlo,monospace',
    "tahoma": 'Tahoma,"Segoe UI",Verdana,"DejaVu Sans",Arial,sans-serif',
    "pixel": '"Press Start 2P","Pixelify Sans",VT323,"Lucida Console","Noto Sans Mono","Courier New",'
             "monospace",
}  # fmt: skip

LAYOUTS: dict[str, str] = {
    "profile": "Discord profile popout (banner, avatar, sections)",
    "compact": "Compact presence strip (avatar beside the name, no banner)",
}
VARIANTS = ("discord", "classic", "terminal", "xp", "pixel", "minimal")

_THEME_KEYS = {
    "id",
    "name",
    "description",
    "extends",
    "supports_transparent",
    "profile_colors",
    "layouts",
    "tokens",
}


class ThemeError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class TokenSpec:
    name: str
    type: TokenType
    label: str
    min: float | None = None
    max: float | None = None
    choices: tuple[str, ...] = ()
    editable: bool = True

    @property
    def css_var(self) -> str:
        return "--sc-" + self.name.replace("_", "-")

    def validate(self, value: Any) -> str:
        """Return the normalized token value or raise :class:`ThemeError`."""
        if isinstance(value, bool) or not isinstance(value, str | int | float):
            raise ThemeError(f"{self.name}: invalid value type")
        text = str(value).strip()
        if len(text) > 32:
            raise ThemeError(f"{self.name}: value too long")
        if self.type == "color":
            if text.lower() == "transparent":
                return "transparent"
            if not COLOR_RE.fullmatch(text):
                raise ThemeError(f"{self.name}: colors must be #rgb, #rrggbb, #rrggbbaa or 'transparent'")
            return text.lower()
        if self.type == "length":
            m = LENGTH_RE.fullmatch(text)
            if not m:
                raise ThemeError(f"{self.name}: lengths must be a number of px")
            number = float(text.removesuffix("px"))
            assert self.min is not None and self.max is not None
            if not self.min <= number <= self.max:
                raise ThemeError(f"{self.name}: must be between {self.min:g} and {self.max:g} px")
            return f"{number:g}"
        if self.type == "font":
            if text not in FONT_STACKS:
                raise ThemeError(f"{self.name}: unknown font {text!r} (allowed: {', '.join(FONT_STACKS)})")
            return text
        if text not in self.choices:
            raise ThemeError(f"{self.name}: must be one of {', '.join(self.choices)}")
        return text

    def css_value(self, normalized: str) -> str:
        if self.type == "length":
            return f"{normalized}px"
        if self.type == "font":
            return FONT_STACKS[normalized]
        return normalized

    def describe(self, default: str) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.type, "default": default, "label": self.label}
        if self.type == "length":
            data["min"], data["max"] = self.min, self.max
        if self.type == "choice":
            data["choices"] = list(self.choices)
        if self.type == "font":
            data["choices"] = list(FONT_STACKS)
        return data


def _c(name: str, label: str) -> TokenSpec:
    return TokenSpec(name, "color", label)


def _l(name: str, label: str, lo: float, hi: float) -> TokenSpec:
    return TokenSpec(name, "length", label, min=lo, max=hi)


TOKEN_SCHEMA: dict[str, TokenSpec] = {
    t.name: t
    for t in (
        _c("background", "Card background"),
        _c("surface", "Section background"),
        _c("text", "Text"),
        _c("text_strong", "Headings and names"),
        _c("text_muted", "Muted text"),
        _c("link", "Links"),
        _c("accent", "Accent"),
        _c("banner", "Banner colour (no banner image)"),
        _c("border", "Borders"),
        _c("pill", "Pill background"),
        _c("code", "Code background"),
        _c("track", "Progress track"),
        _c("progress", "Progress bar"),
        _c("status_online", "Online"),
        _c("status_idle", "Idle"),
        _c("status_dnd", "Do Not Disturb"),
        _c("status_offline", "Offline"),
        _c("status_streaming", "Streaming"),
        _l("width", "Card width", 240, 640),
        _l("radius", "Card corner radius", 0, 32),
        _l("section_radius", "Section corner radius", 0, 24),
        _l("border_width", "Border width", 0, 8),
        _l("banner_height", "Banner height", 0, 240),
        _l("avatar_size", "Avatar size", 48, 128),
        _l("font_size", "Base font size", 10, 20),
        TokenSpec("font", "font", "Font"),
        TokenSpec("font_heading", "font", "Heading font"),
        TokenSpec("font_mono", "font", "Monospace font"),
        TokenSpec("avatar_shape", "choice", "Avatar shape", choices=("circle", "rounded", "square")),
        TokenSpec("shadow", "choice", "Shadow", choices=("none", "soft", "hard")),
        TokenSpec("backdrop", "choice", "Backdrop", choices=("none", "album")),
        TokenSpec("variant", "choice", "Style", choices=VARIANTS, editable=False),
        TokenSpec("mode", "choice", "Colour mode", choices=("dark", "light"), editable=False),
    )
}

# Tokens that become ``data-sc-*`` attributes instead of (or in addition to) CSS variables.
ATTRIBUTE_TOKENS = ("avatar_shape", "shadow", "backdrop", "variant", "mode")


@dataclass(frozen=True, slots=True)
class Theme:
    id: str
    name: str
    description: str
    tokens: dict[str, str]
    supports_transparent: bool = True
    profile_colors: bool = False
    layouts: tuple[str, ...] = tuple(LAYOUTS)
    editable: tuple[str, ...] = field(default_factory=tuple)

    def resolve(self, overrides: dict[str, str] | None = None) -> dict[str, str]:
        """Theme tokens with (already validated) overrides applied."""
        tokens = dict(self.tokens)
        for key, value in (overrides or {}).items():
            if key in self.editable:
                tokens[key] = value
        return tokens

    def summary(self) -> dict[str, Any]:
        t = self.tokens
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "preview": {"background": t["background"], "foreground": t["text"], "accent": t["accent"]},
            "tokens": {name: TOKEN_SCHEMA[name].describe(t[name]) for name in self.editable},
            "supports_transparent": self.supports_transparent,
            "layouts": list(self.layouts),
        }

    def validate_overrides(self, overrides: dict[str, Any]) -> dict[str, str]:
        if not isinstance(overrides, dict):
            raise ThemeError("tokens must be an object")
        if len(overrides) > 64:
            raise ThemeError("too many token overrides")
        normalized: dict[str, str] = {}
        for key, value in overrides.items():
            if not isinstance(key, str) or key not in TOKEN_SCHEMA or key not in self.editable:
                raise ThemeError(f"unknown token {str(key)[:40]!r} for theme {self.id!r}")
            normalized[key] = TOKEN_SCHEMA[key].validate(value)
        return normalized


def css_declarations(tokens: dict[str, str]) -> str:
    """``--sc-x:value;`` declarations for validated tokens (safe to place in a style attribute)."""
    parts = []
    for name, spec in TOKEN_SCHEMA.items():
        if name in ATTRIBUTE_TOKENS or name not in tokens:
            continue
        value = spec.css_value(tokens[name])
        if spec.type == "font":
            value = value.replace('"', "'")  # keep the declaration attribute-safe
        parts.append(f"{spec.css_var}:{value}")
    return ";".join(parts)


def length(tokens: dict[str, str], name: str) -> float:
    return float(tokens[name])


class ThemeRegistry:
    def __init__(self, themes: dict[str, Theme], default: str = "discord-dark") -> None:
        if default not in themes:
            raise ThemeError(f"default theme {default!r} missing")
        self.themes = themes
        self.default_id = default

    @property
    def default(self) -> Theme:
        return self.themes[self.default_id]

    def get(self, theme_id: str | None) -> Theme | None:
        return self.themes.get(theme_id or "")

    def __contains__(self, theme_id: object) -> bool:
        return theme_id in self.themes

    @classmethod
    def load_default(cls) -> ThemeRegistry:
        docs: dict[str, dict[str, Any]] = {}
        folder = resources.files("statuscord.render").joinpath("themes")
        for entry in sorted(folder.iterdir(), key=lambda e: e.name):
            if entry.name.endswith(".json"):
                doc = json.loads(entry.read_text(encoding="utf-8"))
                docs[str(doc.get("id"))] = doc
        return cls.from_documents(docs)

    @classmethod
    def from_documents(cls, docs: dict[str, dict[str, Any]]) -> ThemeRegistry:
        themes: dict[str, Theme] = {}

        def build(theme_id: str, chain: tuple[str, ...] = ()) -> Theme:
            if theme_id in themes:
                return themes[theme_id]
            if theme_id in chain:
                raise ThemeError(f"theme inheritance cycle: {' -> '.join((*chain, theme_id))}")
            doc = docs.get(theme_id)
            if doc is None:
                raise ThemeError(f"unknown theme {theme_id!r}")
            theme = parse_theme(doc, lambda parent: build(parent, (*chain, theme_id)))
            themes[theme_id] = theme
            return theme

        for theme_id in docs:
            build(theme_id)
        return cls(themes)


def parse_theme(doc: dict[str, Any], parent_lookup: Any = None) -> Theme:
    """Validate a theme document (strict: unknown keys, tokens or values are rejected)."""
    if not isinstance(doc, dict):
        raise ThemeError("theme must be an object")
    unknown = set(doc) - _THEME_KEYS
    if unknown:
        raise ThemeError(f"unknown theme keys: {', '.join(sorted(unknown))}")
    theme_id = doc.get("id")
    if not isinstance(theme_id, str) or not THEME_ID_RE.fullmatch(theme_id):
        raise ThemeError("theme id must match [a-z0-9-]")
    name, description = doc.get("name"), doc.get("description", "")
    if not isinstance(name, str) or not 0 < len(name) <= 40:
        raise ThemeError(f"{theme_id}: name must be 1-40 characters")
    if not isinstance(description, str) or len(description) > 200:
        raise ThemeError(f"{theme_id}: description must be at most 200 characters")

    base: dict[str, str] = {}
    parent: Theme | None = None
    if doc.get("extends"):
        if parent_lookup is None:
            raise ThemeError(f"{theme_id}: cannot resolve parent theme")
        parent = parent_lookup(str(doc["extends"]))
        base = dict(parent.tokens)

    raw_tokens = doc.get("tokens", {})
    if not isinstance(raw_tokens, dict):
        raise ThemeError(f"{theme_id}: tokens must be an object")
    for key, value in raw_tokens.items():
        spec = TOKEN_SCHEMA.get(key)
        if spec is None:
            raise ThemeError(f"{theme_id}: unknown token {key!r}")
        base[key] = spec.validate(value)
    missing = [k for k in TOKEN_SCHEMA if k not in base]
    if missing:
        raise ThemeError(f"{theme_id}: missing tokens {', '.join(missing)}")

    layouts = doc.get("layouts", list(parent.layouts) if parent else list(LAYOUTS))
    if not isinstance(layouts, list) or not layouts or any(lay not in LAYOUTS for lay in layouts):
        raise ThemeError(f"{theme_id}: layouts must be a non-empty subset of {', '.join(LAYOUTS)}")

    def flag(key: str, default: bool) -> bool:
        value = doc.get(key, default)
        if not isinstance(value, bool):
            raise ThemeError(f"{theme_id}: {key} must be a boolean")
        return value

    return Theme(
        id=theme_id,
        name=name,
        description=description,
        tokens=base,
        supports_transparent=flag("supports_transparent", parent.supports_transparent if parent else True),
        profile_colors=flag("profile_colors", parent.profile_colors if parent else False),
        layouts=tuple(layouts),
        editable=tuple(n for n, s in TOKEN_SCHEMA.items() if s.editable),
    )
