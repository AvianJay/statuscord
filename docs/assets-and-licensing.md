# Assets and licensing

Statuscord is GPL-3.0-or-later. This page records where every visual asset comes from, what may be
committed to this repository, and how operators can use assets that must not be redistributed.
Research and citations: [research/reference-projects-and-licensing.md](research/reference-projects-and-licensing.md)
§C–§D. **Not legal advice.**

## Summary

| Asset | Source | License | In git? | How it is used |
|---|---|---|---|---|
| Platform icon *web* | Material Icons `public` | Apache-2.0 | yes | `assets/icons.py` |
| Platform icon *desktop* | Material Symbols `desktop_windows` | Apache-2.0 | yes | default set |
| Platform icon *mobile* | Material Icons `phone_iphone` (radius-2.5 arcs) | Apache-2.0 (modified) | yes | original PlatformIndicators phone |
| Platform icon *vr* | Material Symbols `head_mounted_device` | Apache-2.0 | yes | default set |
| Platform icon *embedded* | Material Symbols `sports_esports` (cropped, ×0.03) | Apache-2.0 (modified) | yes | default set |
| Status shapes (online/idle/dnd/offline/streaming) | original Statuscord geometry | GPL-3.0-or-later | yes | `status_svg()` |
| Status colors | Discord web client status-dot tokens (verified 2026-12-16) | facts, not artwork; see brand risk below | yes (hex values) | overridable per theme |
| Discord desktop "Monitor", VR headset mask, mobile status mask | Discord client (via Vencord / extraction) | **Discord property** | **no** | optional local icon set |
| Badge icons, avatar decorations, nameplates, guild-tag badges, profile effects | Discord CDN | **Discord property** | **no** — only IDs/hashes/URL templates | fetched at runtime |
| Discord client CSS, gg sans font | Discord client | **Discord property** | **no** | not used |
| User avatars/banners | Discord CDN | owned by users | **no** | fetched at runtime, opted-in users only |

See [NOTICE](../NOTICE) for attribution and modifications and [LICENSES/Apache-2.0.txt](../LICENSES/Apache-2.0.txt)
for the artwork license.

## Platform icons

`statuscord.assets.icons.PLATFORM_ICONS` holds one entry per platform the gateway can report:

| Key | Gateway field | Status |
|---|---|---|
| `desktop`, `mobile`, `web` | `client_status.desktop/mobile/web` | documented |
| `vr` | `client_status.vr` | documented (since 2026-08-03) |
| `embedded` | `client_status.embedded` | **undocumented / experimental** — shown only when actually received |

Every platform carries its **own** status (e.g. desktop `dnd`, mobile `idle`) — renderers never copy
the global status onto a platform. Each `Icon` records `source`, `license` and (if re-framed)
`original_view_box`; `Icon.svg(color)` returns a standalone, color-configurable SVG.

### PlatformIndicators provenance

