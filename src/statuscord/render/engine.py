"""Rendering engine: one :class:`UserSnapshot` in, HTML / SVG / PNG / badges / widgets out.

Data flow::

    UserSnapshot (privacy-filtered) ──► viewmodel.build_view ──► CardVM
    CardConfig + query ──► RenderEngine.options ──► CardOptions (validated theme tokens)
    CardVM + CardOptions ──► Jinja (_card.html.j2) ──► XHTML fragment
        ├─ HTML pages / embeds: fragment + /static/card.css + /static/live.js
        ├─ SVG: images inlined as data: URIs (SafeImageFetcher) + CSS inlined, in <foreignObject>
        └─ PNG: the same document rasterised by headless Chromium (network blocked) or by the
              native Takumi CLI (no browser; never fetches, reads no files) — STATUSCORD_PNG_BACKEND
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field, replace
from importlib import resources
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup, escape

from ..config import PngBackend
from ..models.customization import BADGE_LIMIT
from ..models.settings import CardConfig
from ..models.snapshot import UserSnapshot
from ..security.fetch import SafeImageFetcher
from . import components, markdown
from .badge import parse_show, render_badge
from .cache import TTLCache
from .i18n import ENGLISH, LANGUAGES, Translator
from .layout import estimate_card_height, estimate_widget_size
from .png import ChromiumRasterizer, PngUnavailable
from .takumi import TakumiRasterizer, configured_fonts
from .text import clean
from .themes import (
    ATTRIBUTE_TOKENS,
    LAYOUTS,
    TOKEN_SCHEMA,
    Theme,
    ThemeError,
    ThemeRegistry,
    css_declarations,
)
from .viewmodel import CardVM, build_view, discord_sized, spotify_sized

if TYPE_CHECKING:
    from ..runtime import Runtime

log = logging.getLogger(__name__)

WIDGETS: tuple[tuple[str, str, str], ...] = (
    ("header", "Header", "Banner, avatar with status, display name, username, pronouns and server tag"),
    ("badges", "Badges", "Profile badges"),
    ("custom_status", "Custom status", "Your custom status with emoji"),
    ("bio", "Bio", "Your Statuscord bio (supports a small subset of Discord markdown)"),
    ("activities", "Activities", "Games and other Rich Presence activities"),
    ("spotify", "Spotify", "What you are listening to, with album art and progress"),
    ("platforms", "Platforms", "Desktop / mobile / web indicators, each coloured by its own status"),
    ("links", "Links", "Your profile links"),
    ("member_since", "Member since", "Discord account creation date"),
)
WIDGET_IDS = tuple(w[0] for w in WIDGETS)
STANDALONE_WIDGETS = ("status", "platforms", "avatar", "custom_status", "activity", "spotify", "badges")
IMG_HOSTS = ("https://cdn.discordapp.com", "https://media.discordapp.net", "https://i.scdn.co", "https://i.ytimg.com",
             "https://static-cdn.jtvnw.net")  # fmt: skip
STATIC_TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".svg": "image/svg+xml"}  # fmt: skip
INLINE_TIMEOUT = 8.0

_LOGO = Markup('<img width="28" height="28" src="/static/favicon.svg" alt="" />')
# A neutral "log in" glyph (not Discord's logo).
_LOGIN_MARK = Markup(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
    '<path d="M10 3h9a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-9v-2h9V5h-9V3'
    "Zm1.6 4.6L16 12l-4.4 4.4-1.4-1.4 2-2H3v-2h9.2"
    'l-2-2 1.4-1.4Z"/></svg>'
)


@dataclass(slots=True)
class CardOptions:
    theme: Theme
    tokens: dict[str, str]
    layout: str = "profile"
    widgets: list[str] = field(default_factory=lambda: list(CardConfig().widgets))
    transparent: bool = False
    animate: bool = True
    adaptive_spotify: bool = False
    t: Translator = ENGLISH
    live_query: dict[str, str] = field(default_factory=dict)

    def key(self) -> str:
        data = {
            "t": self.theme.id,
            "k": self.tokens,
            "l": self.layout,
            "w": self.widgets,
            "tr": self.transparent,
            "a": self.animate,
            "as": self.adaptive_spotify,
            "lang": self.t.lang,
        }
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class StaticAsset:
    body: bytes
    content_type: str
    etag: str


def _minify_css(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{};,])\s*", r"\1", css)
    return css.strip()


def snapshot_hash(snapshot: UserSnapshot) -> str:
    payload = snapshot.model_dump_json(exclude={"generated_at"})
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def _flag(value: str | None) -> bool | None:
    if value is None:
        return None
    text = value.strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return None


class RenderEngine:
    def __init__(self, runtime: Runtime, *, fetcher: SafeImageFetcher | None = None) -> None:
        self.rt = runtime
        self.settings = runtime.settings
        self.themes = ThemeRegistry.load_default()
        root = resources.files("statuscord.render")
        self.env = Environment(
            loader=FileSystemLoader(str(root.joinpath("templates"))),
            autoescape=select_autoescape(default=True, default_for_string=True),
            undefined=StrictUndefined,
            trim_blocks=False,
            lstrip_blocks=False,
        )
        self.static = self._load_static(root.joinpath("static"))
        # Only the bundled, minified card stylesheet is embedded in both XHTML and HTML.
        css = _minify_css(self.static["card.css"].body.decode())
        if "<" in css or "&" in css:
            raise RuntimeError("card.css: inlined CSS must not contain '<' or '&' outside comments")
        self.card_css = Markup(css)  # noqa: S704 - validated package asset, not user CSS
        self.env.globals.update(
            icon=components.icon,
            platform_icon=components.platform_icon,
            status_dot=components.status_dot,
            static_url=self.static_url,
            languages=LANGUAGES,
            logo=_LOGO,
            discord_mark=_LOGIN_MARK,
        )
        self.fetcher = fetcher or SafeImageFetcher(
            self.settings.allowed_asset_hosts,
            max_bytes=self.settings.asset_max_bytes,
            concurrency=8,
        )
        self.cache = TTLCache(ttl=float(max(0, self.settings.render_cache_ttl_seconds)))
        self.png: ChromiumRasterizer | TakumiRasterizer = self._rasterizer()

    def _rasterizer(self) -> ChromiumRasterizer | TakumiRasterizer:
        concurrency = max(1, self.settings.render_max_concurrency)
        if self.settings.png_backend == PngBackend.TAKUMI:
            return TakumiRasterizer(
                executable=self.settings.takumi_executable,
                fonts=configured_fonts(self.settings.takumi_fonts),
                max_concurrency=concurrency,
            )
        return ChromiumRasterizer(executable=self.settings.chromium_executable, max_concurrency=concurrency)

    # ------------------------------------------------------------------ static assets
    @staticmethod
    def _load_static(folder: Any) -> dict[str, StaticAsset]:
        assets: dict[str, StaticAsset] = {}
        for entry in folder.iterdir():
            suffix = "." + entry.name.rsplit(".", 1)[-1]
            if suffix not in STATIC_TYPES:
                continue
            body = entry.read_bytes()
            assets[entry.name] = StaticAsset(
                body, STATIC_TYPES[suffix], hashlib.sha256(body).hexdigest()[:12]
            )
        return assets

    def static_url(self, name: str) -> str:
        asset = self.static.get(name)
        return f"/static/{name}?v={asset.etag}" if asset else f"/static/{name}"

    # ------------------------------------------------------------------ dashboard contract
    def theme_summaries(self) -> list[dict[str, Any]]:
        return [t.summary() for t in self.themes.themes.values()]

    def available_widgets(self) -> list[dict[str, Any]]:
        return [{"id": wid, "name": name, "description": desc} for wid, name, desc in WIDGETS]

    def validate_card(self, card: CardConfig) -> CardConfig:
        """Strict validation for user-submitted card settings. Raises ``ValueError``."""
        theme = self.themes.get(card.theme)
        if theme is None:
            raise ValueError(f"unknown theme {card.theme!r}")
        if card.layout not in LAYOUTS:
            raise ValueError(f"unknown layout {card.layout!r} (allowed: {', '.join(LAYOUTS)})")
        if card.layout not in theme.layouts:
            raise ValueError(f"theme {theme.id!r} does not support layout {card.layout!r}")
        unknown = [w for w in card.widgets if w not in WIDGET_IDS]
        if unknown:
            raise ValueError(f"unknown widgets: {', '.join(str(u)[:32] for u in unknown[:5])}")
        widgets = list(dict.fromkeys(card.widgets))
        try:
            tokens = theme.validate_overrides(card.tokens)
        except ThemeError as exc:
            raise ValueError(str(exc)) from exc
        transparent = card.transparent and theme.supports_transparent
        return card.model_copy(update={"widgets": widgets, "tokens": tokens, "transparent": transparent})

    # ------------------------------------------------------------------ options
    def options(
        self,
        card: CardConfig | None = None,
        *,
        theme: str | None = None,
        layout: str | None = None,
        transparent: str | bool | None = None,
        animate: str | bool | None = None,
        widgets: str | None = None,
        t: Translator = ENGLISH,
    ) -> CardOptions:
        """Lenient resolution of stored settings + query overrides (invalid values fall back)."""
        card = card or CardConfig()
        base_theme = self.themes.get(card.theme) or self.themes.default
        chosen = self.themes.get(theme) if theme else None
        th = chosen or base_theme
        overrides: dict[str, str] = {}
        if th.id == card.theme:
            for key, value in card.tokens.items():
                try:
                    overrides.update(th.validate_overrides({key: value}))
                except ThemeError:
                    continue
        tokens = th.resolve(overrides)
        lay = layout if layout in LAYOUTS else card.layout if card.layout in LAYOUTS else "profile"
        if lay not in th.layouts:
            lay = th.layouts[0]
        wl = [w for w in card.widgets if w in WIDGET_IDS]
        if widgets is not None:
            requested = [w.strip() for w in widgets.split(",") if w.strip() in WIDGET_IDS]
            wl = requested or wl
        tr = _flag(transparent) if isinstance(transparent, str) else transparent
        tr_value = card.transparent if tr is None else tr
        an = _flag(animate) if isinstance(animate, str) else animate
        return CardOptions(
            t=t,
            theme=th,
            tokens=tokens,
            layout=lay,
            widgets=list(dict.fromkeys(wl)),
            transparent=bool(tr_value and th.supports_transparent),
            animate=True if an is None else an,
            adaptive_spotify=card.adaptive_spotify,
        )

    def options_from_query(self, card: CardConfig, query: Any, *, t: Translator = ENGLISH) -> CardOptions:
        opts = self.options(
            card,
            t=t,
            theme=query.get("theme"),
            layout=query.get("layout"),
            transparent=query.get("transparent"),
            animate=query.get("animate"),
            widgets=query.get("widgets"),
        )
        # Only pin explicit viewer overrides. Studio saves must reach already-open embeds.
        if query.get("theme") == opts.theme.id:
            opts.live_query["theme"] = opts.theme.id
        if query.get("layout") == opts.layout:
            opts.live_query["layout"] = opts.layout
        for name in ("transparent", "animate"):
            flag = _flag(query.get(name))
            if flag is not None:
                opts.live_query[name] = "1" if flag else "0"
        if any(w.strip() in WIDGET_IDS for w in query.get("widgets", "").split(",")):
            opts.live_query["widgets"] = ",".join(opts.widgets)
        return opts

    # ------------------------------------------------------------------ context
    def _context(
        self,
        vm: CardVM,
        opts: CardOptions,
        *,
        static: bool,
        resolve: Any = None,
        full: bool = False,
    ) -> dict[str, Any]:
        tokens = dict(opts.tokens)
        variant, mode = tokens["variant"], tokens["mode"]
        if opts.layout == "compact":
            tokens["avatar_size"] = str(min(float(tokens["avatar_size"]), 56.0))
            tokens["width"] = str(max(float(tokens["width"]), 340.0))
            header_mode = "row"
        elif variant == "classic":
            header_mode = "center"
        elif float(tokens["banner_height"]) <= 0:
            header_mode = "row"
        else:
            header_mode = "banner"

        transparent = opts.transparent or tokens["background"] == "transparent"
        backdrop = (
            "album" if (tokens["backdrop"] == "album" or (opts.adaptive_spotify and vm.spotify)) else "none"
        )
        if transparent:
            backdrop = "none"
        themed = bool(
            opts.theme.profile_colors and vm.theme_colors and not transparent and backdrop == "none"
        )

        img = resolve or (lambda url: url)
        style = css_declarations(tokens)
        if themed and vm.theme_colors:
            style += f";--sc-profile-primary:{vm.theme_colors[0]};--sc-profile-secondary:{vm.theme_colors[1]}"
        banner_color = vm.banner_color or (vm.theme_colors[0] if themed and vm.theme_colors else None)

        name_style, name_gradient = "", False
        if len(vm.name_colors) == 1:
            name_style = f"color:{vm.name_colors[0]}"
        elif len(vm.name_colors) > 1:
            name_style = f"background-image:linear-gradient(90deg,{','.join(vm.name_colors)})"
            name_gradient = True

        widgets = opts.widgets
        has_header = "header" in widgets
        width = float(tokens["width"])
        pad = 12.0 if opts.layout == "compact" else 16.0
        inline_badges = header_mode == "banner" and widgets[:2] == ["header", "badges"]
        # Static images are inlined. Bound the combined size, including repeated layers.
        remaining = 16 * 1024 * 1024

        def artwork(url: str | None) -> str | None:
            nonlocal remaining
            src = img(url) if url else None
            if not src or len(src) > remaining:
                return None
            remaining -= len(src)
            return src

        frame_layers, effects, still = [], [], None
        if has_header:
            frame_layers = [(layer, src) for layer, url in vm.art.pieces if (src := artwork(url))]
            if opts.animate:
                effects = [(src, css) for url, css in vm.art.effects if (src := artwork(url))]
            still = artwork(vm.art.reduced_motion if effects and vm.art.reduced_motion else vm.art.still)
            if not effects and not still and vm.art.effects:
                still = artwork(vm.art.effects[0][0])

        avatar_sources: list[tuple[str, str]]
        if static:
            src = img(
                discord_sized(
                    vm.avatar.pick(opts.animate), 160, webp=not vm.avatar.animated or not opts.animate
                )
            )
            avatar_sources = [(src, "")] if src else []
        elif opts.animate and vm.avatar.animated:
            avatar_sources = [(vm.avatar.url, "sc-anim"), (vm.avatar.static_url, "sc-still")]
        else:
            avatar_sources = [(vm.avatar.static_url, "")]
        deco_sources: list[tuple[str, str]] = []
        if vm.decoration and static:
            deco = img(vm.decoration.pick(opts.animate))
            deco_sources = [(deco, "")] if deco else []
        elif vm.decoration and opts.animate and vm.decoration.animated:
            deco_sources = [(vm.decoration.url, "sc-anim"), (vm.decoration.static_url, "sc-still")]
        elif vm.decoration:
            deco_sources = [(vm.decoration.static_url, "")]
        shape = tokens["avatar_shape"]
        parts = {
            "avatar": components.avatar_svg(
                avatar_sources,
                shape=shape,
                mobile=vm.status_mobile,
                label=opts.t("card.avatar", name=vm.display_name),
            ),
            "status": components.status_layer(vm.status, mobile=vm.status_mobile, label=vm.status_label),
            "decoration": components.decoration_svg(deco_sources, mobile=vm.status_mobile),
        }

        o = {
            "theme_id": opts.theme.id,
            "layout": opts.layout,
            "variant": variant,
            "mode": mode,
            "avatar_shape": shape,
            "shadow": tokens["shadow"],
            "backdrop": backdrop,
            "backdrop_src": img(self._backdrop_url(vm, static)) if backdrop == "album" else None,
            "themed": themed,
            "transparent": transparent,
            "style": style,
            "banner_color": banner_color,
            "name_style": name_style,
            "name_gradient": name_gradient,
            "static": static,
            "full": full and not static,
            "animate": opts.animate,
            "header_mode": header_mode,
            "has_header": has_header,
            "sections": [w for w in widgets if w != "header"],
            "inline_platforms": has_header and "platforms" in widgets,
            "bubble": has_header and header_mode == "banner" and "custom_status" in widgets,
            "inline_custom_status": has_header and header_mode != "banner" and "custom_status" in widgets,
            "cs_elsewhere": has_header,
            "status_word": opts.layout == "compact" and not ("custom_status" in widgets and vm.custom_status),
            "bio_clamp": None if full else (3 if opts.layout == "compact" else 6),
            "max_activities": 4 if full else (1 if opts.layout == "compact" else 2),
            "max_badges": BADGE_LIMIT,
            "inline_badges": inline_badges,
            "frame": vm.art.box(width) if frame_layers else None,
            "frame_layers": frame_layers,
            "effects": effects,
            "still": still,
            "buttons": True,
            "show_status": True,
            "decoration": True,
            "banner": True,
            "server_tag": True,
            "tokens": tokens,
            "width": width,
            "pad": pad,
        }
        return {
            "t": opts.t,
            "vm": vm,
            "o": o,
            "img": img,
            "parts": parts,
            "md": lambda text: markdown.render(text, img),
        }

    @staticmethod
    def _backdrop_url(vm: CardVM, static: bool) -> str | None:
        url = vm.backdrop_url()
        if static:
            url = spotify_sized(discord_sized(url, 160, webp=True))
        return url

    # ------------------------------------------------------------------ fragments
    def _fragment(self, ctx: dict[str, Any]) -> Markup:
        name = "widget_fragment.html.j2" if "widget_name" in ctx else "card_fragment.html.j2"
        # The packaged Jinja templates have autoescape enabled, including the .j2 extension.
        return Markup(self.env.get_template(name).render(ctx))  # noqa: S704

    def card_fragment(
        self,
        vm: CardVM,
        opts: CardOptions,
        *,
        static: bool = False,
        resolve: Any = None,
        full: bool = False,
    ) -> Markup:
        ctx = self._context(vm, opts, static=static, resolve=resolve, full=full)
        return self._fragment(ctx)

    def widget_fragment(
        self, vm: CardVM, name: str, opts: CardOptions, *, static: bool = False, resolve: Any = None
    ) -> Markup:
        ctx = self._context(vm, opts, static=static, resolve=resolve)
        ctx["widget_name"] = name
        return self._fragment(ctx)

    # ------------------------------------------------------------------ image inlining
    def _static_urls(self, vm: CardVM, opts: CardOptions, *, widget: bool = False) -> list[str]:
        urls = []
        for url in vm.image_urls(opts.animate):
            if url in (vm.avatar.url, vm.avatar.static_url):
                urls.append(discord_sized(url, 160, webp=not vm.avatar.animated or not opts.animate) or url)
            elif vm.banner and url in (vm.banner.url, vm.banner.static_url):
                urls.append(discord_sized(url, 600, webp=not opts.animate or not vm.banner.animated) or url)
            elif vm.spotify and url == vm.spotify.art_url:
                urls.append(spotify_sized(url) or url)
            else:
                urls.append(url)
        backdrop = self._backdrop_url(vm, True)
        if backdrop:
            urls.append(backdrop)
        if not widget and "header" in opts.widgets:
            urls.extend(vm.art.urls(opts.animate)[:16])
        return list(dict.fromkeys(urls))

    async def inline_images(self, urls: list[str]) -> dict[str, str]:
        async def one(url: str) -> tuple[str, str | None]:
            return url, await self.fetcher.data_uri(url)

        tasks = [asyncio.ensure_future(one(u)) for u in urls]
        if not tasks:
            return {}
        done, pending = await asyncio.wait(tasks, timeout=INLINE_TIMEOUT)
        for task in pending:
            task.cancel()
        result: dict[str, str] = {}
        for task in done:
            if task.cancelled() or task.exception() is not None:
                continue
            url, data = task.result()
            if data:
                result[url] = data
        return result

    def _static_resolver(self, vm: CardVM, opts: CardOptions, images: dict[str, str]) -> Any:
        def resolve(url: str | None) -> str | None:
            if not url:
                return None
            if url in images:
                return images[url]
            if vm.banner and url in (vm.banner.url, vm.banner.static_url):
                return images.get(
                    discord_sized(url, 600, webp=not opts.animate or not vm.banner.animated) or ""
                )
            if vm.spotify and url == vm.spotify.art_url:
                return images.get(spotify_sized(url) or "")
            return None

        return resolve

    # ------------------------------------------------------------------ SVG
    def _svg_document(
        self, fragment: Markup, width: int, height: int, title: str, *, hard_shadow: bool, lang: str
    ) -> str:
        pad_cls = " sc-pad-hard" if hard_shadow else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" lang="{lang}" role="img" aria-label="{escape(title)}">'
            f"<title>{escape(title)}</title>"
            f'<foreignObject x="0" y="0" width="{width}" height="{height}">'
            f'<div xmlns="http://www.w3.org/1999/xhtml" class="sc-root sc-static sc-fill{pad_cls}" '
            f'style="width:{width}px;height:{height}px">'
            f"<style>{self.card_css}</style>{fragment}</div></foreignObject></svg>"
        )

    async def card_svg(self, snapshot: UserSnapshot, opts: CardOptions, *, now_ms: int | None = None) -> str:
        vm = build_view(snapshot, now_ms=now_ms, t=opts.t)
        images = await self.inline_images(self._static_urls(vm, opts))
        resolve = self._static_resolver(vm, opts, images)
        ctx = self._context(vm, opts, static=True, resolve=resolve)
        fragment = self._fragment(ctx)
        width, height = estimate_card_height(vm, ctx["o"])
        hard = ctx["o"]["shadow"] == "hard"
        if hard:
            width, height = width + 6, height + 6
        title = opts.t("card.title", name=vm.display_name, summary=vm.summary())
        return self._svg_document(fragment, width, height, title, hard_shadow=hard, lang=opts.t.lang)

    async def widget_svg(self, snapshot: UserSnapshot, name: str, opts: CardOptions) -> str:
        vm = build_view(snapshot, t=opts.t)
        images = await self.inline_images(self._static_urls(vm, opts, widget=True))
        resolve = self._static_resolver(vm, opts, images)
        ctx = self._context(vm, opts, static=True, resolve=resolve)
        ctx["widget_name"] = name
        fragment = self._fragment(ctx)
        width, height = estimate_widget_size(vm, name, ctx["o"])
        title = f"{vm.display_name} — {opts.t('widget.' + name)}"
        return self._svg_document(fragment, width, height, title, hard_shadow=False, lang=opts.t.lang)

    # ------------------------------------------------------------------ PNG
    @property
    def png_enabled(self) -> bool:
        return self.settings.png_backend != PngBackend.NONE

    def _png_document(self, fragment: Markup, width: int, lang: str, *, extra_css: str = "") -> str:
        extra = f"<style>{extra_css}</style>" if extra_css else ""
        return (
            f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8" />'
            "<style>html,body{margin:0;padding:0;background:transparent}</style>"
            f"<style>{self.card_css}</style>{extra}</head><body>"
            f'<div class="sc-root sc-static" style="display:inline-block;width:{width}px">{fragment}</div>'
            "</body></html>"
        )

    async def png_document(
        self, snapshot: UserSnapshot, opts: CardOptions, *, now_ms: int | None = None
    ) -> tuple[str, int]:
        """The self-contained document every PNG backend rasterises, and its CSS width.

        PNGs are always still frames, so images are collected *and* rendered with ``animate=False``
        (static avatar, banner and decoration URLs); every image is inlined as a ``data:`` URI.
        """
        vm = build_view(snapshot, now_ms=now_ms, t=opts.t)
        static_opts = replace(opts, animate=False)
        images = await self.inline_images(self._static_urls(vm, static_opts))
        resolve = self._static_resolver(vm, static_opts, images)
        ctx = self._context(vm, static_opts, static=True, resolve=resolve)
        fragment = self._fragment(ctx)
        frame = ctx["o"]["frame"]
        width = frame.width if frame else int(ctx["o"]["width"])
        if ctx["o"]["shadow"] == "hard":
            width += 6
        html = self._png_document(fragment, width, opts.t.lang, extra_css=self.png.document_css)
        return html, width

    async def card_png(self, snapshot: UserSnapshot, opts: CardOptions) -> bytes:
        if not self.png_enabled:
            raise PngUnavailable("PNG rendering is disabled on this server")
        html, width = await self.png_document(snapshot, opts)
        return await self.png.render(html, width)

    # ------------------------------------------------------------------ badge
    def badge_svg(
        self,
        snapshot: UserSnapshot,
        *,
        style: str = "flat",
        label: str | None = None,
        show: str | None = None,
        t: Translator = ENGLISH,
    ) -> str:
        vm = build_view(snapshot, t=t)
        return render_badge(vm, style=style, label=label, show=parse_show(show))

    # ------------------------------------------------------------------ pages
    def profile_url(self, snapshot: UserSnapshot) -> str:
        base = self.settings.public_url
        return f"{base}/@{snapshot.slug}" if snapshot.slug else f"{base}/u/{snapshot.user_id}"

    def ws_url(self) -> str:
        api = self.settings.effective_api_url
        ws = (
            "wss://" + api[len("https://") :]
            if api.startswith("https://")
            else "ws://" + api.removeprefix("http://")
        )
        return f"{ws}/socket?format=statuscord"

    def links(self, snapshot: UserSnapshot) -> dict[str, str]:
        pub, api, uid = self.settings.public_url, self.settings.effective_api_url, snapshot.user_id
        return {
            "profile": self.profile_url(snapshot),
            "embed": f"{pub}/embed/{uid}",
            "card_svg": f"{pub}/card/{uid}.svg",
            "card_png": f"{pub}/card/{uid}.png",
            "badge_svg": f"{pub}/badge/{uid}.svg",
            "api": f"{api}/v1/users/{uid}",
        }

    def opengraph(self, snapshot: UserSnapshot, *, t: Translator = ENGLISH) -> dict[str, str]:
        vm = build_view(snapshot, t=t)
        handle = f"@{vm.username}" if vm.username else vm.user_id
        title = f"{vm.display_name} ({handle})" if vm.display_name != vm.username else handle
        summary = vm.summary()
        bio = clean(markdown.plain_text(vm.bio), 160)
        description = clean(" — ".join(p for p in (summary, bio) if p), 300)
        url = self.profile_url(snapshot)
        if self.png_enabled:
            image = f"{self.settings.public_url}/card/{snapshot.user_id}.png"
            if t.lang != "en":
                image += f"?lang={t.lang}"
            card = "summary_large_image"
        else:
            image = vm.avatar.static_url
            card = "summary"
        accent = vm.banner_color or (vm.theme_colors[0] if vm.theme_colors else None) or "#5865f2"
        return {
            "og:title": f"{title} · Statuscord",
            "og:description": description,
            "og:type": "profile",
            "og:url": url,
            "og:site_name": "Statuscord",
            "og:image": image,
            "og:image:alt": t("profile.alt", name=vm.display_name),
            "profile:username": vm.username,
            "twitter:card": card,
            "twitter:title": f"{title} · Statuscord",
            "twitter:description": description,
            "twitter:image": image,
            "theme-color": accent,
        }

    def _live(self, fragment_path: str, opts: CardOptions, **extra: str) -> dict[str, str]:
        query = urlencode({"fragment": "1", "lang": opts.t.lang, **extra, **opts.live_query})
        return {"ws_url": self.ws_url(), "fragment_url": f"{fragment_path}?{query}"}

    def profile_page(self, snapshot: UserSnapshot, opts: CardOptions, *, head_tags: Markup) -> str:
        vm = build_view(snapshot, t=opts.t)
        fragment = self.card_fragment(vm, opts, full=True)
        og = self.opengraph(snapshot, t=opts.t)
        links = self.links(snapshot)
        if opts.t.lang != "en":
            for key in ("embed", "card_svg", "card_png", "badge_svg"):
                links[key] += f"?lang={opts.t.lang}"
        return self.env.get_template("profile.html.j2").render(
            t=opts.t,
            vm=vm,
            og=og,
            card_html=fragment,
            links=links,
            png_enabled=self.png_enabled,
            overrides=opts.live_query,
            page_accent=og["theme-color"],
            head_tags=head_tags,
            live=self._live(f"/embed/{vm.user_id}", opts, full="1"),
        )

    def embed_page(self, snapshot: UserSnapshot, opts: CardOptions, *, full: bool = False) -> str:
        vm = build_view(snapshot, t=opts.t)
        fragment = self.card_fragment(vm, opts, full=full)
        return self.env.get_template("embed.html.j2").render(
            t=opts.t,
            vm=vm,
            card_html=fragment,
            transparent=opts.transparent,
            animate=opts.animate,
            live=self._live(f"/embed/{vm.user_id}", opts, full="1" if full else "0"),
        )

    def embed_fragment(self, snapshot: UserSnapshot, opts: CardOptions, *, full: bool = False) -> str:
        return str(self.card_fragment(build_view(snapshot, t=opts.t), opts, full=full))

    def widget_page(self, snapshot: UserSnapshot, name: str, opts: CardOptions) -> str:
        vm = build_view(snapshot, t=opts.t)
        fragment = self.widget_fragment(vm, name, opts)
        return self.env.get_template("widget_page.html.j2").render(
            t=opts.t,
            vm=vm,
            card_html=fragment,
            widget_name=name,
            animate=opts.animate,
            live=self._live(f"/widget/{vm.user_id}/{name}.html", opts),
        )

    def widget_html_fragment(self, snapshot: UserSnapshot, name: str, opts: CardOptions) -> str:
        return str(self.widget_fragment(build_view(snapshot, t=opts.t), name, opts))

    def landing_page(self, *, t: Translator = ENGLISH) -> str:
        return self.env.get_template("landing.html.j2").render(t=t, public_url=self.settings.public_url)

    def legal_page(self, *, t: Translator = ENGLISH) -> str:
        return self.env.get_template("legal.html.j2").render(t=t)

    def privacy_page(self, *, t: Translator = ENGLISH) -> str:
        return self.env.get_template("privacy.html.j2").render(t=t)

    def not_found_page(self, *, embed: bool = False, t: Translator = ENGLISH) -> str:
        return self.env.get_template("notfound.html.j2").render(embed=embed, t=t)

    def preview_html(self, snapshot: UserSnapshot, opts: CardOptions) -> str:
        vm = build_view(snapshot, t=opts.t)
        fragment = self.card_fragment(vm, opts)
        return self.env.get_template("preview.html.j2").render(
            t=opts.t, css=self.card_css, card_html=fragment
        )

    # ------------------------------------------------------------------ security headers
    def csp(self, *, frame_ancestors: str = "'none'", sandbox: bool = False) -> str:
        hosts = list(IMG_HOSTS)
        for host in sorted(self.settings.allowed_asset_hosts):
            origin = f"https://{host}"
            if origin not in hosts:
                hosts.append(origin)
        connect = ["'self'"]
        for base in {self.settings.effective_api_url, self.settings.public_url}:
            parts = urlsplit(base)
            if parts.scheme in ("http", "https") and parts.netloc:
                ws = "wss" if parts.scheme == "https" else "ws"
                for origin in (f"{parts.scheme}://{parts.netloc}", f"{ws}://{parts.netloc}"):
                    if origin not in connect:
                        connect.append(origin)
        directives = [
            "default-src 'none'",
            f"img-src 'self' data: {' '.join(hosts)}",
            "style-src 'self' 'unsafe-inline'",
            "script-src 'self'",
            f"connect-src {' '.join(connect)}",
            "base-uri 'none'",
            "form-action 'self'",
            f"frame-ancestors {frame_ancestors}",
        ]
        if sandbox:
            directives.insert(0, "sandbox")
        return "; ".join(directives)

    # ------------------------------------------------------------------ cache & lifecycle
    def cache_key(self, kind: str, snapshot: UserSnapshot, opts: CardOptions | None, extra: str = "") -> str:
        return f"{kind}:{snapshot.user_id}:{snapshot_hash(snapshot)}:{opts.key() if opts else '-'}:{extra}"

    async def close(self) -> None:
        await self.png.close()
        await self.fetcher.close()
        self.cache.clear()


__all__ = [
    "ATTRIBUTE_TOKENS",
    "TOKEN_SCHEMA",
    "CardOptions",
    "PngUnavailable",
    "RenderEngine",
    "STANDALONE_WIDGETS",
    "WIDGETS",
]
