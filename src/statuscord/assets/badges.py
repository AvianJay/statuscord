"""Badge registry.

Badge *ownership* rules (never inferred from asset availability):

* ``public_flags`` badges are verified for any user through the official User object.
* ``premium`` (Nitro) is verified at login through OAuth2 ``identify`` (``premium_type``) and may be stale.
* Account age is *derived* from the user's snowflake and is opt-in.
* Everything else can only be *self-declared* by the user and is always marked unverified.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from importlib import resources
from typing import Any

from ..models.customization import BadgeClaim
from ..models.profile import Badge, BadgeSource

# Display order, roughly following Discord's profile ordering.
FLAG_ORDER = [
    "staff", "partner", "certified_moderator", "hypesquad", "hypesquad_house_1", "hypesquad_house_2",
    "hypesquad_house_3", "bug_hunter_level_1", "bug_hunter_level_2", "active_developer",
    "verified_developer", "early_supporter",
]  # fmt: skip


def _identifier(value: str) -> str:
    """Match privileged badge labels even with case, punctuation or spacing changes."""
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def _raster_hash(value: str | None) -> str | None:
    if value:
        match = re.fullmatch(
            r"(?:https://cdn\.discordapp\.com/)?(?:badge-icons/|assets/content/)?"
            r"((?:a_)?[a-fA-F0-9]{32}|[a-fA-F0-9]{64})(?:\.(?:png|webp|gif))?(?:\?.*)?",
            value,
        )
        if match:
            return match[1].lower()
    return None


@dataclass(frozen=True, slots=True)
class BadgeDef:
    id: str
    name: str
    icon_url: str | None
    family: str | None = None
    icon_hash: str | None = None
    bit: int | None = None
    threshold: int | None = None
    unit: str | None = None


class BadgeCatalog:
    def __init__(self, data: dict[str, Any]) -> None:
        template = data.get("icon_url_template", "https://cdn.discordapp.com/badge-icons/{hash}.png")

        self.icon_template = template

        def icon(h: str | None) -> str | None:
            return template.format(hash=h) if h else None

        self.flags: dict[int, BadgeDef] = {}
        for entry in data.get("flags", []):
            self.flags[int(entry["bit"])] = BadgeDef(
                id=entry["id"],
                name=entry["name"],
                icon_url=icon(entry.get("icon_hash")),
                bit=int(entry["bit"]),
                icon_hash=entry.get("icon_hash"),
            )
        p = data.get("premium") or {}
        self.premium_def = BadgeDef(
            id=p.get("id", "premium"),
            name=p.get("name", "Nitro"),
            icon_url=icon(p.get("icon_hash")),
            icon_hash=p.get("icon_hash"),
        )
        self.declarable: dict[str, BadgeDef] = {}
        for entry in data.get("declarable", []):
            self.declarable[entry["id"]] = BadgeDef(
                id=entry["id"],
                name=entry["name"],
                icon_url=icon(entry.get("icon_hash")),
                family=entry.get("family"),
                icon_hash=entry.get("icon_hash"),
                threshold=entry.get("threshold"),
                unit=entry.get("unit"),
            )
        self.tiered: dict[str, list[BadgeDef]] = {}
        for family in data.get("tiered", []):
            defs = []
            for tier in family.get("tiers", []):
                bid = tier["id"]
                d = BadgeDef(
                    id=bid,
                    name=f"{family['name']}: {tier['name']}",
                    icon_url=tier.get("icon_url"),
                    icon_hash=_raster_hash(tier.get("icon_url")),
                    family=family["family"],
                    threshold=tier.get("threshold"),
                    unit=tier.get("unit"),
                )
                defs.append(d)
                self.declarable[bid] = d
            self.tiered[family["family"]] = defs
        self._content = {
            d.icon_hash: d for d in self.declarable.values() if d.icon_hash and len(d.icon_hash) == 64
        }
        self._tenure = {d.icon_hash for d in self.declarable.values() if d.family == "premium_tenure"}
        reserved = [*self.flags.values(), self.premium_def]
        self._reserved = {_identifier(value) for d in reserved for value in (d.id, d.name)}
        self._reserved.update(
            {"discordemployee", "discordmoderator", "discordpartner", "discordcertifiedmoderator"}
        )
        self._reserved_icons = {d.icon_hash.lower() for d in reserved if d.icon_hash}
        self._order = {bid: i for i, bid in enumerate(FLAG_ORDER)}

    @classmethod
    @lru_cache(maxsize=1)
    def default(cls) -> BadgeCatalog:
        text = resources.files("statuscord.assets.data").joinpath("badges.json").read_text(encoding="utf-8")
        return cls(json.loads(text))

    # ------------------------------------------------------------------ verified
    def from_public_flags(self, flags: int) -> list[Badge]:
        badges = [
            Badge(
                id=d.id,
                name=d.name,
                icon_url=d.icon_url,
                icon_hash=d.icon_hash,
                source=BadgeSource.DISCORD_PUBLIC_FLAGS,
                verified=True,
            )
            for bit, d in self.flags.items()
            if flags & (1 << bit)
        ]
        badges.sort(key=lambda b: self._order.get(b.id, 999))
        return badges

    def premium(self, premium_type: int | None) -> Badge | None:
        if not premium_type:
            return None
        d = self.premium_def
        return Badge(
            id=d.id,
            name=d.name,
            icon_url=d.icon_url,
            icon_hash=d.icon_hash,
            source=BadgeSource.DISCORD_OAUTH,
            verified=True,
            description="Verified through Discord login; may be out of date.",
        )

    # ------------------------------------------------------------------ derived / declared
    def account_age(self, created_at: datetime, now: datetime) -> Badge | None:
        tiers = self.tiered.get("account_age") or []
        years = _full_years(created_at, now)
        eligible = [t for t in tiers if t.threshold is not None and years >= t.threshold]
        if not eligible:
            return None
        tier = max(eligible, key=lambda t: t.threshold or 0)
        return Badge(
            id="account_age",
            name=tier.name,
            icon_url=tier.icon_url,
            icon_hash=tier.icon_hash,
            source=BadgeSource.DERIVED,
            verified=False,
            tier=tier.id.split(":", 1)[-1],
            description="Computed from the account creation date; Discord may display it differently.",
        )

    def declared(self, ids: list[str]) -> list[Badge]:
        badges: list[Badge] = []
        seen: set[str] = set()
        for bid in ids:
            d = self.declarable.get(bid)
            if d is None or bid in seen:
                continue
            seen.add(bid)
            badges.append(
                Badge(
                    id=d.id,
                    name=d.name,
                    icon_url=d.icon_url,
                    icon_hash=d.icon_hash,
                    source=BadgeSource.USER_DECLARED,
                    verified=False,
                    description="Self-declared by the user; not verified by Discord.",
                )
            )
        return badges

    def with_claims(
        self,
        badges: list[Badge],
        claims: list[BadgeClaim],
        *,
        order: list[str] | None = None,
        follow: bool = False,
    ) -> list[Badge]:
        """Merge extensions by id. Claims never establish ownership of a verified badge."""
        known = {b.id: b for b in badges}
        shown = []
        for item in claims:
            if item.earned is False or item.displayed is False:
                known.pop(item.id, None)
                continue
            shown.append(item.id)
            icon = _raster_hash(item.icon or item.icon_url) or _raster_hash(item.simple_icon)
            current = known.get(item.id)
            if current and current.verified:
                updates: dict[str, Any] = {"reported": item}
                # OAuth establishes Nitro, not its tenure. Only display known
                # subscriber artwork, and keep the two provenances distinct.
                if item.id == self.premium_def.id and icon and icon in self._tenure:
                    updates.update(
                        icon_hash=icon,
                        icon_url=self.icon_template.format(hash=icon),
                        icon_source=BadgeSource.USER_DECLARED,
                    )
                known[item.id] = current.model_copy(update=updates)
                continue
            if (
                _identifier(item.id) in self._reserved
                or _identifier(item.name or "") in self._reserved
                or any(
                    (value or "").removeprefix("a_") in self._reserved_icons
                    for value in (
                        icon,
                        _raster_hash(item.id),
                        _raster_hash(item.artwork),
                        _raster_hash(item.simple_icon),
                    )
                )
            ):
                continue
            if current and current.source == BadgeSource.DERIVED:
                known[item.id] = current.model_copy(update={"reported": item})
                continue
            # Never fetch arbitrary content hashes or submitted artwork URLs.
            # Only the packaged tier catalog can select a content asset.
            catalog = self.declarable.get(item.id)
            if item.tier is not None:
                catalog = self.declarable.get(f"{item.id}:{item.tier}", catalog)
            if icon and len(icon) == 64:
                catalog = self._content.get(icon)
                icon = None
            known[item.id] = Badge(
                id=item.id,
                name=item.name or (catalog.name if catalog else item.id),
                description=item.description,
                icon_hash=icon or (catalog.icon_hash if catalog else None),
                icon_url=self.icon_template.format(hash=icon)
                if icon
                else (catalog.icon_url if catalog else None),
                source=BadgeSource.USER_DECLARED,
                verified=False,
                tier=str(item.tier) if item.tier is not None else None,
                reported=item,
            )
        if not follow or (not claims and order != []):
            return list(known.values())

        # Only order already resolved badges. Directory rows alone never grant ownership.
        # The displayed list is authoritative (including hidden public-flag badges).
        if order is not None:
            allowed = set(shown)
            return [known[k] for k in dict.fromkeys(order) if k in allowed and k in known]
        # Legacy v2 selections sometimes omitted the private directory. Preserve the
        # display sequence rather than promoting public flags to the start of the row.
        if any(k.startswith("premium_tenure_") and k in known for k in shown):
            known.pop(self.premium_def.id, None)
        return [known[k] for k in dict.fromkeys([*shown, *known]) if k in known]

    def declarable_options(self) -> list[dict[str, Any]]:
        return [
            {"id": d.id, "name": d.name, "family": d.family, "icon_url": d.icon_url}
            for d in self.declarable.values()
        ]


def _full_years(start: datetime, end: datetime) -> int:
    years = end.year - start.year
    if (end.month, end.day) < (start.month, start.day):
        years -= 1
    return max(0, years)