The [Vencord plugin](https://github.com/Vendicated/Vencord/blob/a27255465f7c22389c6347a666dce4d70153e520/src/plugins/platformIndicators/index.tsx#L79-L85)
is GPL-3.0-or-later. We checked the artwork separately against [Google’s Apache-2.0 source](https://github.com/google/material-design-icons/tree/10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7).
The tests pin the three matching 24 × 24 SVG paths:

* **Web** matches `public` after uppercasing the closepath commands.
* **Embedded** matches `sports_esports` (FILL1) after the transform `x′ = 0.03(x − 80)`, `y′ = 0.03(y + 880)`.
* **Mobile** matches the [original Vencord phone](https://github.com/Vendicated/Vencord/blob/33c33eb0fd293c5efc75624862110181b012350c/src/plugins/platformIndicators.tsx#L50)
  when the four cubic corners of [Google’s phone_iphone](https://github.com/google/material-design-icons/blob/10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7/src/hardware/phone_iphone/materialicons/24px.svg)
  are replaced with radius-2.5 arcs. The screen and home button are unchanged.

The [later mobile mask](https://github.com/Vendicated/Vencord/pull/1160), desktop Monitor and VR headset
match Discord client graphics (see [comparisons in §C](research/reference-projects-and-licensing.md#c-platform-icon-provenance-and-licensing)).
We found no independent redistribution grant for those versions. Desktop and VR keep their Material Symbols
alternatives.

### Using the Discord-extracted icons locally

The brief supplied Discord-extracted desktop and VR paths, and Vencord's later mobile path mirrors Discord's
mobile status mask. These are Discord artwork, and Discord's brand guidelines specifically forbid
imitating its "presence icons", so they are **not** part of the default set and must not be committed.
They are preserved locally, outside version control:

```
data/icon-sets/discord-reference.json      # /data/ is gitignored
```

Format (all fields validated on load; path data must be plain SVG path commands):

```json
{
  "icons": {
    "vr": {
      "view_box": "0 0 24 24",
      "original_view_box": "0 4 24 16",
      "paths": [
        {"d": "M8.46 8.64a1 1 0 0 1 …Z"},
        {"d": "M15.55 5a5.5 5.5 0 0 1 …Z", "fill_rule": "evenodd", "clip_rule": "evenodd"}
      ],
      "source": "…", "license": "…"
    }
  }
}
```

The VR geometry is unchanged from Discord's `svg-mask-status-online-vr` mask. Discord draws it in a
nested `viewBox="0 4 24 16"` with `maskContentUnits="objectBoundingBox"` and
`preserveAspectRatio="none"`. Statuscord re-frames it into a square `0 0 24 24` box, which keeps the
aspect ratio and adds 4 units of empty space above and below. Path 2 keeps `fill-rule="evenodd"` and
`clip-rule="evenodd"`.

To use a private icon set on your own instance (your responsibility to evaluate):

```bash
STATUSCORD_ICON_SET_FILE=data/icon-sets/discord-reference.json statuscord serve
STATUSCORD_ICON_SET_FILE=data/icon-sets/discord-reference.json statuscord assets render --format both
```

The server and the `statuscord assets` CLI both apply it, so emoji uploaded with `assets sync`
match what the web renderers draw.

## Discord artwork at runtime

Statuscord commits only identifiers, hashes and URL templates (`assets/data/badges.json`,
`discord/cdn.py`). Images are referenced from Discord's CDN, or fetched by the SSRF-hardened
`SafeImageFetcher` when a self-contained SVG or PNG needs inlined bytes. The fetcher is limited to
an allowlist (`cdn.discordapp.com`, `media.discordapp.net`, `i.scdn.co` by default), HTTPS, public
IPs, magic-byte checks, a byte cap, and a short in-memory cache. Inlined bytes are never persisted,
and only the opted-in user's own assets are fetched.

| Asset | CDN path | Documentation status |
|---|---|---|
| Avatar, banner, default avatar, emoji, app assets | standard | documented |
| Avatar decoration | `avatar-decoration-presets/{asset}.png` | documented (`passthrough=false` for static is experimental) |
| Guild tag badge | `guild-tag-badges/{guild_id}/{badge}.png` | documented |
| Nameplate | `assets/collectibles/{asset}static.png` / `asset.webm` | **undocumented** — best effort |
| Badge icons | `badge-icons/{hash}.png` | **undocumented** — best effort |

**Badge ownership is never inferred from asset availability.** Badges come only from `public_flags`,
OAuth `premium_type`, the account-age calculation (opt-in), or user declarations. Declared badges
are labeled *unverified* everywhere they are rendered.

## Brand and look-and-feel risk (owner decision)

Discord's brand guidelines say: do not "copy or imitate the look and feel of the Discord website,
desktop app or mobile app … including … color combinations, graphics, … presence icons, typefaces,
or stylization". A pixel-faithful "Discord profile card" theme is exactly that. Mitigations already
in place:

* default platform icons are Material, status shapes are original, no Discord CSS or gg sans;
* the website footer links to `/legal` for trademarks and asset credits and says “Not affiliated with
  Discord.” Cards, widgets and Discord previews keep source labels without site-wide notices;
* themes use Statuscord's own CSS variables and design tokens, not Discord's classes.

Still **open for the project owner**: whether the Discord-like themes and Discord status colors ship
as defaults, ship opt-in with a disclaimer, or are removed. Also whether the "Statuscord" name needs
review (the guidelines forbid names "confusingly similar" to Discord marks).

## Checklist for contributors

* Never add Discord CDN downloads, Discord UI SVGs/masks, client CSS, Discord fonts, or real users'
  images (including test fixtures) to git. Use synthetic snowflakes and generated placeholders.
* New third-party icons: record `source` and `license` on the `Icon`, add the license text under
  `LICENSES/` and an entry in `NOTICE`, and mark modifications.
* `.assets/`, `discord-profile-popout.css`, `rawcurlfetch.txt` and `/data/` are gitignored on purpose.
  `rawcurlfetch.txt` holds Discord authorization headers and must never be shared.
