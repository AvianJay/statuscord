"""Turns a privacy-filtered :class:`UserSnapshot` into plain render data.

Every output format (HTML, SVG, PNG, badge, widgets, Open Graph) is built from the view model
produced here, so formatting rules (which status to show, how activities are labelled, which
images exist) are decided exactly once. All strings are cleaned but *not* escaped — escaping is
the template's job (Jinja autoescape) or :mod:`.badge`'s (XML escaping).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..models.customization import BADGE_LIMIT
from ..models.presence import PLATFORM_ORDER, Activity, ActivityType, Status
from ..models.snapshot import UserSnapshot
from . import markdown
from .cosmetics import ProfileArt, profile_art
from .i18n import ENGLISH, Translator
from .text import clean, color_hex, format_clock, format_date

_ALLOWED_IMAGE_HOSTS = ("cdn.discordapp.com", "media.discordapp.net", "i.scdn.co", "i.ytimg.com",
                        "static-cdn.jtvnw.net")  # fmt: skip


def https_url(url: str | None, hosts: tuple[str, ...] | frozenset[str] | None = None) -> str | None:
    """Return ``url`` if it is a plain https URL (optionally on an allowed host), else ``None``."""
    if not url or not isinstance(url, str) or len(url) > 2048:
        return None
    if any(c in url for c in "\"'<>` \t\r\n\\"):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return None
    if hosts is not None and parts.hostname.lower() not in hosts:
        return None
    return url


def with_query(url: str, **params: str | int) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update({k: str(v) for k, v in params.items()})
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def discord_sized(url: str | None, size: int, *, webp: bool = False) -> str | None:
    """Adjust ``?size=`` (and optionally the format) of a Discord CDN image URL."""
    if not url:
        return None
    parts = urlsplit(url)
    if parts.hostname != "cdn.discordapp.com":
        return url
    path = parts.path
    if webp and path.endswith(".png") and ("/avatars/" in path or "/banners/" in path):
        path = path[:-4] + ".webp"
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["size"] = str(size)
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode(query), parts.fragment))


def spotify_sized(url: str | None, small: bool = True) -> str | None:
    """Use Spotify's 300px album-art variant instead of 640px when inlining."""
    if url and small and url.startswith("https://i.scdn.co/image/ab67616d0000b273"):
        return url.replace("ab67616d0000b273", "ab67616d00001e02", 1)
    return url


@dataclass(slots=True)
class ImageVM:
    url: str
    static_url: str
    animated: bool = False

    def pick(self, animate: bool) -> str:
        return self.url if animate and self.animated else self.static_url


@dataclass(slots=True)
class BadgeVM:
    id: str
    name: str
    title: str
    icon_url: str | None
    source: str
    verified: bool


@dataclass(slots=True)
class PlatformVM:
    id: str
    label: str
    status: str
    status_label: str


@dataclass(slots=True)
class EmojiVM:
    name: str
    url: str | None = None
    animated: bool = False


@dataclass(slots=True)
class CustomStatusVM:
    text: str
    emoji: EmojiVM | None


@dataclass(slots=True)
class ActivityVM:
    type: int
    heading: str
    name: str
    details: str = ""
    state: str = ""
    party: str = ""
    large_image: str | None = None
    large_text: str = ""
    small_image: str | None = None
    small_text: str = ""
    start_ms: int | None = None
    end_ms: int | None = None
    timer_text: str = ""
    timer_kind: str = ""  # "" | "elapsed" | "remaining"
    buttons: list[str] = field(default_factory=list)
    progress: float | None = None
    duration_text: str = ""
    elapsed_text: str = ""

    @property
    def summary(self) -> str:
        return f"{self.heading} {self.name}".strip()


@dataclass(slots=True)
class SpotifyVM:
    song: str
    artists: str
    album: str
    art_url: str | None
    start_ms: int | None
    end_ms: int | None
    progress: float | None
    elapsed_text: str
    duration_text: str
    track_url: str | None


@dataclass(slots=True)
class ServerTagVM:
    tag: str
    badge_url: str | None


@dataclass(slots=True)
class LinkVM:
    label: str
    url: str
    host: str


