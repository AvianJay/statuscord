# Statuscord architecture

> Your presence. Everywhere.

Statuscord is a self-hostable presence-as-a-service and profile rendering platform for Discord users who
**explicitly opt in**. It collects presence through a normal Discord bot (never user tokens or self-bots),
normalizes it, and publishes it through a Lanyard-compatible API, a WebSocket, and a family of renderers
(HTML, live iframe, SVG, PNG, Discord Component Embeds, Open Graph, badges, widgets).

Research backing this document (with sources):

* [`research/discord-presence-and-profile.md`](research/discord-presence-and-profile.md) — gateway, user
  fields, CDN, OAuth2, policy, status colors.
* [`research/discord-component-embed.md`](research/discord-component-embed.md) — Component Embeds (link
  previews), Components V2, Application Emojis, Open Graph unfurling.
* [`research/reference-projects-and-licensing.md`](research/reference-projects-and-licensing.md) — Lanyard,
  Discord-PULSE, discord-profile-card, icon provenance and asset licensing.

---

## 1. Component map

```
                ┌──────────────────────────── Discord ────────────────────────────┐
                │ Gateway (PRESENCE_UPDATE …)   REST (users, OAuth2, emojis)     │
                └───────▲──────────────────────────────▲──────────────────────────┘
                        │ bot token (GUILDS + GUILD_PRESENCES)   │
┌───────────────────────┴───────────┐         ┌───────────────┴──────────────────┐
│ Presence collector                │         │ Discord profile data provider     │
│ discord/collector.py              │         │ services/profiles.py, discord/rest│
│ discord.py transport → raw        │         │ GET /users/{id} (bot) + cache,    │
│ dispatch queue → PresenceCollector│         │ OAuth2 identify at login          │
│ drops anyone not opted in         │         └───────────────┬──────────────────┘
└───────────────┬───────────────────┘                         │
                │ normalize (discord/normalize.py)            │
┌───────────────▼───────────────────┐   ┌─────────────────────▼──────────────────┐
│ Presence store + event bus        │   │ Storage (SQLite via SQLAlchemy)         │
│ presence/store.py, presence/bus.py│   │ users (consent, slug, settings, cached  │
│ memory or Redis/Valkey            │   │ public user object), api_keys (HMAC),   │
│ current state only, no history    │   │ kv, sessions (HMAC)                     │
└───────────────┬───────────────────┘   └─────────────────────┬──────────────────┘
                │                                             │
        ┌───────▼─────────────────────────────────────────────▼───────┐
        │ Snapshot service (services/snapshots.py)                     │
        │ profile + presence + kv  →  privacy filter (privacy/)        │
        │ = UserSnapshot: the ONLY input of every output below         │
        └──┬──────────┬───────────┬────────────┬──────────────┬───────┘
           │          │           │            │              │
   REST /v1 (Lanyard  WebSocket   Rendering    Components V2  Dashboard API
   compatible +       /socket     engine       (discord/      /api/me + OAuth2
   native) api/v1.py  api/socket  render/**    components.py) api/me, api/auth
                                  HTML, iframe, Component Embed, SvelteKit SPA
                                  SVG, PNG,     bot messages    (web/)
                                  badge, widgets,
                                  Open Graph
```

Assets live beside the pipeline: `assets/icons.py` (platform + status icons), `assets/badges.py` +
`assets/data/badges.json` (badge catalog, metadata only), `assets/emoji.py` (Application Emoji ID
registry) and the `statuscord assets` CLI.

### Responsibilities

| Concern | Module(s) | Notes |
|---|---|---|
| Discord presence collector | `discord/collector.py` | discord.py handles connect/heartbeat/resume/rate limits; Statuscord consumes **raw** dispatches so undocumented fields survive. Single ordered worker queue. |
| Discord profile data provider | `services/profiles.py`, `discord/rest.py` | Public user object via bot `GET /users/{id}` (TTL cache in DB) and gateway user updates. |
| Normalized data model | `models/` | `Presence`, `Profile`, `UserSnapshot`, settings models. Provenance per field (`sources`), badge `source`/`verified`. |
| Asset & emoji registry | `assets/` | Icons as color-configurable SVG with provenance/license; badge catalog; emoji IDs per deployment. |
| Presence cache & distribution | `presence/` | `MemoryPresenceStore`/`MemoryEventBus` (single process) or Redis/Valkey (split roles). |
| Auth & user settings | `api/auth.py`, `api/me.py`, `storage/` | OAuth2 code flow + PKCE (`prompt=none`); tokens used once and never stored; server-side sessions; CSRF header. |
| Public API | `api/v1.py`, `api/socket.py`, `api/lanyard.py`, `api/linkpreview.py` | Lanyard-compatible REST/WS/KV, native snapshot endpoints, component embed JSON, oEmbed. |
| Rendering engine | `render/` | Themes are declarative token sets (no raw CSS); see [`rendering.md`](rendering.md). |
| Dashboard & public frontend | `web/` (SvelteKit SPA), `render/` (server-rendered public pages) | Public pages are server-rendered (crawlers need meta tags); the SPA is for logged-in users. |

