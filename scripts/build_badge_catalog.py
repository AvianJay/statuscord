#!/usr/bin/env python3
"""Build ``src/statuscord/assets/data/badges.json`` (badge *metadata* only — no artwork).

Inputs
------
* The curated tables below (public_flags bits, English names). Icon hashes were verified on
  2026-12-16 by downloading ``https://cdn.discordapp.com/badge-icons/{hash}.png`` and checking the
  artwork visually, and cross-checked against Discord's own badge directory response.
* Optionally, a locally captured badge directory (``GET /api/v9/users/@me/badges`` as returned to
  the Discord client) for tier thresholds and tier icon URLs:

    python scripts/build_badge_catalog.py --directory .assets/badges/directory/index.json

The directory capture itself is NOT committed (it is Discord data captured with a user account);
only the derived facts (tier keys, thresholds, CDN URLs) end up in badges.json.

Badge ownership must never be inferred from this catalog. Only ``public_flags`` badges are
verifiable for arbitrary users through the official bot API.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "statuscord" / "assets" / "data" / "badges.json"

# public_flags bit -> badge. Verified through the official User object (public_flags).
FLAG_BADGES = [
    # bit, id, name, icon hash
    (0, "staff", "Discord Staff", "5e74e9b61934fc1f67c65515d1f7e60d"),
    (1, "partner", "Partnered Server Owner", "3f9748e53446a137a052f3454e2de41e"),
    (2, "hypesquad", "HypeSquad Events", "bf01d1073931f921909045f3a39fd264"),
    (3, "bug_hunter_level_1", "Discord Bug Hunter", "2717692c7dca7289b35297368a940dd0"),
    (6, "hypesquad_house_1", "HypeSquad Bravery", "8a88d63823d8a71cd5e390baa45efa02"),
    (7, "hypesquad_house_2", "HypeSquad Brilliance", "011940fd013da3f7fb926e4a1cd2e618"),
    (8, "hypesquad_house_3", "HypeSquad Balance", "3aa41de486fa12454c3761e8e223442e"),
    (9, "early_supporter", "Early Supporter", "7060786766c9c840eb3019e725d2b358"),
    (14, "bug_hunter_level_2", "Discord Bug Hunter (Gold)", "848f79194d4be5ff5f81505cbd0ce1e6"),
    (17, "verified_developer", "Early Verified Bot Developer", "6df5892e0f35b051f8b61eace34f4967"),
    (18, "certified_moderator", "Moderator Programs Alumni", "fee1624003e2fee35cb398e125dc479b"),
    (22, "active_developer", "Active Developer", "6bdc42827a38498929a4920da12695d9"),
]

PREMIUM = ("premium", "Nitro Subscriber", "2ba85e8026a8614b640c2837bcdfe21b")

# Badges that bots cannot verify for other users. They may only be shown as *self-declared*.
DECLARABLE = [
    ("legacy_username", "Originally known as …", "6de6d34650760ba5551a79732e98ed60", None),
    ("quest_completed", "Completed a Quest", "7d9ae358c8c5e118768335dbe68b4fb8", None),
    ("orb_profile_badge", "Orbs", "83d8a1eb09a8d64e59233eec5d4d5c2d", None),
]

BOOSTER = [  # (level, months, icon hash)
    (1, 1, "51040c70d4f20a921ad6674ff86fc95c"),
    (2, 2, "0e4080d1d333bc7ad29ef6528b6f2fb7"),
    (3, 3, "72bed924410c304dbe3d00a6e593ff59"),
    (4, 6, "df199d2050d3ed4ebf84d64ae83989f8"),
    (5, 9, "996b3e870e8a22ce519b3a50e6bdd52f"),
    (6, 12, "991c9f39ee33d7537d9f408c3e53141e"),
    (7, 15, "cb3ae83c15e970e8f3d410bc62cb8b99"),
    (8, 18, "7142225d31238f6387d9f09efaa02759"),
    (9, 24, "ec92202290b48d0879b7413d2dde3bab"),
]

NITRO_TENURE = [  # (tier key, months, icon hash)
    ("bronze", 1, "4f33c4a9c64ce221936bd256c356f91f"),
    ("silver", 3, "4514fab914bdbfb4ad2fa23df76121a6"),
    ("gold", 6, "2895086c18d5531d499862e41d1155a6"),
    ("platinum", 12, "0334688279c8359120922938dcb1d6f8"),
    ("diamond", 24, "0d61871f72bb9a33a7ae568c1fb4f20a"),
    ("emerald", 36, "11e2d339068b55d3a506cff34d3780f3"),
    ("ruby", 60, "cd5e2cfd9d7f27a8cdcd3e8a8d5dc9f4"),
    ("opal", 72, "5b154df19c53dce2af92c9b61e6be5e2"),
]

# Badge-directory families (2026 badge system). badge_id -> (family id, English family name).
DIRECTORY_FAMILIES = {
    17: ("gifting", "Gifting"),
    18: ("account_age", "Account Age"),
    19: ("streaming", "Streaming"),
    20: ("game_time", "Game Time"),
    21: ("game_variety", "Game Variety"),
}

# Single icons observed in Discord's profile UI (project brief). Tier unknown.
OBSERVED_ICONS = {
    "game_variety": "486481f263f0da8bccb5673687f5d880",
    "game_time": "be98f2d9a07ba288bf271b0757fbce6a",
    "streaming": "063ec3175b47664507d30feaf83dfa99",
    "account_age": "7c078b2e82d6010fe46268ff204927de",
}

YEAR_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def tier_display_name(family: str, key: str, threshold: int | None, unit: str | None) -> str:
    if family == "account_age" and threshold:
        return f"{threshold} year" + ("s" if threshold != 1 else "")
    if family == "gifting" and threshold:
        return f"{threshold} gift" + ("s" if threshold != 1 else "")
    if key.isdigit():  # some tiers are keyed by snowflake ids
        return f"{threshold} {unit or ''}".strip() if threshold else key
    return key.replace("_", " ").title()


def build(directory: Path | None) -> dict:
    catalog: dict = {
        "version": 1,
        "generated": date.today().isoformat(),
        "icon_url_template": "https://cdn.discordapp.com/badge-icons/{hash}.png",
        "notes": [
            "Metadata only. Icons are Discord artwork served from Discord's CDN; they are not "
            "redistributed by Statuscord.",
            "Only 'flags' badges can be verified for arbitrary users (public_flags). 'premium' is "
            "verified via OAuth2 identify at login. Everything else can only be self-declared.",
            "badge-icons/{hash}.png and assets/content/* URLs are client-observed CDN patterns, "
            "not part of the documented API.",
        ],
        "flags": [
            {"id": i, "bit": b, "name": n, "icon_hash": h, "source": "discord_public_flags"}
            for b, i, n, h in FLAG_BADGES
        ],
        "premium": {"id": PREMIUM[0], "name": PREMIUM[1], "icon_hash": PREMIUM[2], "source": "discord_oauth"},
        "declarable": [{"id": i, "name": n, "icon_hash": h, "family": f} for i, n, h, f in DECLARABLE]
        + [
            {
                "id": f"guild_booster_lvl{lvl}",
                "name": f"Server Booster ({months} month{'s' if months != 1 else ''})",
                "icon_hash": h,
                "family": "guild_booster",
                "threshold": months,
                "unit": "months",
            }
            for lvl, months, h in BOOSTER
        ]
        + [
            {
                "id": f"premium_tenure_{months}_month_v2",
                "name": f"Nitro {tier.title()} ({months} month{'s' if months != 1 else ''})",
                "icon_hash": h,
                "family": "premium_tenure",
                "threshold": months,
                "unit": "months",
            }
            for tier, months, h in NITRO_TENURE
        ],
        "tiered": [],
        "observed_icon_hashes": OBSERVED_ICONS,
    }

    if directory and directory.exists():
        entries = json.loads(directory.read_text(encoding="utf-8"))
        for entry in entries:
            family = DIRECTORY_FAMILIES.get(entry.get("badge_id"))
            if not family:
                continue
            fam_id, fam_name = family
            tiers = []
            for tier in entry.get("tiers") or []:
                req = (tier.get("requirements") or [{}])[0]
                tiers.append(
                    {
                        "id": f"{fam_id}:{tier['key']}",
                        "key": tier["key"],
                        "name": tier_display_name(fam_id, tier["key"], req.get("threshold"), req.get("unit")),
                        "threshold": req.get("threshold"),
                        "unit": req.get("unit"),
                        "icon_url": tier.get("simple_icon_raster_url") or tier.get("complex_icon_static_url"),
                        "icon_svg_url": tier.get("simple_icon_url"),
                    }
                )
            catalog["tiered"].append(
                {
                    "family": fam_id,
                    "name": fam_name,
                    "directory_badge_id": entry.get("badge_id"),
                    "derivable": fam_id == "account_age",
                    "tiers": tiers,
                }
            )
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--directory", type=Path, help="captured badge directory JSON (optional)")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    catalog = build(args.directory)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {args.out} ({len(catalog['flags'])} flag badges, {len(catalog['declarable'])} declarable, "
        f"{len(catalog['tiered'])} tiered families)"
    )


if __name__ == "__main__":
    main()