@dataclass(slots=True)
class CardVM:
    user_id: str
    display_name: str
    username: str
    discriminator: str | None
    bot: bool
    pronouns: str
    avatar: ImageVM
    banner: ImageVM | None
    banner_color: str | None
    theme_colors: tuple[str, str] | None
    name_colors: list[str]
    decoration: ImageVM | None
    server_tag: ServerTagVM | None
    badges: list[BadgeVM]
    bio: str
    links: list[LinkVM]
    member_since: str
    member_since_iso: str
    status: str  # online | idle | dnd | offline | streaming
    status_label: str
    status_mobile: bool
    platforms: list[PlatformVM]
    custom_status: CustomStatusVM | None
    activities: list[ActivityVM]
    spotify: SpotifyVM | None
    presence_known: bool
    now_ms: int
    t: Translator = ENGLISH
    art: ProfileArt = field(default_factory=ProfileArt)
    profile_notes: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ helpers
    @property
    def handle(self) -> str:
        if self.discriminator:
            return f"{self.username}#{self.discriminator}"
        return self.username

    @property
    def first_activity(self) -> ActivityVM | None:
        return self.activities[0] if self.activities else None

    def summary(self) -> str:
        """One-line presence summary ("Online · Playing Minecraft · Listening to X")."""
        parts = [self.status_label]
        if self.custom_status and self.custom_status.text:
            parts.append(self.custom_status.text)
        if self.activities:
            parts.append(self.activities[0].summary)
        if self.spotify:
            parts.append(self.t("card.trackArtist", song=self.spotify.song, artists=self.spotify.artists))
        return " · ".join(p for p in parts if p)

    def backdrop_url(self) -> str | None:
        if self.spotify and self.spotify.art_url:
            return self.spotify.art_url
        for activity in self.activities:
            if activity.large_image:
                return activity.large_image
        if self.banner:
            return self.banner.static_url
        return self.avatar.static_url

    def image_urls(self, animate: bool) -> list[str]:
        """Every remote image the card may reference (used for SVG/PNG inlining)."""
        urls: list[str | None] = [self.avatar.pick(animate)]
        if self.banner:
            urls.append(self.banner.pick(animate))
        if self.decoration:
            urls.append(self.decoration.pick(animate))
        if self.server_tag:
            urls.append(self.server_tag.badge_url)
        urls.extend(b.icon_url for b in self.badges[:BADGE_LIMIT])
        if self.custom_status and self.custom_status.emoji:
            urls.append(self.custom_status.emoji.url)
        for a in self.activities:
            urls.extend((a.large_image, a.small_image))
        if self.spotify:
            urls.append(self.spotify.art_url)
        urls.extend(markdown.image_urls(self.bio))
        seen: dict[str, None] = {}
        for url in urls:
            if url:
                seen.setdefault(url, None)
        return list(seen)


# --------------------------------------------------------------------------- builders
def _image_url(url: str | None) -> str | None:
    return https_url(url, _ALLOWED_IMAGE_HOSTS)


def _decoration_static(url: str) -> str:
    return url if "passthrough=" in url else with_query(url, passthrough="false")


def _badge_vm(badge: Any, t: Translator) -> BadgeVM:
    name = clean(badge.name, 80)
    source = str(badge.source)
    title = name
    if badge.reported is not None:
        detail = badge.reported
        fields = [clean(detail.description, 200)]
        for label, value in (
            (t("card.tier"), detail.tier),
            (t("card.rarity"), detail.rarity),
            (t("card.unlocked"), detail.unlocked_at),
            (t("card.since"), detail.since),
        ):
            if value is not None:
                fields.append(f"{label}: {clean(value, 64)}")
        if detail.milestone_text:
            fields.append(clean(detail.milestone_text, 200))
        elif detail.progress is not None and detail.target is not None:
            fields.append(f"{detail.progress}/{detail.target} {clean(detail.unit, 32)}".rstrip())
        if any(fields):
            title += " · " + " · ".join(filter(None, fields))
    return BadgeVM(
        id=clean(badge.id, 96),
        name=name,
        title=title,
        icon_url=_image_url(badge.icon_url),
        source=source,
        verified=bool(badge.verified),
    )


def _timer(start: int | None, end: int | None, now_ms: int) -> tuple[str, str]:
    if end and end > now_ms:
        return format_clock(end - now_ms), "remaining"
    if start and start <= now_ms:
        return format_clock(now_ms - start), "elapsed"
    return "", ""