## 2. Normalized data model

```
UserSnapshot
├── user_id, slug, generated_at, presence_known
├── profile: Profile
│   ├── id, username, global_name, display_name, discriminator, bot, created_at (snowflake)
│   ├── avatar / banner: ImageRef {url, static_url, animated, hash}
│   ├── accent_color, avatar_decoration {asset, sku_id, url}, nameplate {asset, palette, static/animated/video url}
│   ├── primary_guild {guild_id, tag, badge, badge_url}          (server tag)
│   ├── badges[] {id, name, icon_url, source: discord_public_flags|discord_oauth|derived|user_declared, verified}
│   ├── bio, pronouns, theme_colors, links[]                      (user-provided — Discord does not expose them)
│   └── sources {field → discord|derived|user|provider}
├── presence: Presence
│   ├── status: online|idle|dnd|offline
│   ├── platforms {desktop|mobile|web|vr|embedded|<unknown> → status}   (each platform keeps its own state)
│   ├── activities[] Activity {type, name, details, state, timestamps, large/small image (resolved URL), party,
│   │                         buttons (labels), emoji, … , raw (sanitized original, Lanyard output only)}
│   ├── custom_status {text, emoji}
│   ├── spotify {track_id, song, artist, artists[], album, album_art_url, timestamps, track_url}
│   └── updated_at, source ("discord" today; external providers later)
└── kv {key → value}
```

All outputs are built from a `UserSnapshot` produced by `SnapshotService` **after** the central privacy filter
(`privacy/visibility.py`) — a hidden field cannot leak through one renderer while hidden in another, and the
raw Discord objects used for Lanyard compatibility are filtered with the same rules.

## 3. Public surface

| Route | Purpose |
|---|---|
| `GET /v1/users/{id}` | Lanyard-compatible presence (`{success, data}`) — drop-in for `api.lanyard.rest` |
| `GET /v1/users/{id\|slug}/snapshot`, `/presence`, `/profile` | Native normalized data |
| `PUT /v1/users/{id}/kv/{key}`, `PATCH /v1/users/{id}/kv`, `DELETE …` | Lanyard-compatible KV (API key in `Authorization`) |
| `GET /v1/users/{id}/component-embed` | Raw Discord Component Embed payload (`{"component": …}`) |
| `GET /oembed?url=` | oEmbed (author line for Discord/other unfurlers) |
| `wss://…/socket` | Lanyard WebSocket protocol (op 0–3) + extensions (`?format=statuscord`, op 4 unsubscribe, `?compression=zlib_json`) |
| `/@{slug}`, `/u/{id}` | Public profile page (Open Graph + Component Embed + oEmbed discovery) |
| `/embed/{id}` | Live iframe |
| `/card/{id}.svg`, `/card/{id}.png` | Cards (SVG via foreignObject with inlined images; PNG via headless Chromium or the Takumi CLI) |
| `/badge/{id}.svg`, `/widget/{id}/{name}.{svg,html}` | Compact badge, individual widgets |
| `/dashboard`, `/studio` | SvelteKit SPA (OAuth2 login) |
| `/auth/login`, `/auth/callback`, `/auth/logout` | Discord OAuth2 |
| `/api/me/*` | Dashboard API (session cookie + `X-CSRF-Token`) |
| `/healthz`, `/readyz` | Liveness / readiness (collector connection) |

Routes use stable Discord IDs; custom slugs are optional aliases chosen by the user and survive Discord
username changes. See [`api.md`](api.md) for payloads.

## 4. Privacy & security model

* **Explicit opt-in.** Logging in never publishes anything. Publication requires an acknowledged consent
  (stored with `consented_at` + `consent_version`, Developer Terms §5(b) "proof upon request"). Presence of
  guild members who have not opted in is dropped on arrival (`PresenceCollector.handle_presence`). Joining the
  home server never authorizes tracking.
* **Revocation & deletion.** Turning publication off purges in-memory presence immediately and sends one final
  offline update to live WebSocket subscribers. Account deletion removes every row (users, profile extras, kv, api keys,
  sessions). Presence history is never stored; the SQL database never contains presence.
