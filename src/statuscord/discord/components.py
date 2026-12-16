"""Discord Components V2 renderer: bot messages and website *Component Embeds*.

One Container builder serves two targets (docs/research/discord-component-embed.md):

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

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Protocol

from ..models.common import utcnow
from ..models.presence import PLATFORM_ORDER, Activity, ActivityType, Status
from ..models.profile import BadgeSource
from ..models.snapshot import UserSnapshot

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
EMBED_MEDIA_EXTENSIONS = (".png", ".gif", ".jpg", ".jpeg", ".webp", ".avif")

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
    if not url or not url.startswith("https://") or len(url) > 2048:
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
    status = presence.status

    status_emoji = _emoji(emojis, opts, f"status_{status.value}", STATUS_FALLBACK[status])
    sub = f"@{escape_md(profile.username, 40)}"
    if profile.pronouns:
        sub += f" · {escape_md(profile.pronouns, 40)}"
    if profile.primary_guild and profile.primary_guild.tag:
        sub += f" · {escape_md(profile.primary_guild.tag, 8)}"
    header = [f"## {escape_md(profile.display_name, 64)}", f"-# {sub}"]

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
    header.append(status_line)

    cs = presence.custom_status
    if cs and (cs.text or cs.emoji) and opts.custom_status_len > 0:
        emoji_txt = ""
        if cs.emoji and cs.emoji.id:
            # Arbitrary guild emoji are not guaranteed to render; show their name instead.
            emoji_txt = f":{escape_md(cs.emoji.name or 'emoji', 32)}: "
        elif cs.emoji and cs.emoji.name:
            emoji_txt = cs.emoji.name[:16] + " "
        header.append(f"> {emoji_txt}{escape_md(cs.text, opts.custom_status_len)}".rstrip())

    has_declared_badges = False
    if profile.badges and opts.badges:
        names = []
        for badge in profile.badges[:6]:
            name = escape_md(badge.name, 40)
            if badge.source == BadgeSource.DERIVED:
                name += " (calculated)"
            elif badge.source == BadgeSource.USER_DECLARED or not badge.verified:
                name += "\\*"
                has_declared_badges = True
            names.append(name)
        header.append("-# " + " · ".join(names))

    avatar_url = profile.avatar.static_url or profile.avatar.url
    body: list[dict[str, Any]] = [
        _section(header, _thumbnail(avatar_url, f"Avatar of {profile.display_name}", opts))
    ]

    blocks: list[dict[str, Any]] = []
    if presence.spotify and opts.spotify:
        sp = presence.spotify
        song = escape_md(sp.song, 100)
        lines = ["**Listening to Spotify**", f"[{song}]({sp.track_url})" if sp.track_url and song else song]
        if sp.artist:
            lines.append(f"by {escape_md(sp.artist, 100)}")
        if sp.album and opts.alt_text:
            lines.append(f"-# on {escape_md(sp.album, 80)}")
        if sp.timestamps and sp.timestamps.end:
            lines.append(f"-# ends {_ts(sp.timestamps.end)}")
        blocks.append(_section(lines, _thumbnail(sp.album_art_url, sp.album, opts)))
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
    opts = BuildOptions()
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
    yield replace(base, custom_status_len=40, alt_text=False, max_activities=0, badges=False)
    yield replace(base, custom_status_len=0, alt_text=False, max_activities=0, badges=False, app_emoji=False)
    yield replace(
        base,
        custom_status_len=0,
        alt_text=False,
        max_activities=0,
        badges=False,
        app_emoji=False,
        spotify=False,
        footer=False,
    )


def encode_inline(payload: dict[str, Any]) -> str:
    """Serialize for ``<script type="...component-embed+json">``: compact UTF-8 JSON in which only
    ``</`` and ``<!--`` are escaped (so user text cannot close the script element)."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<!--", "\\u003c!--").replace("</", "<\\/")


def build_component_embed(
    snapshot: UserSnapshot,
    *,
    profile_url: str,
    emojis: EmojiSource | None = None,
    now: datetime | None = None,
    app_emoji: bool = True,
    max_bytes: int = EMBED_MAX_BYTES,
) -> dict[str, Any] | None:
    """Component-embed payload that fits ``max_bytes`` when inlined, or ``None`` (use Open Graph only)."""
    base = BuildOptions(action_row_inside=True, app_emoji=app_emoji, max_activities=2)
    for opts in _degrade(base):
        container, _row = build_container(
            snapshot, profile_url=profile_url, emojis=emojis, now=now, opts=opts
        )
        payload = {"component": container}
        if not validate_component_embed(payload) and len(encode_inline(payload).encode("utf-8")) <= max_bytes:
            return payload
    return None


def validate_component_embed(payload: dict[str, Any]) -> list[str]:
    """Check the documented component-embed rules. Returns a list of problems (empty = valid)."""
    errors: list[str] = []
    if set(payload) != {"component"}:
        errors.append("root must contain exactly one key: component")
        return errors
    root = payload["component"]
    if not isinstance(root, dict) or root.get("type") != CONTAINER:
        errors.append("root component must be a Container (17)")
        return errors
    gallery_items = 0
    count = 0
    for component in _walk([root]):
        count += 1
        ctype = component.get("type")
        if "id" in component:
            errors.append("component ids are not emitted (invalid ids break unfurling)")
        if ctype not in EMBED_ALLOWED_TYPES:
            errors.append(f"component type {ctype} is not allowed in embeds")
        if ctype == CONTAINER and component is not root:
            errors.append("containers cannot be nested")
        if ctype == BUTTON:
            if component.get("style") != BUTTON_LINK:
                errors.append("only link buttons (style 5) are allowed")
            extra = set(component) - EMBED_BUTTON_KEYS
            if extra:
                errors.append(f"button has disallowed keys: {sorted(extra)}")
            if not component.get("label") and not component.get("emoji"):
                errors.append("button needs a label or an emoji")
            if len(component.get("label", "")) > 80 or len(component.get("url", "")) > 512:
                errors.append("button label/url too long")
        if ctype == THUMBNAIL:
            media = component.get("media") or {}
            url = media.get("url", "")
            if set(media) != {"url"} or not url.startswith(("https://", "http://")) or len(url) > 2048:
                errors.append("thumbnail media must be {url} with an http(s) URL <= 2048 chars")
        if ctype == MEDIA_GALLERY:
            gallery_items += len(component.get("items") or [])
        if ctype == SECTION and not 1 <= len(component.get("components") or []) <= 3:
            errors.append("sections need 1-3 text displays")
        if ctype == ACTION_ROW and len(component.get("components") or []) > 5:
            errors.append("action rows hold at most 5 buttons")
    if count > MAX_COMPONENTS:
        errors.append(f"{count} components (max {MAX_COMPONENTS})")
    if gallery_items > 10:
        errors.append("more than 10 media gallery items")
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
