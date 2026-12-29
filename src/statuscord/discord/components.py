"""Discord Components V2 renderer: bot messages and website *Component Embeds*.

Shared block builders serve two targets (docs/research/discord-component-embed.md):

* **Component Embed** (link preview for statuscord.com profile pages, official since 2026-10-05):
  ``{"component": <Container>}`` placed in the page as
  ``<script id="discord:component-embed" type="application/vnd.discord.component-embed+json">``.
  Display-only; ≤ 3,000 bytes (as written into the page); ≤ 40 components incl. the Container;
  exactly one top-level Container; link buttons and link menu items only, with whitelisted keys; media
  items carry only ``url``; no ``id`` fields (invalid ids make the embed disappear). Discord caches
  previews ~30 min.
* **Bot message** (slash command replies): ``{"flags": IS_COMPONENTS_V2, "components": [...]}``;
  ≤ 40 components, ≤ 4,000 Text Display characters. Long bios and later activities start collapsed.

The owner can opt in to an Overflow Menu for connected accounts and extra links on both.

Per-platform indicators use Statuscord Application Emojis
(``desktop_online`` …) from the emoji registry, falling back to Unicode.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

from ..assets.brands import DISCORD_EMOJI_NAME
from ..assets.emoji import badge_emoji_name, guild_tag_emoji_name, platform_emoji_name
from ..models.customization import EmbedLayout, safe_link, unicode_emoji
from ..models.presence import PLATFORM_ORDER, Activity, ActivityType, Presence, Status
from ..models.profile import Badge
from ..models.snapshot import UserSnapshot
from ..render.markdown import MARKDOWN_LINK
from ..render.text import clean, wrap_lines
from .connections import connection_emoji_name, connection_label, connection_url

IS_COMPONENTS_V2 = 1 << 15
EPHEMERAL = 1 << 6

ACTION_ROW, BUTTON, SECTION, TEXT_DISPLAY, THUMBNAIL, MEDIA_GALLERY, SEPARATOR, CONTAINER = (
    1,
    2,
    9,
    10,
    11,
    12,
    14,
    17,
)
COLLAPSIBLE, OVERFLOW_MENU, MENU_ITEM = 24, 25, 26
BUTTON_LINK = 5
MENU_ITEM_LINK = 3

MAX_COMPONENTS = 40
MAX_TEXT_TOTAL = 4000
MAX_ROW = 5  # buttons and Overflow Menus combined
MAX_MENU_ITEMS = 8  # over all groups of one menu
MAX_COLLAPSIBLE_ITEMS = 10
LONG_BIO_LINES = 5  # longer bios start collapsed in bot messages
# Allowed in a Container and in a Collapsible item.
CONTENT_TYPES = {SECTION, TEXT_DISPLAY, ACTION_ROW, MEDIA_GALLERY, SEPARATOR}
EMBED_MAX_BYTES = 3000
EMBED_ALLOWED_TYPES = frozenset(
    {
        ACTION_ROW,
        BUTTON,
        SECTION,
        TEXT_DISPLAY,
        THUMBNAIL,
        MEDIA_GALLERY,
        SEPARATOR,
        CONTAINER,
        COLLAPSIBLE,
        OVERFLOW_MENU,
        MENU_ITEM,
    }
)
EMBED_BUTTON_KEYS = frozenset({"id", "type", "url", "style", "label", "emoji", "disabled"})
EMBED_MENU_ITEM_KEYS = EMBED_BUTTON_KEYS | {"description"}
_CUSTOM_EMOJI_ID = re.compile(r"^[0-9]{17,20}$")
_CUSTOM_EMOJI_NAME = re.compile(r"^[A-Za-z0-9_]{2,32}$")
EMBED_MEDIA_EXTENSIONS = (".png", ".gif", ".jpg", ".jpeg", ".webp", ".avif")
# Statuscord's ``brand_discord`` Application Emoji, used on the built-in Discord profile button when the
# registry has no ``brand_discord`` entry (a self-hosted application can register its own).
DISCORD_PROFILE_EMOJI_ID = "1582700814500102294"

STATUS_LABELS = {
    Status.ONLINE: "Online",
    Status.IDLE: "Idle",
    Status.DND: "Do Not Disturb",
    Status.OFFLINE: "Offline",
}
STATUS_FALLBACK = {Status.ONLINE: "🟢", Status.IDLE: "🌙", Status.DND: "⛔", Status.OFFLINE: "⚫"}
PLATFORM_LABELS = {"desktop": "Desktop", "mobile": "Mobile", "web": "Web", "embedded": "Console", "vr": "VR"}
ACTIVITY_VERBS = {
    ActivityType.PLAYING: "Playing",
    ActivityType.STREAMING: "Streaming",
    ActivityType.LISTENING: "Listening to",
    ActivityType.WATCHING: "Watching",
    ActivityType.COMPETING: "Competing in",
}

_MD_SPECIAL = re.compile(r"([\\*_~`|>\[\]()#<@:-])")


class EmojiSource(Protocol):
    def markdown(self, name: str, fallback: str = "") -> str: ...


@dataclass(frozen=True, slots=True)
class BuildOptions:
    custom_status_len: int = 128
    alt_text: bool = True
    app_emoji: bool = True
    detail_len: int = 128
    max_connections: int = 10
    connection_labels: bool = True  # False: icon-only buttons for accounts with a brand emoji
    collapse: bool = False  # True: long bios and every activity after the first go into Collapsibles


# --------------------------------------------------------------------------- text helpers


def escape_md(text: str | None, limit: int = 200) -> str:
    """Escape Discord markdown, mentions, timestamps and masked links in untrusted text."""
    if not text:
        return ""
    text = clean(text, limit)
    text = _MD_SPECIAL.sub(r"\\\1", text)
    return text.replace("@", "@\u200b")


def _ts(ms: int | None, style: str = "R") -> str | None:
    return f"<t:{int(ms // 1000)}:{style}>" if ms else None


def _text(content: str) -> dict[str, Any]:
    return {"type": TEXT_DISPLAY, "content": content}


def _thumbnail(url: str | None, description: str | None, opts: BuildOptions) -> dict[str, Any] | None:
    if not url or not _valid_image(url):
        return None
    thumb: dict[str, Any] = {"type": THUMBNAIL, "media": {"url": url}}
    if description and opts.alt_text:
        thumb["description"] = description[:256]
    return thumb


def _section(lines: list[str], accessory: dict[str, Any] | None) -> dict[str, Any]:
    content = "\n".join(line for line in lines if line)
    if accessory is None:
        return _text(content)
    return {"type": SECTION, "components": [_text(content)], "accessory": accessory}


def _collapsible(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": COLLAPSIBLE, "items": items}


def _emoji(emojis: EmojiSource | None, opts: BuildOptions, name: str, fallback: str) -> str:
    if emojis is None or not opts.app_emoji:
        return fallback
    return emojis.markdown(name, fallback)


def _partial_emoji(emoji: dict[str, Any]) -> dict[str, Any]:
    """Omit the default ``animated: false``: 17 bytes per button, and discord.py never sends it."""
    return {k: v for k, v in emoji.items() if k != "animated" or v}


def _activity_type(value: int) -> ActivityType:
    try:
        return ActivityType(value)
    except ValueError:
        return ActivityType.PLAYING


# --------------------------------------------------------------------------- container builder


@dataclass(frozen=True, slots=True)
class ActivityCard:
    """One activity, shown in full or as a Collapsible item (whose texts are plain, not markdown)."""

    title: str
    summary: str
    lines: list[str]
    thumbnail: dict[str, Any] | None

    def block(self, *, image: bool = True) -> dict[str, Any]:
        return _section([f"**{escape_md(self.title)}**", *self.lines], self.thumbnail if image else None)

    def item(self, *, image: bool = True) -> dict[str, Any]:
        # The label already names the activity; repeat it only when there is nothing else to reveal.
        lines = [line for line in self.lines if line] or [f"**{escape_md(self.title)}**"]
        item: dict[str, Any] = {"label": clean(self.title, 100)}
        if summary := clean(self.summary, 100):
            item["description"] = summary
        item["components"] = [_section(lines, self.thumbnail if image else None)]
        return item


def _activity_blocks(cards: list[ActivityCard], opts: BuildOptions, *, image: bool) -> list[dict[str, Any]]:
    if not opts.collapse or len(cards) < 2:
        return [card.block(image=image) for card in cards]
    return [cards[0].block(image=image), _collapsible([card.item(image=image) for card in cards[1:]])]


def _activity_card(activity: Activity, opts: BuildOptions) -> ActivityCard:
    verb = ACTIVITY_VERBS.get(_activity_type(activity.type), "Playing")
    lines = []
    if activity.details:
        lines.append(escape_md(activity.details, opts.detail_len))
    if activity.state:
        party = ""
        if activity.party and activity.party.current and activity.party.max:
            party = f" ({activity.party.current} of {activity.party.max})"
        lines.append(escape_md(activity.state, opts.detail_len) + party)
    ts = activity.timestamps
    if ts and ts.end:
        lines.append(f"-# ends {_ts(ts.end)}")
    elif ts and ts.start:
        lines.append(f"-# for {_ts(ts.start)}".replace("for <t:", "since <t:"))
    image = activity.large_image or activity.small_image
    url = (image.url if image else None) or activity.application_icon_url
    return ActivityCard(
        title=f"{verb} {clean(activity.name, 100)}",
        summary=activity.details or activity.state or "",
        lines=lines,
        thumbnail=_thumbnail(url, image.text if image else None, opts),
    )


def _valid_image(url: object) -> bool:
    if not isinstance(url, str) or len(url) > 2048:
        return False
    try:
        safe_link(url)
        path = urlsplit(url).path
        # Spotify's HTTPS album art endpoint is extensionless.
        return path.lower().endswith(EMBED_MEDIA_EXTENSIONS) or (
            urlsplit(url).hostname == "i.scdn.co" and bool(re.fullmatch(r"/image/[a-fA-F0-9]+", path))
        )
    except ValueError:
        return False


def _identity(snapshot: UserSnapshot, emojis: EmojiSource | None, opts: BuildOptions) -> list[str]:
    profile = snapshot.profile
    sub = f"@{escape_md(profile.username, 40)}"
    if profile.pronouns:
        sub += f" · {escape_md(profile.pronouns, 40)}"
    guild = profile.primary_guild
    if guild and guild.enabled and guild.tag:
        name = guild_tag_emoji_name(guild.guild_id, guild.badge)
        icon = _emoji(emojis, opts, name, "") if name else ""
        sub += " · " + (icon + " " if icon else "") + escape_md(guild.tag, 8)
    return [f"## {escape_md(profile.display_name, 64)}", f"-# {sub}"]


def _platforms(presence: Presence, emojis: EmojiSource | None, opts: BuildOptions) -> str:
    platforms = [p for p in PLATFORM_ORDER if p in presence.platforms]
    platforms += sorted(p for p in presence.platforms if p not in PLATFORM_ORDER)
    if not platforms:
        status = presence.status
        icon = _emoji(emojis, opts, f"status_{status.value}", STATUS_FALLBACK[status])
        return f"{icon} **{STATUS_LABELS[status]}**"
    parts = []
    for platform in platforms:
        status = presence.platforms[platform]
        label = PLATFORM_LABELS.get(platform, escape_md(platform.title(), 16))
        fallback = f"{STATUS_FALLBACK[status]} {label}"
        parts.append(_emoji(emojis, opts, platform_emoji_name(platform, status.value), fallback))
    return " ".join(parts)


def _custom_status(presence: Presence, opts: BuildOptions) -> str:
    cs = presence.custom_status
    if cs and (cs.text or cs.emoji) and opts.custom_status_len > 0:
        emoji_txt = ""
        if cs.emoji and cs.emoji.id:
            # Arbitrary guild emoji are not guaranteed to render; show their name instead.
            emoji_txt = f":{escape_md(cs.emoji.name or 'emoji', 32)}: "
        elif cs.emoji and cs.emoji.name:
            emoji_txt = escape_md(cs.emoji.name, 16) + " "
        return f"> {emoji_txt}{escape_md(cs.text, opts.custom_status_len)}".rstrip()

    return ""


def _badge_icon(badge: Badge, emojis: EmojiSource | None) -> str:
    if emojis is None:
        return ""
    lookup = getattr(emojis, "badge", None)
    if lookup:
        return lookup(badge.id, badge.icon_hash, badge.tier)
    # Minimal markdown-only providers can't disambiguate artwork or tiers.
    return "" if badge.icon_hash or badge.tier else emojis.markdown(badge_emoji_name(badge.id))


def _spotify_card(presence: Presence, opts: BuildOptions) -> ActivityCard | None:
    if presence.spotify:
        sp = presence.spotify
        song = escape_md(sp.song, 100)
        lines = [
            f"[{song}]({sp.track_url})"
            if sp.track_url
            and song
            and re.fullmatch(r"https://open\.spotify\.com/track/[A-Za-z0-9]+", sp.track_url)
            else song,
        ]
        if sp.artist:
            lines.append(f"by {escape_md(sp.artist, 100)}")
        if sp.album and opts.alt_text:
            lines.append(f"-# on {escape_md(sp.album, 80)}")
        if sp.timestamps and sp.timestamps.end:
            lines.append(f"-# ends {_ts(sp.timestamps.end)}")
        return ActivityCard(
            title="Listening to Spotify",
            summary=" · ".join(part for part in (sp.song, sp.artist) if part),
            lines=lines,
            thumbnail=_thumbnail(sp.album_art_url, sp.album, opts),
        )
    return None


def _connection_parts(
    accounts: list[Any], emojis: EmojiSource | None, opts: BuildOptions
) -> tuple[str | None, list[dict[str, Any]]]:
    """``(text line, link buttons)`` for connected accounts.

    Accounts with a derivable public profile URL become link buttons with their ``brand_<type>``
    Application Emoji (icon-only when ``opts.connection_labels`` is off and the emoji exists); the
    rest are listed on one small text line (emoji + name).
    """
    buttons: list[dict[str, Any]] = []
    plain: list[str] = []
    seen: set[str] = set()
    getter = getattr(emojis, "component_emoji", None) if emojis is not None and opts.app_emoji else None
    for account in accounts:
        kind, name = str(account.type), str(account.name)
        emoji_name = connection_emoji_name(kind)
        url = connection_url(kind, name, getattr(account, "id", None))
        if url:
            if url in seen or len(buttons) >= opts.max_connections:
                continue
            seen.add(url)
            emoji = getter(emoji_name) if getter else None
            button: dict[str, Any] = {"type": BUTTON, "style": BUTTON_LINK, "url": url}
            if emoji:
                button["emoji"] = _partial_emoji(emoji)
                if opts.connection_labels:
                    button["label"] = clean(name, 64)
            else:  # without its brand emoji the service must be named
                button["label"] = clean(f"{connection_label(kind)}: {name}", 80)
            buttons.append(button)
        elif len(plain) < opts.max_connections:
            icon = _emoji(emojis, opts, emoji_name, "")
            plain.append(
                f"{icon} {escape_md(name, 64)}"
                if icon
                else f"{escape_md(connection_label(kind), 40)}: {escape_md(name, 64)}"
            )
    return ("-# " + " · ".join(plain) if plain else None), buttons


def _discord_emoji(emojis: EmojiSource | None) -> dict[str, Any]:
    getter = getattr(emojis, "component_emoji", None) if emojis is not None else None
    registered = getter(DISCORD_EMOJI_NAME) if getter else None
    return _partial_emoji(registered or {"id": DISCORD_PROFILE_EMOJI_ID, "name": DISCORD_EMOJI_NAME})


def _button_rows(buttons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"type": ACTION_ROW, "components": buttons[i : i + MAX_ROW]} for i in range(0, len(buttons), MAX_ROW)
    ]


def _menu_items(buttons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Labelled link buttons as menu items, which take the same keys."""
    return [{**button, "type": MENU_ITEM, "style": MENU_ITEM_LINK} for button in buttons]


