"""Discord Components V2 renderer: bot messages and website *Component Embeds*.

Shared block builders serve two targets (docs/research/discord-component-embed.md):

* **Component Embed** (link preview for statuscord.com profile pages, official since 2026-10-05):
  ``{"component": <Container>}`` placed in the page as
  ``<script id="discord:component-embed" type="application/vnd.discord.component-embed+json">``.
  Display-only; ≤ 3,000 bytes (as written into the page); ≤ 40 components incl. the Container;
  exactly one top-level Container; link buttons only with whitelisted keys; media items carry only
  ``url``; no ``id`` fields (invalid ids make the embed disappear). Discord caches previews ~30 min.
* **Bot message** (slash command replies): ``{"flags": IS_COMPONENTS_V2, "components": [...]}``;
  ≤ 40 components, ≤ 4,000 Text Display characters.

Both are *snapshots*: Discord never refreshes them. ``<t:unix:R>`` timestamps keep relative
times correct when viewed later. Per-platform indicators use Statuscord Application Emojis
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
from ..assets.emoji import badge_emoji_name
from ..models.common import utcnow
from ..models.customization import safe_link, unicode_emoji
from ..models.presence import PLATFORM_ORDER, Activity, ActivityType, Presence, Status
from ..models.profile import Badge, BadgeSource
from ..models.snapshot import UserSnapshot
from ..render.text import clean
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
BUTTON_LINK = 5

MAX_COMPONENTS = 40
MAX_TEXT_TOTAL = 4000
EMBED_MAX_BYTES = 3000
EMBED_ALLOWED_TYPES = frozenset(
    {ACTION_ROW, BUTTON, SECTION, TEXT_DISPLAY, THUMBNAIL, MEDIA_GALLERY, SEPARATOR, CONTAINER}
)
EMBED_BUTTON_KEYS = frozenset({"id", "type", "url", "style", "label", "emoji", "disabled"})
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
    max_activities: int = 3
    spotify: bool = True
    custom_status_len: int = 128
    badges: bool = True
    alt_text: bool = True
    app_emoji: bool = True
    footer: bool = True
    detail_len: int = 128
    action_row_inside: bool = False
    connections: bool = True
    max_connections: int = 10
    connection_labels: bool = True  # False: icon-only buttons for accounts with a brand emoji


# --------------------------------------------------------------------------- text helpers


def escape_md(text: str | None, limit: int = 200) -> str:
    """Escape Discord markdown, mentions, timestamps and masked links in untrusted text."""
    if not text:
        return ""
    text = text.replace("\r", " ").replace("\n", " ")[:limit]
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


def _emoji(emojis: EmojiSource | None, opts: BuildOptions, name: str, fallback: str) -> str:
    if emojis is None or not opts.app_emoji:
        return fallback
    return emojis.markdown(name, fallback)


def _activity_type(value: int) -> ActivityType:
    try:
        return ActivityType(value)
    except ValueError:
        return ActivityType.PLAYING


# --------------------------------------------------------------------------- container builder


def _activity_section(activity: Activity, opts: BuildOptions) -> dict[str, Any]:
    verb = ACTIVITY_VERBS.get(_activity_type(activity.type), "Playing")
    lines = [f"**{verb} {escape_md(activity.name, 100)}**"]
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
    return _section(lines, _thumbnail(image.url if image else None, image.text if image else None, opts))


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


def _identity(snapshot: UserSnapshot) -> list[str]:
    profile = snapshot.profile
    sub = f"@{escape_md(profile.username, 40)}"
    if profile.pronouns:
        sub += f" · {escape_md(profile.pronouns, 40)}"
    if profile.primary_guild and profile.primary_guild.tag:
        sub += f" · {escape_md(profile.primary_guild.tag, 8)}"
    header = [f"## {escape_md(profile.display_name, 64)}", f"-# {sub}"]

    if profile.sources.get("display_name") == "user":
        header[0] += " · user-set"
    return header


def _platforms(presence: Presence, emojis: EmojiSource | None, opts: BuildOptions) -> str:
    status = presence.status

    status_emoji = _emoji(emojis, opts, f"status_{status.value}", STATUS_FALLBACK[status])
    status_line = f"{status_emoji} **{STATUS_LABELS[status]}**"
    platforms = [p for p in PLATFORM_ORDER if p in presence.platforms]
    platforms += sorted(p for p in presence.platforms if p not in PLATFORM_ORDER)
    if platforms:
        parts = []
        for platform in platforms:
            pstatus = presence.platforms[platform]
            label = PLATFORM_LABELS.get(platform, escape_md(platform.title(), 16))
            icon = _emoji(emojis, opts, f"{platform}_{pstatus.value}", STATUS_FALLBACK[pstatus])
            parts.append(f"{icon} {label}")
        status_line += " · " + " ".join(parts)
    return status_line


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


def _badge_line(badges: list[Badge], emojis: EmojiSource | None, opts: BuildOptions) -> tuple[str, bool]:
    has_declared_badges = False
    if badges and opts.badges:
        names = []
        for badge in badges:
            name = _emoji(emojis, opts, badge_emoji_name(badge.id), escape_md(badge.name, 40))
            if badge.source == BadgeSource.DERIVED:
                name += " (calculated)"
            elif badge.source == BadgeSource.USER_DECLARED or not badge.verified:
                name += "\\*"
                has_declared_badges = True
            names.append(name)
        return "-# " + " · ".join(names), has_declared_badges

    return "", False


def _spotify(presence: Presence, opts: BuildOptions) -> dict[str, Any] | None:
    if presence.spotify and opts.spotify:
        sp = presence.spotify
        song = escape_md(sp.song, 100)
        lines = [
            "**Listening to Spotify**",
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
        return _section(lines, _thumbnail(sp.album_art_url, sp.album, opts))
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
                button["emoji"] = emoji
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
    return registered or {"id": DISCORD_PROFILE_EMOJI_ID, "name": DISCORD_EMOJI_NAME, "animated": False}


def _button_rows(buttons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"type": ACTION_ROW, "components": buttons[i : i + 5]} for i in range(0, len(buttons), 5)]


def build_container(
    snapshot: UserSnapshot,
    *,
    profile_url: str,
    emojis: EmojiSource | None = None,
    now: datetime | None = None,
    opts: BuildOptions = BuildOptions(),
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(container, action_row)``."""
    now = now or utcnow()
    profile, presence = snapshot.profile, snapshot.presence
    header = [*_identity(snapshot), _platforms(presence, emojis, opts)]
    if custom := _custom_status(presence, opts):
        header.append(custom)
    line, has_declared_badges = _badge_line(profile.badges[:6], emojis, opts)
    if line:
        header.append(line)
    avatar_url = profile.avatar.static_url or profile.avatar.url
    body: list[dict[str, Any]] = [
        _section(header, _thumbnail(avatar_url, f"Avatar of {profile.display_name}", opts))
    ]

    blocks: list[dict[str, Any]] = []
    if spotify := _spotify(presence, opts):
        blocks.append(spotify)
    for activity in presence.rich_activities()[: max(0, opts.max_activities)]:
        blocks.append(_activity_section(activity, opts))
    if blocks:
        body.append({"type": SEPARATOR, "divider": True, "spacing": 1})
        body.extend(blocks)

    buttons: list[dict[str, Any]] = [
        {"type": BUTTON, "style": BUTTON_LINK, "label": "View profile", "url": profile_url}
    ]
    if presence.spotify and opts.spotify and presence.spotify.track_url:
        buttons.append(
            {
                "type": BUTTON,
                "style": BUTTON_LINK,
                "label": "Open in Spotify",
                "url": presence.spotify.track_url,
            }
        )
    action_row = {"type": ACTION_ROW, "components": buttons}

    if opts.action_row_inside:
        body.append(action_row)
    if opts.connections and profile.connected_accounts:
        line, connection_buttons = _connection_parts(profile.connected_accounts, emojis, opts)
        if line or connection_buttons:
            body.append({"type": SEPARATOR, "divider": True, "spacing": 1})
            if line:
                body.append(_text(line))
            body.extend(_button_rows(connection_buttons))
    if opts.footer:
        footer = f"-# Statuscord · snapshot {_ts(int(now.timestamp() * 1000))}"
        if has_declared_badges:
            footer += " · \\* self-declared"
        body.append(_text(footer))

    container: dict[str, Any] = {"type": CONTAINER, "components": body}
    if profile.accent_color is not None:
        container["accent_color"] = int(profile.accent_color) & 0xFFFFFF
    return container, action_row