def _activity_vm(activity: Activity, now_ms: int, t: Translator) -> ActivityVM:
    try:
        kind = ActivityType(activity.type)
    except ValueError:
        kind = ActivityType.PLAYING
    heading = t("activity.playing" if kind == ActivityType.CUSTOM else f"activity.{kind.name.lower()}")
    ts = activity.timestamps
    start = ts.start if ts and ts.start else None
    end = ts.end if ts and ts.end else None
    timer_text, timer_kind = _timer(start, end, now_ms)
    party = ""
    if activity.party and activity.party.current and activity.party.max:
        party = t("card.party", current=activity.party.current, maximum=activity.party.max)
    progress = None
    duration_text = elapsed_text = ""
    if start and end and end > start:
        progress = min(1.0, max(0.0, (now_ms - start) / (end - start)))
        duration_text = format_clock(end - start)
        elapsed_text = format_clock(min(max(0, now_ms - start), end - start))
    large = activity.large_image
    small = activity.small_image
    return ActivityVM(
        type=int(activity.type),
        heading=heading,
        name=clean(activity.name, 128) or t("card.noActivity"),
        details=clean(activity.details, 128),
        state=clean(activity.state, 128),
        party=party,
        large_image=_image_url((large.url if large else None) or activity.application_icon_url),
        large_text=clean(large.text, 128) if large else "",
        small_image=_image_url(small.url) if small else None,
        small_text=clean(small.text, 128) if small else "",
        start_ms=start,
        end_ms=end,
        timer_text=timer_text,
        timer_kind=timer_kind,
        buttons=[b for b in (clean(x, 32) for x in activity.buttons[:2]) if b],
        progress=progress if activity.type in (ActivityType.LISTENING, ActivityType.WATCHING) else None,
        duration_text=duration_text,
        elapsed_text=elapsed_text,
    )


def _names_colors(styles: dict[str, Any] | None) -> list[str]:
    if not isinstance(styles, dict):
        return []
    colors = styles.get("colors")
    if not isinstance(colors, list):
        return []
    out = [c for c in (color_hex(v) for v in colors[:4]) if c]
    return out


def _status_mobile(status: str, platforms: dict[str, Status]) -> bool:
    if status != Status.ONLINE or platforms.get("mobile") != Status.ONLINE:
        return False
    return not any(v == Status.ONLINE for k, v in platforms.items() if k != "mobile")


