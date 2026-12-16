"""Discord connected accounts -> public profile links and ``brand_<type>`` emojis.

Only services whose public profile URL can be derived from the account name (or its public ID) get a
link; everything else is shown without one. Every name/ID is matched against a strict per-service
pattern before it is put into a URL, and the URL is always one of the fixed https templates below,
so imported or user-provided values can never produce an arbitrary link.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import quote

from ..assets.brands import brand_emoji_name, default_manifest

_HOST = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.IGNORECASE)


def _named(pattern: str, template: str) -> Callable[[str, str | None], str | None]:
    rx = re.compile(pattern)

    def build(name: str, _id: str | None) -> str | None:
        value = name.strip().removeprefix("@")
        return template.format(quote(value, safe="")) if rx.fullmatch(value) else None

    return build


def _by_id(pattern: str, template: str) -> Callable[[str, str | None], str | None]:
    rx = re.compile(pattern)

    def build(_name: str, account_id: str | None) -> str | None:
        return (
            template.format(quote(account_id, safe="")) if account_id and rx.fullmatch(account_id) else None
        )

    return build


def _domain(name: str, _id: str | None) -> str | None:
    host = name.strip().lower().rstrip(".")
    return f"https://{host}" if _HOST.fullmatch(host) else None


def _mastodon(name: str, _id: str | None) -> str | None:
    user, _, host = name.strip().removeprefix("@").partition("@")
    host = host.lower()
    if re.fullmatch(r"[A-Za-z0-9_]{1,30}", user) and _HOST.fullmatch(host):
        return f"https://{host}/@{user}"
    return None


def _bluesky(name: str, account_id: str | None) -> str | None:
    if account_id and re.fullmatch(r"did:(?:plc|web):[A-Za-z0-9._:%-]{1,200}", account_id):
        return f"https://bsky.app/profile/{account_id}"
    handle = name.strip().removeprefix("@").lower()
    return f"https://bsky.app/profile/{handle}" if _HOST.fullmatch(handle) else None


URL_BUILDERS: dict[str, Callable[[str, str | None], str | None]] = {
    "bluesky": _bluesky,
    "domain": _domain,
    "ebay": _named(r"[A-Za-z0-9._-]{2,64}", "https://www.ebay.com/usr/{}"),
    "github": _named(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", "https://github.com/{}"),
    "instagram": _named(r"[A-Za-z0-9_.]{1,30}", "https://www.instagram.com/{}"),
    "mastodon": _mastodon,
    "reddit": _named(r"[A-Za-z0-9_-]{3,20}", "https://www.reddit.com/user/{}"),
    "roblox": _by_id(r"[0-9]{1,20}", "https://www.roblox.com/users/{}/profile"),
    "spotify": _by_id(r"[A-Za-z0-9._-]{1,64}", "https://open.spotify.com/user/{}"),
    "steam": _by_id(r"7656119[0-9]{10}", "https://steamcommunity.com/profiles/{}"),
    "tiktok": _named(r"[A-Za-z0-9_.]{2,24}", "https://www.tiktok.com/@{}"),
    "twitch": _named(r"[A-Za-z0-9_]{1,25}", "https://www.twitch.tv/{}"),
    "twitter": _named(r"[A-Za-z0-9_]{1,15}", "https://x.com/{}"),
    "youtube": _by_id(r"UC[A-Za-z0-9_-]{22}", "https://www.youtube.com/channel/{}"),
}


def connection_url(connection_type: str, name: str, account_id: str | None = None) -> str | None:
    """Public profile URL for a connected account, or ``None`` if it cannot be derived safely."""
    build = URL_BUILDERS.get(connection_type)
    return build(name, account_id) if build else None


def connection_label(connection_type: str) -> str:
    brand = default_manifest().get(connection_type)
    return brand.name if brand else connection_type


def connection_emoji_name(connection_type: str) -> str:
    return brand_emoji_name(connection_type)