* **Per-field visibility** for status, platforms, custom status, activities, activity details, timestamps,
  Spotify, specific applications/names, banner, decoration, nameplate, server tag, badges, bio, pronouns,
  links, KV.
* **Secrets.** OAuth2 access tokens are used once (read `/users/@me`, optionally `guilds.join`) and then
  discarded; no Discord user token is ever stored. They are not revoked, because revocation removes the whole
  authorization and returning users would see the consent screen again; unused tokens expire at Discord. API keys and session tokens are stored as HMAC-SHA256 digests keyed by
  `STATUSCORD_SECRET_KEY`. Private user fields (email, locale, MFA…) are stripped by an allowlist.
* **Injection.** Jinja2 autoescaping; bio uses an escape-first mini-markdown; Discord markdown is escaped in
  Components V2 output; Component Embed JSON escapes `</` and `<!--`; themes are validated token sets (no raw
  CSS/HTML/JS); strict CSP (`script-src 'self'`).
* **SSRF.** Server-side image fetching only through `SafeImageFetcher`: https, host allowlist, public IPs
  only, re-validated redirects, byte cap, raster magic-byte check (no SVG). Activity image keys with unknown
  formats resolve to nothing instead of arbitrary URLs.
* **Abuse.** Per-IP sliding-window rate limits per route class (API, KV, render, auth, dashboard; separate
  budget for Discord's unfurler), WebSocket connection/subscription caps, heartbeat timeouts, payload caps,
  `subscribe_to_all` disabled.
* **Branding.** The site footer carries a short non-affiliation notice. `/legal` covers trademarks,
  asset credits and licenses. See the risk note in §7.

## 5. Capability matrix

Legend: **C** confirmed (official docs) · **E** experimental/undocumented (works today, may change) ·
**U** unsupported (user-account only or nonexistent) — Statuscord degrades gracefully or lets users provide
the data themselves (always labelled as user-provided).

| Area | Capability | Status | Statuscord behaviour |
|---|---|---|---|
| Presence | online/idle/dnd/offline via `PRESENCE_UPDATE` (privileged `GUILD_PRESENCES`) | C | collected for opted-in users in watched guilds |
| Presence | per-platform `client_status.desktop/mobile/web/vr` | C (`vr` since 2026-08-03) | per-platform status kept separately |
| Presence | `client_status.embedded` (console) | E | shown only if actually received; never assumed |
| Presence | activities incl. `details_url`, `state_url`, `status_display_type`, asset URLs | C | normalized + raw for Lanyard |
| Presence | activity `sync_id`, `platform`, `session_id`, `id` | E | used when present (Spotify track id) |
| Presence | activity button URLs | U | labels only |
| Presence | custom status | C, but may be **withheld** by the user's Profile Privacy (since 2026-09-17) | absent → not rendered |
| Presence | `spotify:` / `twitch:` / `youtube:` image keys | E (client behaviour) | resolved; unknown keys dropped |
| Profile | username, global name, avatar (animated), banner, accent color, public flags, avatar decoration, nameplate, server tag | C | from bot `GET /users/{id}` + gateway |
| Profile | `display_name_styles`, decoration/nameplate `expires_at` | E | passed through when present |
| Profile | bio, pronouns, theme colors, profile effects | U | [optional user-provided import](profile-import.md) or manual edits; no effect code |
| Badges | `public_flags` badges (Staff, Partner, HypeSquad, Bug Hunter, Early Supporter, Verified Dev, Mod Alumni, Active Dev) | C | verified badges |
| Badges | Nitro (`premium_type`) | C but returns 0 without partner-only `identify.premium` | effectively unavailable; code path kept |
| Badges | Nitro tenure, boosting, quests, orbs, gifting, game time/variety, streaming | U | self-declared or imported, marked unverified |
| Badges | account age | U as badge; creation date C (snowflake) | optional badge, `derived` provenance in the API |
| CDN | avatar, banner, decoration, guild tag badge (`guild-tag-badges/`), emoji, app assets | C | used |
| CDN | `badge-icons/{hash}`, nameplate `assets/collectibles/…`, `clan-badges/`, decoration `passthrough` | E | used with fallbacks; hashes verified 2026-12-16 |
| OAuth2 | `identify`, `guilds.join` (bot in guild + Create Invite), PKCE S256 | C | identify always; guilds.join only on explicit request |
| OAuth2 | `connections` (own linked accounts) | C | no extra scope requested; user-reported connections supported |
| OAuth2 | `activities.read` | U | — |
| Link previews | Open Graph / Twitter / oEmbed unfurling | C | always emitted (required fallback) |
| Link previews | **Component Embeds** (`discord:component-embed`, ≤ 3,000 bytes, ≤ 40 components) | C, young ("subject to change"), ~30 min cache | inline payload built from the same snapshot, degraded to fit |
| Link previews | Application emoji inside component embeds | E (community-observed; owner-verified on link buttons 2026-12-16) | on by default; `STATUSCORD_DISCORD_COMPONENT_EMBED_APP_EMOJI=false` to disable |
| Link previews | arbitrary guild emoji in component embeds | E / unverified | shown as `:name:` text |
| Link previews | Overflow Menus and Collapsibles in component embeds | C since 2026-12-23; menus need iOS 359.1 / Android 359.24 | opt-in menu for accounts and extra links; Collapsibles not used (byte budget) |
| Messages | Components V2 bot messages (`IS_COMPONENTS_V2`), app emoji | C | `/presence` slash command; long bios and later activities in Collapsibles |
| Emoji | Application Emojis: 2,000/app, 256 KiB, 128×128 | C | `statuscord assets emoji` CLI (dry-run default, never deletes) |

## 6. Technology decisions

| Decision | Choice | Why |
|---|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2 | One language for collector, API and renderers; strong typing for the shared model. |
| Gateway | discord.py ≥ 2.6 as transport + raw dispatch tap | Battle-tested connection management; raw payloads preserve fields discord.py does not model (`vr`, `embedded`, new activity fields). |
| Storage | SQLite (aiosqlite, WAL) via SQLAlchemy 2 | Zero-ops default; any async SQLAlchemy URL works (e.g. PostgreSQL). Startup creates missing tables including `profile_extras`; existing tables are not altered. |
| Real-time state | In-process by default; Redis/Valkey when API and collector run separately | No infrastructure unless scaling requires it. |
| Rendering | Jinja2 HTML/CSS as the single card implementation; SVG = same HTML in `<foreignObject>` with inlined images; PNG = headless Chromium or the native Takumi CLI (optional) | One layout source → consistent output; Chromium only in the `full` image. |
| Frontend | SvelteKit SPA (adapter-static) served by FastAPI | No Node server in production; public pages stay server-rendered for crawlers. |
| Deployment | Docker (slim / full), compose with optional Cloudflare Tunnel and split roles | Matches "self-hosted behind a reverse proxy". |

## 7. Risks and open items

* **Branding / look-and-feel (highest risk).** Discord's brand guidelines forbid imitating the look and feel of
  Discord's apps, explicitly including "presence icons" and color combinations, and names "confusingly similar"
  to Discord marks. A pixel-accurate Discord-style card theme and Discord-derived icons/badge artwork may
  conflict with this. Mitigations in place: unofficial/not-affiliated notices, no Discord logos, non-Discord
  themes are first-class, Discord artwork is referenced from Discord's CDN rather than redistributed. **Needs
  an owner decision and ideally legal review** (including the "Statuscord" name).
* **Encryption at rest** (Developer Terms §5(c)): SQLite is not encrypted by Statuscord; run on an encrypted
  volume. Documented in [`deployment.md`](deployment.md).
* **Privacy policy** (Developer Terms §5(a)) must be published before launch. The built-in `/privacy`
  page explains the app’s sharing controls; it does not cover an operator’s deployment-specific practices.
* **`APPLICATION_DEAUTHORIZED` webhook** (delete data when a user removes the app) — roadmap.
* **Manual verification required** (cannot be tested without a live bot/app): gateway collection end-to-end,
  `vr`/`embedded` reception, OAuth2 + PKCE + `guilds.join`, Component Embed rendering in real clients
  (desktop/web/iOS/Android, Embed Debugger), application emoji rendering inside component embeds, slash
  commands, emoji upload. See [`manual-verification.md`](manual-verification.md).

## 8. Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Presence collector, OAuth2 + consent, REST (Lanyard-compatible + native), WebSocket, KV, normalized model, privacy filter, rate limits, tests | **Implemented** (live Discord integration not yet verified) |
| 2 | Discord-style renderer, asset/badge/emoji registry, iframe, SVG/PNG cards, badge, widgets, Components V2 messages, Component Embeds, Open Graph/oEmbed | **Implemented** (renderer visuals verified locally; Discord-side rendering needs manual checks) |
| 3 | Dashboard, Card Studio, custom profile URLs, themes, widget arrangement, theme import/export | **Initial version** (SvelteKit SPA) |
| 4 | External presence providers (provider interface; `Presence.source`), SDKs (JS/Python), community theme sharing (signed, validated token sets), advanced dynamic layouts, `connections` display, deauthorization webhook, Alembic migrations, multi-instance rate limiting | Planned |