# --------------------------------------------------------------------------- bot messages


def build_presence_components(
    snapshot: UserSnapshot,
    *,
    profile_url: str,
    emojis: EmojiSource | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    opts = BuildOptions(connection_labels=not snapshot.embed_layout.connection_icons_only)
    for attempt in _degrade(opts):
        container, row = build_container(
            snapshot, profile_url=profile_url, emojis=emojis, now=now, opts=attempt
        )
        components = [container, row]
        if count_components(components) <= MAX_COMPONENTS and text_length(components) <= MAX_TEXT_TOTAL:
            return components
    return components


def message_payload(components: list[dict[str, Any]], *, ephemeral: bool = False) -> dict[str, Any]:
    flags = IS_COMPONENTS_V2 | (EPHEMERAL if ephemeral else 0)
    return {"flags": flags, "components": components, "allowed_mentions": {"parse": []}}


# --------------------------------------------------------------------------- component embeds


def _degrade(base: BuildOptions):  # type: ignore[no-untyped-def]
    """Progressively smaller layouts, in the order recommended by the research report."""
    yield base
    yield replace(base, custom_status_len=60)
    yield replace(base, custom_status_len=60, alt_text=False)
    yield replace(base, custom_status_len=60, alt_text=False, max_activities=2, detail_len=64)
    yield replace(base, custom_status_len=40, alt_text=False, max_activities=1, detail_len=48)
    yield replace(
        base, custom_status_len=40, alt_text=False, max_activities=1, detail_len=48, max_connections=5
    )
    yield replace(
        base, custom_status_len=40, alt_text=False, max_activities=0, badges=False, connections=False
    )
    yield replace(
        base,
        custom_status_len=0,
        alt_text=False,
        max_activities=0,
        badges=False,
        app_emoji=False,
        connections=False,
    )
    yield replace(
        base,
        custom_status_len=0,
        alt_text=False,
        max_activities=0,
        badges=False,
        app_emoji=False,
        spotify=False,
        footer=False,
        connections=False,
    )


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
    """Keep emphasis, headings and inline code; neutralize mentions, custom tags and masked links."""
    text = clean(text, 1000, multiline=True).replace("\\", "\\\\")
    return re.sub(r"([\[\]<>])", r"\\\1", text).replace("@", "@\u200b")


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

    lines = _identity(snapshot)
    avatar = _thumbnail(p.avatar.static_url or p.avatar.url, None, opts) if layout.avatar else None
    result["identity"] = [[_section(lines, avatar)], [_section(lines, None)], [_text(lines[1])]]
    if snapshot.presence_known or presence.platforms:
        timestamp = presence.updated_at or snapshot.generated_at
        stamp = _ts(int(timestamp.timestamp() * 1000))
        result["platforms"] = [
            [_text(_platforms(presence, emojis, opts) + f" · snapshot {stamp}")],
            [_text(STATUS_LABELS[presence.status])],
        ]

    by_id = {item.id: item for item in p.badges}
    selected = p.badges if layout.badges is None else [by_id[k] for k in layout.badges if k in by_id]
    badges = selected[: layout.max_badges]
    if badges:
        result["badges"] = []
        for stop in range(len(badges), 0, -1):
            line, declared = _badge_line(badges[:stop], emojis, opts)
            if declared:
                line += " · \\* self-declared"
            result["badges"].append([_text(line)])

    if p.bio:
        result["bio"] = [[_text(escape_md(p.bio, n))] for n in (400, 120, 40)]
    if custom := _custom_status(presence, opts):
        result["custom_status"] = [
            [_text(custom)],
            [_text(_custom_status(presence, replace(opts, custom_status_len=40)))],
        ]

    activities = activity_options(presence)
    if layout.activities is not None:
        activities = [a for key in layout.activities for a in activities if a[0] == key]
    blocks = []
    for _, _, activity in activities[: layout.max_activities]:
        block = _spotify(presence, opts) if activity is None else _activity_section(activity, opts)
        if block:
            blocks.append(block)
    if blocks:
        result["activities"] = []
        for stop in range(len(blocks), 0, -1):
            result["activities"].append(blocks[:stop])
            result["activities"].append(
                [b["components"][0] if b["type"] == SECTION else b for b in blocks[:stop]]
            )
    if layout.markdown:
        result["markdown"] = [[_text(_markdown(layout.markdown))]]

    discord_button: dict[str, Any] = {
        "type": BUTTON,
        "style": BUTTON_LINK,
        "label": "Discord",
        "url": f"https://discord.com/users/{snapshot.user_id}",
    }
    if opts.app_emoji:
        discord_button["emoji"] = _discord_emoji(emojis)
    buttons: list[dict[str, Any]] = [discord_button]
    for link in [*layout.links, *(p.links if layout.profile_links else [])]:
        if len(buttons) >= 5:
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
    result["links"] = [[{"type": ACTION_ROW, "components": buttons[:n]}] for n in range(len(buttons), 0, -1)]

    # Preferred style first, then icon-only buttons (smaller), then fewer accounts, then the text line.
    preferred = replace(opts, connection_labels=not layout.connection_icons_only)
    line, labeled = _connection_parts(p.connected_accounts, emojis, preferred)
    _, icons = _connection_parts(p.connected_accounts, emojis, replace(opts, connection_labels=False))
    head = [_text(line)] if line else []
    options = [[*head, *_button_rows(labeled)]] if labeled != icons else []
    options += [[*head, *_button_rows(icons[:n])] for n in range(len(icons), 0, -1)]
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
    layout = snapshot.embed_layout
    variants = _embed_modules(snapshot, emojis, BuildOptions(app_emoji=app_emoji))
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
            blocks = [item for name in order for item in admitted.get(name, ())]
            root: dict[str, Any] = {"type": CONTAINER, "components": blocks}
            if color is not None:
                root["accent_color"] = color & 0xFFFFFF
            trial = {"component": root}
            if len(encode_inline(trial).encode()) > max_bytes or validate_component_embed(trial):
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
    errors: list[str] = []
    if not isinstance(payload, dict) or set(payload) != {"component"}:
        return ["root must contain exactly one key: component"]
    root = payload["component"]
    if not isinstance(root, dict) or root.get("type") != CONTAINER:
        return ["root component must be a Container (17)"]
    try:
        if len(encode_inline(payload).encode()) > EMBED_MAX_BYTES:
            errors.append("payload exceeds 3000 bytes")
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
    }

    def visit(c: Any, allowed: set[int], depth: int = 0) -> None:
        nonlocal gallery_items, count, characters
        count += 1
        if not isinstance(c, dict) or type(c.get("type")) is not int or depth > 3:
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
                child_types = {SECTION, TEXT_DISPLAY, ACTION_ROW, MEDIA_GALLERY, SEPARATOR}
            elif kind == SECTION:
                if not 1 <= len(children) <= 3:
                    errors.append("sections need 1-3 text displays")
                visit(c.get("accessory"), {THUMBNAIL, BUTTON}, depth + 1)
                child_types = {TEXT_DISPLAY}
            else:
                if not 1 <= len(children) <= 5:
                    errors.append("action rows hold 1-5 buttons")
                child_types = {BUTTON}
            for child in children:
                visit(child, child_types, depth + 1)
        elif "components" in c or "accessory" in c:
            errors.append("leaf components may not contain children")
        if kind == BUTTON:
            if c.get("style") != BUTTON_LINK:
                errors.append("only link buttons (style 5) are allowed")
            if set(c) - EMBED_BUTTON_KEYS:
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
        if isinstance(component.get("accessory"), dict):
            yield component["accessory"]


def count_components(components: list[dict[str, Any]]) -> int:
    return sum(1 for _ in _walk(components))


def text_length(components: list[dict[str, Any]]) -> int:
    return sum(len(c.get("content", "")) for c in _walk(components) if c.get("type") == TEXT_DISPLAY)