def build_view(snapshot: UserSnapshot, *, now_ms: int | None = None, t: Translator = ENGLISH) -> CardVM:
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    profile = snapshot.profile
    presence = snapshot.presence

    avatar_url = _image_url(profile.avatar.url) or "https://cdn.discordapp.com/embed/avatars/0.png"
    avatar_static = _image_url(profile.avatar.static_url) or avatar_url
    avatar = ImageVM(url=avatar_url, static_url=avatar_static, animated=profile.avatar.animated)

    banner = None
    if profile.banner and _image_url(profile.banner.url):
        banner_url = _image_url(profile.banner.url) or ""
        banner = ImageVM(
            url=banner_url,
            static_url=_image_url(profile.banner.static_url) or banner_url,
            animated=profile.banner.animated,
        )

    decoration = None
    if profile.avatar_decoration and _image_url(profile.avatar_decoration.url):
        deco_url = profile.avatar_decoration.url
        decoration = ImageVM(url=deco_url, static_url=_decoration_static(deco_url), animated=True)

    server_tag = None
    pg = profile.primary_guild
    if pg and pg.tag and pg.enabled:
        server_tag = ServerTagVM(tag=clean(pg.tag, 8), badge_url=_image_url(pg.badge_url))

    theme_colors = None
    if profile.theme_colors and len(profile.theme_colors) >= 1:
        primary = color_hex(profile.theme_colors[0])
        secondary = color_hex(
            profile.theme_colors[1] if len(profile.theme_colors) > 1 else profile.theme_colors[0]
        )
        if primary and secondary:
            theme_colors = (primary, secondary)

    links: list[LinkVM] = []
    for link in profile.links[:8]:
        url = https_url(link.url)
        if url:
            links.append(
                LinkVM(
                    label=clean(link.label, 32) or url,
                    url=url,
                    host=(urlsplit(url).hostname or "").removeprefix("www."),
                )
            )

    status = presence.status.value
    if any(a.type == ActivityType.STREAMING for a in presence.activities) and status != "offline":
        status = "streaming"
    platforms = [
        PlatformVM(
            id=p,
            label=t(f"platform.{p}"),
            status=presence.platforms[p].value,
            status_label=t(f"status.{presence.platforms[p].value}"),
        )
        for p in PLATFORM_ORDER
        if p in presence.platforms
    ]

    custom = None
    cs = presence.custom_status
    if cs and (cs.text or cs.emoji):
        emoji = None
        if cs.emoji and (cs.emoji.name or cs.emoji.url):
            emoji = EmojiVM(
                name=clean(cs.emoji.name, 64), url=_image_url(cs.emoji.url), animated=bool(cs.emoji.animated)
            )
        text = clean(cs.text, 128)
        if text or emoji:
            custom = CustomStatusVM(text=text, emoji=emoji)

    activities = [_activity_vm(a, now_ms, t) for a in presence.rich_activities()[:4]]

    spotify = None
    sp = presence.spotify
    if sp:
        ts = sp.timestamps
        start = ts.start if ts else None
        end = ts.end if ts else None
        progress = None
        elapsed_text = duration_text = ""
        if start and end and end > start:
            progress = min(1.0, max(0.0, (now_ms - start) / (end - start)))
            duration_text = format_clock(end - start)
            elapsed_text = format_clock(min(max(0, now_ms - start), end - start))
        artists = ", ".join(clean(a, 64) for a in sp.artists if a) or clean(sp.artist.replace(";", ","), 128)
        spotify = SpotifyVM(
            song=clean(sp.song, 128) or t("card.noTrack"),
            artists=artists,
            album=clean(sp.album, 128),
            art_url=_image_url(sp.album_art_url),
            start_ms=start,
            end_ms=end,
            progress=progress,
            elapsed_text=elapsed_text,
            duration_text=duration_text,
            track_url=https_url(sp.track_url),
        )

    notes = [f"{a.type} · {a.name}" for a in profile.connected_accounts]
    for name, item in (("Nitro", profile.nitro), (t("card.boost"), profile.boost)):
        if item:
            details = [
                f"{label} {value}"
                for label, value in (
                    (
                        t("card.since").lower(),
                        item.since[:10] if item.since else None,
                    ),
                    (t("card.tier").lower(), item.tier),
                    (
                        t("card.unlocked").lower(),
                        item.unlocked_at[:10] if item.unlocked_at else None,
                    ),
                )
                if value is not None
            ]
            if details:
                notes.append(f"{name} · " + " · ".join(details))
    if profile.sources.get("cosmetics") == "user":
        for cosmetic in profile.cosmetics:
            name = cosmetic.name or cosmetic.label
            if name and cosmetic.type != "nameplate":
                kind = (
                    t(f"card.{cosmetic.type}")
                    if cosmetic.type in ("avatar_decoration", "profile_effect", "profile_frame")
                    else cosmetic.type.replace("_", " ").title()
                )
                notes.append(f"{kind} · {name}")

    return CardVM(
        user_id=snapshot.user_id,
        display_name=clean(profile.display_name, 64) or clean(profile.username, 64) or snapshot.user_id,
        username=clean(profile.username, 64),
        discriminator=clean(profile.discriminator, 4) or None,
        bot=profile.bot,
        pronouns=clean(profile.pronouns, 40),
        avatar=avatar,
        banner=banner,
        banner_color=color_hex(profile.accent_color),
        theme_colors=theme_colors,
        name_colors=_names_colors(profile.display_name_styles),
        decoration=decoration,
        art=profile_art(profile.cosmetics),
        server_tag=server_tag,
        badges=[_badge_vm(b, t) for b in profile.badges],
        bio=clean(profile.bio, 1000, multiline=True),
        links=links,
        member_since=format_date(profile.created_at, lang=t.lang),
        member_since_iso=profile.created_at.date().isoformat(),
        status=status,
        status_label=t(f"status.{status}"),
        status_mobile=_status_mobile(status, presence.platforms),
        platforms=platforms,
        custom_status=custom,
        activities=activities,
        spotify=spotify,
        presence_known=snapshot.presence_known,
        now_ms=now_ms,
        t=t,
        profile_notes=[clean(n, 320) for n in notes],
    )