def _menu(*groups: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": OVERFLOW_MENU, "groups": [{"components": items} for items in groups if items]}


def _menu_row(
    links: list[dict[str, Any]], buttons: list[dict[str, Any]], items: list[dict[str, Any]]
) -> dict[str, Any]:
    """One row of link buttons, ending in a menu with the accounts and the links that don't fit.

    ``buttons`` and ``items`` are the same accounts in both forms. Accounts that a full menu can't take
    stay buttons while the row has room. The Discord button has no label, but as the first link it never
    goes into the menu.
    """
    if len(buttons) < 2 and len(links) + len(buttons) <= MAX_ROW:  # a one-item menu only adds a click
        return {"type": ACTION_ROW, "components": [*links, *buttons]}
    shown, rest = links[: MAX_ROW - 1], links[MAX_ROW - 1 :]
    direct = min(max(0, len(items) - MAX_MENU_ITEMS), MAX_ROW - 1 - len(shown))
    menu = _menu(_menu_items(rest), items[direct:])
    return {"type": ACTION_ROW, "components": [*shown, *buttons[:direct], menu]}


def build_presence_components(
    snapshot: UserSnapshot,
    *,
    profile_url: str,
    emojis: EmojiSource | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Use the same visible modules and ordering as link previews, without the crawler byte cap.

    With no cap to keep the card short, long bios and later activities start out collapsed. Link previews
    never do that: a Collapsible costs bytes there and could push another module out.
    """
    payload = _pack(snapshot, emojis, app_emoji=True, max_bytes=None, collapse=True)
    return [payload["component"]] if payload else [_text(f"<{profile_url}>")]


def message_payload(components: list[dict[str, Any]], *, ephemeral: bool = False) -> dict[str, Any]:
    flags = IS_COMPONENTS_V2 | (EPHEMERAL if ephemeral else 0)
    return {"flags": flags, "components": components, "allowed_mentions": {"parse": []}}


# --------------------------------------------------------------------------- component embeds


def encode_inline(payload: dict[str, Any]) -> str:
    """Serialize for ``<script type="...component-embed+json">``: compact UTF-8 JSON in which only
    ``</`` and ``<!--`` are escaped (so user text cannot close the script element)."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<!--", "\\u003c!--").replace("</", "<\\/")


def activity_options(presence: Presence) -> list[tuple[str, str, Activity | None]]:
    """Stable per-app selectors; names are hashed when there is no application ID."""
    items: list[tuple[str, str, Activity | None]] = []
    if presence.spotify:
        items.append(("spotify", "Spotify", None))
    for a in presence.rich_activities():
        key = (
            "app:" + a.application_id
            if a.application_id
            and a.application_id.isascii()
            and a.application_id.isdigit()
            and len(a.application_id) <= 21
            else ("name:" + hashlib.sha256(f"{a.type}:{a.name}".encode()).hexdigest()[:24])
        )
        items.append((key, a.name, a))
    return items


def _markdown(text: str) -> str:
    """Preserve original lines, emphasis, spoilers, code and quotes, never mentions or custom tags."""

    def neutralize(value: str) -> str:
        value = re.sub(r"([\[\]\\])", r"\\\1", value).replace("<", "<\u200b")
        return re.sub(r"@(?=everyone|here|[!&]?\d)", "@\u200b", value, flags=re.IGNORECASE)

    text = clean(text, 1000, multiline=True)
    parts = []
    offset = 0
    # Validate destinations before neutralising tags so a link to e.g. /@name stays intact.
    for match in MARKDOWN_LINK.finditer(text):
        parts.append(neutralize(text[offset : match.start()]))
        label = neutralize(match["label"] or "")
        try:
            url = safe_link(match["target"] or match["autolink"])
        except ValueError:
            parts.append(label)
        else:
            parts.append(f"[{label}]({url})" if label else f"<{url}>")
        offset = match.end()
    parts.append(neutralize(text[offset:]))
    return "".join(parts)


def _embed_modules(
    snapshot: UserSnapshot,
    emojis: EmojiSource | None,
    opts: BuildOptions,
) -> dict[str, list[list[dict[str, Any]]]]:
    """Per-module alternatives, from preferred to smallest. Never read an unfiltered record."""
    layout = snapshot.embed_layout
    p, presence = snapshot.profile, snapshot.presence
    result: dict[str, list[list[dict[str, Any]]]] = {}
    if p.banner and _valid_image(p.banner.url):
        result["banner"] = [[{"type": MEDIA_GALLERY, "items": [{"media": {"url": p.banner.url}}]}]]

    lines = _identity(snapshot, emojis, opts)
    avatar = _thumbnail(p.avatar.static_url or p.avatar.url, None, opts) if layout.avatar else None
    result["identity"] = [[_section(lines, avatar)], [_section(lines, None)], [_text(lines[1])]]
    if snapshot.presence_known or presence.platforms:
        result["platforms"] = [[_text(_platforms(presence, emojis, opts))]]

    if opts.app_emoji and layout.max_badges:
        by_id = {item.id: item for item in p.badges}
        selected = p.badges if layout.badges is None else [by_id[k] for k in layout.badges if k in by_id]
        icons = [icon for badge in selected if (icon := _badge_icon(badge, emojis))]
        if icons:
            # Unregistered icons don't displace available ones, but once the row
            # fills, count overflow against the profile, not the emoji inventory.
            total = len(selected) if len(icons) >= layout.max_badges else len(icons)
            result["badges"] = [
                [_text(" ".join(icons[:n]) + (f" +{total - n}" if total > n else ""))]
                for n in range(min(layout.max_badges, len(icons)), 0, -1)
            ]

    if p.bio:
        # Don't truncate mid-spoiler or mid-link, which can expose text or change the destination.
        bio = _markdown(p.bio)
        if bio.strip():
            block = _text(bio)
            if opts.collapse and wrap_lines(bio, 16, 480) > LONG_BIO_LINES:
                # No description: a plain-text excerpt could give away a spoiler.
                block = _collapsible([{"label": "About me", "components": [block]}])
            result["bio"] = [[block]]
            if not any(token in bio for token in ("||", "https://", "```")):
                result["bio"].extend(
                    [_text(clean(bio, n, multiline=True))] for n in (120, 40) if len(bio) > n
                )
    if custom := _custom_status(presence, opts):
        result["custom_status"] = [
            [_text(custom)],
            [_text(_custom_status(presence, replace(opts, custom_status_len=40)))],
        ]

    activities = activity_options(presence)
    if layout.activities is not None:
        activities = [a for key in layout.activities for a in activities if a[0] == key]
    cards = []
    for _, _, activity in activities[: layout.max_activities]:
        card = _spotify_card(presence, opts) if activity is None else _activity_card(activity, opts)
        if card:
            cards.append(card)
    if cards:
        result["activities"] = [
            _activity_blocks(cards[:stop], opts, image=image)
            for stop in range(len(cards), 0, -1)
            for image in (True, False)
        ]
    if layout.markdown:
        result["markdown"] = [[_text(_markdown(layout.markdown))]]

    discord_button: dict[str, Any] = {
        "type": BUTTON,
        "style": BUTTON_LINK,
        "url": f"https://discord.com/users/{snapshot.user_id}",
    }
    if opts.app_emoji:
        discord_button["emoji"] = _discord_emoji(emojis)
    else:
        discord_button["emoji"] = {"name": "\U0001f517"}
    buttons: list[dict[str, Any]] = [discord_button]
    for link in [*layout.links, *(p.links if layout.profile_links else [])]:
        if len(buttons) >= MAX_ROW and not layout.overflow_menu:
            break
        try:
            safe_link(link.url)
            if link.emoji:
                unicode_emoji(link.emoji)
        except ValueError:
            continue
        if not link.label.strip() or any(b["url"] == link.url for b in buttons):
            continue
        button: dict[str, Any] = {
            "type": BUTTON,
            "style": BUTTON_LINK,
            "label": clean(link.label, 32),
            "url": link.url,
        }
        if link.emoji:
            button["emoji"] = {"name": link.emoji}
        buttons.append(button)
    # With the overflow menu, _arrange() folds these rows and the accounts into a single row.
    result["links"] = [_button_rows(buttons[:n]) for n in range(len(buttons), 0, -1)]

    # Preferred style first, then a smaller one, then fewer accounts, then the text line.
    def accounts(style: BuildOptions) -> tuple[str | None, list[dict[str, Any]]]:
        return _connection_parts(p.connected_accounts, emojis, style)

    line, preferred = accounts(replace(opts, connection_labels=not layout.connection_icons_only))
    _, icon_only = accounts(replace(opts, connection_labels=False))
    head = [_text(line)] if line else []
    if layout.overflow_menu:
        # Every account in both forms; _arrange() picks one. Buttons shrink by dropping the label. Menu items
        # need one, so they drop the emoji and name the service, which buttons only do as a last resort.
        _, labeled = accounts(replace(opts, connection_labels=True))
        _, named = accounts(replace(opts, app_emoji=False))
        options = [
            [*head, *_button_rows(in_row[:n]), _menu(_menu_items(in_menu[:n]))]
            for n in range(len(named), 0, -1)
            for in_row, in_menu in ((preferred, labeled), (icon_only, named), (named, named))
        ]
    else:
        options = [[*head, *_button_rows(preferred)]] if preferred != icon_only else []
        options += [[*head, *_button_rows(icon_only[:n])] for n in range(len(icon_only), 0, -1)]
    if head:
        options.append(head)
    if options:
        result["connections"] = options
    return result


def build_component_embed(
    snapshot: UserSnapshot,
    *,
    profile_url: str,
    emojis: EmojiSource | None = None,
    now: datetime | None = None,
    app_emoji: bool = True,
    max_bytes: int = EMBED_MAX_BYTES,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Pack enabled modules greedily, reserving identity first but preserving display order.

    profile_url and now are retained for existing callers. The default link now opens Discord.
    """
    return _pack(
        snapshot,
        emojis,
        app_emoji=app_emoji,
        max_bytes=min(max_bytes, EMBED_MAX_BYTES),
        diagnostics=diagnostics,
    )


def _arrange(layout: EmbedLayout, admitted: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Admitted blocks in display order. The overflow menu puts links and accounts into one row."""
    if not layout.overflow_menu:
        return [block for name in layout.modules for block in admitted.get(name, ())]
    accounts = admitted.get("connections", [])
    links = [b for row in admitted.get("links", ()) for b in row["components"]]
    buttons = [b for row in accounts if row["type"] == ACTION_ROW for b in row["components"]]
    items = [i for m in accounts if m["type"] == OVERFLOW_MENU for g in m["groups"] for i in g["components"]]
    home = "links" if links else "connections"
    blocks: list[dict[str, Any]] = []
    for name in layout.modules:
        if name not in ("links", "connections"):
            blocks += admitted.get(name, ())
            continue
        blocks += [b for b in admitted.get(name, ()) if b["type"] == TEXT_DISPLAY]  # accounts without a URL
        if name == home and (links or buttons):
            blocks.append(_menu_row(links, buttons, items))
    return blocks


def _pack(
    snapshot: UserSnapshot,
    emojis: EmojiSource | None,
    *,
    app_emoji: bool,
    max_bytes: int | None,
    collapse: bool = False,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    layout = snapshot.embed_layout
    variants = _embed_modules(snapshot, emojis, BuildOptions(app_emoji=app_emoji, collapse=collapse))
    order = layout.modules
    priority = sorted(order, key=lambda key: key != "identity")
    color = layout.accent_color if layout.accent_color is not None else snapshot.profile.accent_color
    admitted: dict[str, list[dict[str, Any]]] = {}
    omitted: list[str] = []
    reduced: list[str] = []
    payload = None
    for key in priority:
        if key not in variants:
            continue
        for index, option in enumerate(variants[key]):
            admitted[key] = option
            blocks = _arrange(layout, admitted)
            root: dict[str, Any] = {"type": CONTAINER, "components": blocks}
            if color is not None:
                root["accent_color"] = color & 0xFFFFFF
            trial = {"component": root}
            if _validate(trial, max_bytes):
                continue
            payload = trial
            if index:
                reduced.append(key)
            break
        else:
            admitted.pop(key)
            omitted.append(key)

    if diagnostics is not None:
        tree = [payload["component"]] if payload else []
        diagnostics.update(
            bytes=len(encode_inline(payload).encode()) if payload else 0,
            components=count_components(tree),
            media=sum(len(c["items"]) for c in _walk(tree) if c["type"] == MEDIA_GALLERY),
            text=text_length(tree),
            reduced=reduced,
            omitted=omitted,
        )
    return payload


def validate_component_embed(payload: dict[str, Any]) -> list[str]:
    """Validate the supported subset of the official link-preview grammar, not message payloads."""
    return _validate(payload, EMBED_MAX_BYTES)


def _validate(payload: dict[str, Any], max_bytes: int | None) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict) or set(payload) != {"component"}:
        return ["root must contain exactly one key: component"]
    root = payload["component"]
    if not isinstance(root, dict) or root.get("type") != CONTAINER:
        return ["root component must be a Container (17)"]
    try:
        if max_bytes is not None and len(encode_inline(payload).encode()) > max_bytes:
            errors.append(f"payload exceeds {max_bytes} bytes")
    except (ValueError, TypeError, RecursionError):
        return ["invalid JSON"]
    gallery_items = count = characters = 0

    def check_media(item: Any, kind: str) -> None:
        media = item.get("media") if isinstance(item, dict) else None
        if not isinstance(media, dict) or set(media) != {"url"} or not _valid_image(media.get("url")):
            errors.append(f"{kind} media must contain only an HTTPS image URL")
        if isinstance(item, dict):
            if set(item) - (
                {"type", "media", "description"} if kind == "thumbnail" else {"media", "description"}
            ):
                errors.append(f"invalid {kind} item keys")
            description = item.get("description", "")
            if not isinstance(description, str) or len(description) > 1024:
                errors.append("invalid media description")

    keys = {
        CONTAINER: {"type", "components", "accent_color"},
        SECTION: {"type", "components", "accessory"},
        THUMBNAIL: {"type", "media", "description"},
        ACTION_ROW: {"type", "components"},
        TEXT_DISPLAY: {"type", "content"},
        BUTTON: EMBED_BUTTON_KEYS,
        MEDIA_GALLERY: {"type", "items"},
        SEPARATOR: {"type", "divider", "spacing"},
        COLLAPSIBLE: {"type", "items"},
        OVERFLOW_MENU: {"type", "groups"},
        MENU_ITEM: EMBED_MENU_ITEM_KEYS,
    }

    def check_plain(entry: dict[str, Any], key: str, limit: int, *, required: bool = False) -> None:
        if key not in entry and not required:
            return
        value = entry.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            errors.append(f"invalid {key} (1-{limit} characters)")

    def visit_groups(groups: Any, limit: int, extra: set[str], allowed: set[int], depth: int) -> int:
        """Collapsible items and menu groups: labelled wrappers that aren't components themselves."""
        if not isinstance(groups, list) or not 1 <= len(groups) <= limit:
            errors.append(f"expected 1-{limit} items or groups")
            return 0
        total = 0
        for group in groups:
            children = group.get("components") if isinstance(group, dict) else None
            if not isinstance(children, list) or not children or set(group) - {"label", "components"} - extra:
                errors.append("invalid item or group")
                continue
            total += len(children)
            for child in children:
                visit(child, allowed, depth + 1)
        return total

    def visit(c: Any, allowed: set[int], depth: int = 0) -> None:
        nonlocal gallery_items, count, characters
        count += 1
        if not isinstance(c, dict) or type(c.get("type")) is not int or depth > 4:
            errors.append("invalid component or nesting depth")
            return
        kind = c["type"]
        if set(c) - keys.get(kind, set()):
            errors.append("unrecognized component keys")
        if "id" in c:
            errors.append("component ids are not emitted (invalid ids break unfurling)")
        if kind == CONTAINER and depth:
            errors.append("containers cannot be nested")
        if kind not in allowed:
            errors.append(f"component type {kind} not allowed here")
            return
        children = c.get("components")
        if kind in (CONTAINER, SECTION, ACTION_ROW):
            if not isinstance(children, list):
                errors.append("components must be a list")
                children = []
            if kind == CONTAINER:
                color = c.get("accent_color", 0)
                if type(color) is not int or not 0 <= color <= 0xFFFFFF:
                    errors.append("invalid accent")
                if not children:
                    errors.append("empty container")
                child_types = {*CONTENT_TYPES, COLLAPSIBLE}
            elif kind == SECTION:
                if not 1 <= len(children) <= 3:
                    errors.append("sections need 1-3 text displays")
                visit(c.get("accessory"), {THUMBNAIL, BUTTON, OVERFLOW_MENU}, depth + 1)
                child_types = {TEXT_DISPLAY}
            else:
                if not 1 <= len(children) <= MAX_ROW:
                    errors.append("action rows hold 1-5 buttons")
                child_types = {BUTTON, OVERFLOW_MENU}
            for child in children:
                visit(child, child_types, depth + 1)
        elif "components" in c or "accessory" in c:
            errors.append("leaf components may not contain children")
        if kind == COLLAPSIBLE:
            items = c.get("items")
            visit_groups(items, MAX_COLLAPSIBLE_ITEMS, {"description", "expanded"}, CONTENT_TYPES, depth)
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict):
                    check_plain(item, "label", 100, required=True)
                    check_plain(item, "description", 100)
                    if not isinstance(item.get("expanded", False), bool):
                        errors.append("invalid expanded flag")
        elif kind == OVERFLOW_MENU:
            groups = c.get("groups")
            if visit_groups(groups, MAX_MENU_ITEMS, set(), {MENU_ITEM}, depth) > MAX_MENU_ITEMS:
                errors.append("menus hold 1-8 items")
            for group in groups if isinstance(groups, list) else []:
                if isinstance(group, dict):
                    check_plain(group, "label", 80)
        elif kind in (BUTTON, MENU_ITEM):
            if kind == MENU_ITEM:
                if c.get("style") != MENU_ITEM_LINK:
                    errors.append("only link menu items (style 3) are allowed")
                check_plain(c, "label", 80, required=True)
                check_plain(c, "description", 100)
            elif c.get("style") != BUTTON_LINK:
                errors.append("only link buttons (style 5) are allowed")
            if set(c) - keys[kind]:
                errors.append("button has disallowed keys")
            label, url = c.get("label", ""), c.get("url")
            if not isinstance(label, str) or len(label) > 80 or not (label.strip() or c.get("emoji")):
                errors.append("invalid button label")
            try:
                if not isinstance(url, str) or len(url) > 512:
                    raise ValueError
                safe_link(url)
            except ValueError:
                errors.append("invalid button URL")
            if "emoji" in c:
                em = c["emoji"]
                try:
                    if not isinstance(em, dict) or not isinstance(em.get("name"), str):
                        raise ValueError
                    if set(em) == {"name"}:
                        unicode_emoji(em["name"])
                    elif (  # custom (application) emoji: partial emoji {id, name, animated?}
                        set(em) - {"animated"} != {"id", "name"}
                        or not _CUSTOM_EMOJI_ID.fullmatch(str(em["id"]))
                        or not _CUSTOM_EMOJI_NAME.fullmatch(em["name"])
                        or not isinstance(em.get("animated", False), bool)
                    ):
                        raise ValueError
                except ValueError:
                    errors.append("unsupported button emoji")
        elif kind == THUMBNAIL:
            check_media(c, "thumbnail")
        elif kind == MEDIA_GALLERY:
            items = c.get("items")
            if not isinstance(items, list) or not items:
                errors.append("empty gallery")
            else:
                gallery_items += len(items)
                for item in items:
                    check_media(item, "gallery")
        elif kind == TEXT_DISPLAY:
            content = c.get("content")
            if not isinstance(content, str) or not content.strip():
                errors.append("empty text")
            else:
                characters += len(content)

    visit(root, {CONTAINER})
    if count > MAX_COMPONENTS:
        errors.append(f"{count} components (max {MAX_COMPONENTS})")
    if gallery_items > 10:
        errors.append("more than 10 media gallery items")
    if characters > MAX_TEXT_TOTAL:
        errors.append("too much text")
    return errors


def component_embed_script(payload: dict[str, Any]) -> str:
    """HTML ``<script>`` element for the page ``<head>`` (payload already validated and sized)."""
    return (
        '<script id="discord:component-embed" type="application/vnd.discord.component-embed+json">'
        + encode_inline(payload)
        + "</script>"
    )


# --------------------------------------------------------------------------- utilities


def _walk(components: list[dict[str, Any]]):  # type: ignore[no-untyped-def]
    for component in components:
        yield component
        yield from _walk(component.get("components", []))
        # Collapsible items and menu groups don't count themselves; gallery items have no children.
        for group in [*component.get("items", []), *component.get("groups", [])]:
            yield from _walk(group.get("components", []))
        if isinstance(component.get("accessory"), dict):
            yield from _walk([component["accessory"]])


def count_components(components: list[dict[str, Any]]) -> int:
    return sum(1 for _ in _walk(components))


def text_length(components: list[dict[str, Any]]) -> int:
    return sum(len(c.get("content", "")) for c in _walk(components) if c.get("type") == TEXT_DISPLAY)
