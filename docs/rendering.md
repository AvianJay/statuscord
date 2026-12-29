# Rendering and embedding

Publish a profile in the [dashboard](dashboard.md) before sharing it. Use the numeric Discord ID for
permanent integrations: the owner can change their profile slug. These examples use a fictional ID;
replace the host and ID with your own.

```html
<iframe src="https://statuscord.com/embed/123456789012345678"
        title="My Discord presence" width="420" height="640"
        style="border:0;max-width:100%" loading="lazy"></iframe>
```

For a GitHub README, copy **GitHub README (PNG)** from the dashboard when the server has a
[PNG backend](#png-backends). The static card links to your profile and needs no embedded HTML.

```markdown
[![Discord presence](https://statuscord.com/card/123456789012345678.png)](https://statuscord.com/u/123456789012345678)
```

For an existing SVG snippet, change only the card extension to `.png` and keep any query string
such as `?lang=zh-TW`. If PNG rendering is disabled, use `/badge/{id}.svg` for a compact status
or `/card/{id}.svg` for a full card in viewers that support SVG `foreignObject`.

An iframe updates without reloading the host page. Choose a height suitable for the number of sections
you enable. Image embeds are snapshots: the viewer or an image proxy can cache them.

## Languages

Use `?lang=en`, `?lang=zh-TW` or `?lang=ja` on a profile, embed, card, widget or badge to select its
interface language. For example, `/card/123456789012345678.svg?lang=zh-TW` and
`/embed/123456789012345678?theme=terminal&lang=ja`. Live refreshes keep the resolved language.
Names, bios, activity content, imported badges and other profile values are not translated.

HTML follows the [browser preference](dashboard.md#languages). Proxies caching public HTML must
honor `Vary: Accept-Language, Cookie`. SVG and PNG use only the URL (English by default); keep the
query string in any image cache key. Dashboard snippets include the language on non-English render URLs.
PNG backends need CJK fonts for Chinese and Japanese PNGs. The Docker `full` (Chromium) and `takumi`
targets both ship Noto Sans CJK. The REST data, WebSocket events and Discord Component Embed JSON stay independent
of the viewer's language.

## Public routes

| Route | Response |
| --- | --- |
| `/@{slug}` or `/u/{id}` | Profile with full-length bio, live card, sharing links and preview metadata |
| `/embed/{id}` | Framable, live HTML card; `full=1` uses the profile's expanded limits |
| `/card/{id}.svg` | Self-contained SVG using XHTML in `foreignObject` |
| `/card/{id}.png` | Static 2× PNG of the card (Chromium or Takumi); `503` when unavailable |
| `/badge/{id}.svg` | Compact pure SVG with no browser or external images required |
| `/widget/{id}/{name}.html` or `.svg` | One live or static widget |
| `/v1/users/{id}/component-embed` | Discord preview JSON, without the usual API envelope |
| `/oembed?url={encoded-profile-url}` | oEmbed link metadata for a public profile on this instance |

Standalone widget names: `status`, `platforms`, `avatar`, `custom_status`, `activity`, `spotify`, `badges`.
`activity` shows the first visible Rich Presence activity. It is distinct from the `activities` **section**
of a full card. For example, `/widget/123456789012345678/spotify.html` can be used in a stream overlay.

### Appearance options

Profiles, embeds, card images and widgets use the saved Card Studio settings unless the URL specifies
an override. These parameters affect presentation only; they **cannot** reveal fields hidden by Visibility.

* `theme`: `discord-dark`, `discord-light`, `discord-2020`, `minimal`, `terminal`, `windows-xp`,
  `pixel`, `transparent` or `album-adaptive`.
* `layout=profile` or `layout=compact` for cards.
* `widgets=header,platforms,custom_status,activities,spotify`: select and order card sections. Additional
  sections are `badges`, `bio`, `links`, `member_since`. The header, if enabled, always comes first;
  device icons and custom status are incorporated into it.
* `transparent=1` requests a transparent background on supporting themes. `animate=0` requests still
  assets. PNG always uses still mode.
* Cards with a header show visible profile frames and effects, independently of Nameplate and
  Avatar decoration. Frames reserve transparent canvas space outside the card; effects are
  clipped to the card and honor reduced motion. Discord text components use emoji for the server
  tag and badges, not the web card's image overlays.
* Badges instead accept `label`, `style=flat|flat-square|for-the-badge` and a comma-separated `show`
  selection from `status`, `activity`, `custom`, `platforms`.

Example: `/embed/123456789012345678?theme=terminal&layout=compact&widgets=header,platforms`.
The live refresh retains these explicit options; unspecified settings follow the owner's later saves.

## How it works

`SnapshotService` checks publication and filters the snapshot. The render engine builds a view model,
resolves validated tokens, and uses the same Jinja components for HTML, SVG and PNG. Server-generated
images inline raster assets through `SafeImageFetcher`. SVG height is estimated, so check long bios and
unusual fonts. If a viewer doesn't support `foreignObject`, use a PNG or badge.

### PNG backends

Both backends rasterise the same self-contained document: the card fragment, `card.css`, and every
image inlined as a `data:` URI. Output is 2× scale, the height follows the content, and the background
stays transparent when the theme is transparent. PNGs always use still frames.

| `STATUSCORD_PNG_BACKEND` | Renderer | Install |
| --- | --- | --- |
| `chromium` (default of the `full` image) | Headless Chromium through Playwright. A fresh context per render, JavaScript off, offline, every request aborted. | `png` extra + `playwright install chromium`, or the `full` [container](deployment.md) |
| `takumi` (opt-in) | The native [Takumi](https://github.com/kane50613/takumi) CLI, one process per render. No browser and no network; it reads no files besides the fonts it is given. | The `takumi` container, or a `takumi` binary on `PATH` plus `STATUSCORD_TAKUMI_FONTS` |
| `none` (default) | PNG disabled: `/card/{id}.png` returns `503` and Open Graph uses the avatar | — |

Takumi never reads system fonts. `STATUSCORD_TAKUMI_FONTS` takes comma-separated font files or
directories in fallback order. Empty means the Debian/Ubuntu Noto packages. Script, CJK, emoji, math and
symbol fonts are passed only when a card's text needs them. `statuscord check-config` shows whether the CLI
was found and how many fonts were resolved. Measurements, visual comparisons and known differences are in
[research/takumi-png-backend.md](research/takumi-png-backend.md); Chromium stays the default until Takumi's
parity is confirmed on real profiles.

Live pages subscribe to `/socket?format=statuscord` and refresh a same-origin HTML fragment on changes.
An unavailable profile clears the visible card. Public image requests check publication before consulting
the render cache. A third party may still retain a previously downloaded copy.

Public profile HTML includes Open Graph, oEmbed discovery and, when within bounds, a
`discord:component-embed` JSON script in `<head>`. The builder drops optional details when necessary.
When PNG is disabled the Open Graph image is the avatar. Discord previews are **not live**; the
[integration checklist](manual-verification.md) covers the client-side rendering still to verify.

## Component link layout

The default Container uses the profile accent, banner gallery, identity Section with avatar Thumbnail,
separate device and badge emoji rows, multiline bio, custom status, up to three activities including
Spotify, an icon-only Discord profile link, optional custom buttons and connected accounts. The default
badge limit is six registered icons; missing artwork doesn't consume a slot. Bio and custom Markdown
preserve spoilers and HTTPS links while neutralizing mentions and untrusted tags. Nameplates remain
profile metadata and are not used as card headers.

The owner can turn on an [Overflow Menu](api.md#profile-import-and-link-layout) for connected accounts and
links that don't fit in the link row. With its emoji, a menu item is as large as a labelled button (about
150 bytes). When space is tight, the menu switches to "GitHub: name" without the emoji (about 100 bytes), which
is smaller than an icon-only button (about 130), so more accounts fit.

`/presence` uses the same visible modules, order and menu setting, without the link crawler's byte cap.
Because nothing limits its height, a bio longer than about five lines and every activity after the first
start collapsed there. An activity's Collapsible item shows its name and first detail; a bio's shows only
"About me", since the plain-text label could give away a spoiler. Link previews never collapse anything: it
costs about 80–100 bytes and could push out another module.

[Discord's Component Embed specification](https://docs.discord.com/developers/link-previews/component-embeds)
sets a **3,000-byte** cap (including escaping), **40 components** including the root and accessories,
and **10 gallery items** excluding thumbnails. Statuscord measures the actual inlined UTF-8 JSON and
also checks nesting, media shape, HTTPS URLs, link-only buttons (style 5) and menu items (style 3), and row,
menu and Collapsible sizes. The 4,000-character
aggregate Text Display limit is a conservative guard from the
[general component reference](https://docs.discord.com/developers/components/reference), not an additional
published crawler byte allowance. Only Unicode emoji are accepted in custom buttons.

The renderer reserves enabled identity, then admits modules in the configured order, trying shorter
alternatives before omission. It assembles the accepted blocks in the requested visual order. This does
not truncate the underlying profile. The dashboard exposes reductions/omissions and renders a visual
approximation of the exact server payload, not an embedded Discord client. With nothing displayable the
HTML keeps Open Graph and omits the script; the standalone component endpoint returns 404.
