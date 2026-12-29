# Statuscord API

Base URL: `STATUSCORD_API_URL` (e.g. `https://api.statuscord.com`). All JSON responses use Lanyard's envelope:

```json
{ "success": true, "data": { } }
{ "success": false, "error": { "code": "user_not_monitored", "message": "…" } }
```

Only users who **opted in** on the dashboard are visible; everyone else returns `404 user_not_monitored`.
Responses are already filtered by the user's visibility settings.

## REST

### `GET /v1/users/{user_id}` — Lanyard-compatible

Drop-in replacement for `https://api.lanyard.rest/v1/users/{user_id}`.

```json
{
  "success": true,
  "data": {
    "kv": { "location": "Taipei" },
    "spotify": { "track_id": "…", "timestamps": { "start": 1765800000000, "end": 1765800248000 },
                 "song": "Let Go", "artist": "Ark Patrol; Veronika Redd",
                 "album_art_url": "https://i.scdn.co/image/…", "album": "Let Go" },
    "discord_user": { "id": "…", "username": "phin", "avatar": "a_…", "discriminator": "0", "bot": false,
                      "global_name": "Phineas", "avatar_decoration_data": { "asset": "…", "sku_id": "…" },
                      "display_name": "Phineas", "public_flags": 4194368, "primary_guild": { "tag": "SC", "…": "…" } },
    "activities": [ { "type": 0, "name": "Visual Studio Code", "details": "…", "assets": { }, "timestamps": { } } ],
    "discord_status": "online",
    "active_on_discord_web": false,
    "active_on_discord_desktop": true,
    "active_on_discord_mobile": true,
    "active_on_discord_embedded": false,
    "active_on_discord_vr": false,
    "listening_to_spotify": true
  }
}
```

Differences from Lanyard are listed in [`research/reference-projects-and-licensing.md`](research/reference-projects-and-licensing.md)
and below: activities never include `secrets`; hidden fields are removed; `discord_user.display_name` follows
Discord's `global_name` (Statuscord display-name overrides only appear in native endpoints).

### `GET /v1/users/@me` — Lanyard-compatible

Same response as above for the owner of the API key sent in `Authorization` (see below). Without a valid key:
`401 no_permission`.

### Native endpoints (accept an ID, a slug or `@slug`)

| Endpoint | Data |
|---|---|
| `GET /v1/users/{ident}/snapshot` | `UserSnapshot` — `{user_id, slug, profile, presence, kv, generated_at, presence_known}` |
| `GET /v1/users/{ident}/presence` | `Presence` + `user_id`, `known` |
| `GET /v1/users/{ident}/profile` | `Profile` (badges carry `source` and `verified`; `sources` maps fields to `discord`/`derived`/`user`) |

`presence.platforms` maps each connected client (`desktop`, `mobile`, `web`, `vr`, and `embedded` when Discord
sends it) to **its own** status — e.g. `{"desktop": "dnd", "mobile": "online"}`.

### Key/value store (Lanyard-compatible)

Create an API key on the dashboard (it is shown once; creating a new key revokes the old one). Send it as
`Authorization: <key>` exactly like Lanyard (`Bearer <key>` is also accepted). Keys look like `sc_…`. Never put
the key in client-side code. `{id}` may be your user ID or `@me`.

| Request | Body | Success |
|---|---|---|
| `PUT /v1/users/{id}/kv/{key}` | the value as the raw request body (UTF-8; `Content-Type` ignored) | `204` |
| `PATCH /v1/users/{id}/kv` | JSON object whose values are all strings (merged into existing keys) | `204` |
| `DELETE /v1/users/{id}/kv/{key}` | — (never validated; deleting a missing key also succeeds) | `204` |

Limits and error messages are identical to Lanyard's (UTF-8 **bytes**, checked in this order):

| `error.code` | `error.message` |
|---|---|
| `kv_validation_failed` | `key must be 255 characters or less` |
| `kv_validation_failed` | `key must be alphanumeric (a-zA-Z0-9_)` |
| `kv_validation_failed` | `value must be a UTF-8 string` |
| `kv_validation_failed` | `value must be 30000 bytes or less` |
| `kv_validation_failed` | `request would exceed the key limit (512), please delete some keys first` |
| `invalid_kv_value` | `body must be an object` (PATCH body is not a JSON object) |
| `no_permission` (401) | `You do not have permission to access this resource` (missing/invalid key, or another user's `{id}`) |

Difference: Statuscord answers validation errors with **HTTP 400**; Lanyard answers them with 404 (a default in
its router, not a deliberate contract). The JSON bodies are the same.

KV changes are pushed to WebSocket subscribers as `PRESENCE_UPDATE`. KV can be hidden from public output with the
`kv` visibility switch.

### Link previews

* `GET /v1/users/{ident}/component-embed` — the raw Discord Component Embed payload `{"component": {…}}`
  (no envelope, `Content-Type: application/vnd.discord.component-embed+json`). Profile pages already inline the
  same payload in `<head>`; this endpoint exists for `<link rel="discord:component-embed">` use and debugging.
* `GET /oembed?url=https://statuscord.com/@name` — oEmbed JSON (author line + provider).

## WebSocket — `wss://api.statuscord.com/socket`

Statuscord follows what Lanyard's server actually does (its README is partly outdated — e.g. frames carry no `seq`).

| Op | Name | Direction | Payload |
|---|---|---|---|
| 0 | Event | server → client | `{"op":0,"t":"INIT_STATE"\|"PRESENCE_UPDATE","d":…}` |
| 1 | Hello | server → client | `{"op":1,"d":{"heartbeat_interval":30000}}` |
| 2 | Initialize | client → server | `{"op":2,"d":{"subscribe_to_id":"…"}}` or `{"op":2,"d":{"subscribe_to_ids":["…"]}}` |
| 3 | Heartbeat | client → server | `{"op":3}` every `heartbeat_interval` ms; no acknowledgement |
| 4 | Unsubscribe | client → server | `{"op":4,"d":{"unsubscribe_from_id":"…"}}`, `unsubscribe_from_ids: […]` or `unsubscribe_from_all: true`; unknown shapes are ignored |

* `subscribe_to_id`: `INIT_STATE.d` is the presence, or `{}` if the user is unknown or not public.
* `subscribe_to_ids`: `INIT_STATE.d` maps `user_id → presence`; unknown and non-public users are omitted.
* Op 2 may be sent again at any time. Each Initialize adds subscriptions and receives its own `INIT_STATE` for
  the IDs it named.
* `PRESENCE_UPDATE.d` is one presence object; identify the user by `d.discord_user.id` (as Lanyard clients do).
  Connections that used `subscribe_to_ids` additionally get a top-level `d.user_id`.
* KV changes and consent changes are also delivered as `PRESENCE_UPDATE`. When a user withdraws consent,
  subscribers receive one final offline update and nothing afterwards.
* The server closes the connection after **60 s without any client frame** (Lanyard's behavior). Sending op 3
  every 30 s is enough.
* `?compression=zlib_json`: every server message is an independent zlib stream in a binary frame.
* `?format=statuscord` *(extension)*: native `UserSnapshot` objects instead of Lanyard data; events then carry a
  per-connection `seq`.
* `subscribe_to_all` is **not** supported: Statuscord does not offer a firehose of every user (privacy).

Close codes:

| Code | Reason | Cause |
|---|---|---|
| 4004 | `unknown_opcode` | `op` missing or not 2/3/4 (Lanyard) |
| 4005 | `requires_data_object` | op 2 without a non-empty `d` object (Lanyard) |
| 4006 | `invalid_payload` | not a JSON object; op 2 `d` without a known key; `subscribe_to_ids` not a list (Lanyard) |
| 4008 | `idle_timeout` | 60 s without client frames (Lanyard closes with 1002 here) |
| 4009 | `too_many_connections` | too many sockets from one IP |
| 4010 | `subscribe_to_all_unsupported` | `{"subscribe_to_all": true}` |
| 4011 | `too_many_subscriptions` | more than `STATUSCORD_WEBSOCKET_MAX_SUBSCRIPTIONS` IDs on one socket |
| 4012 | `payload_too_large` | client frame larger than 64 KiB |

## Dashboard API (`/api/me`, cookie session)

Writes require the `X-CSRF-Token` header from `GET /api/me`. See [`dashboard.md`](dashboard.md).

| Request | Purpose |
|---|---|
| `GET /api/me` | account, settings, links, themes, widgets, CSRF token |
| `PUT /api/me/publication` | `{"public": true, "acknowledge": true}` — explicit consent (records version) |
| `PUT /api/me/visibility` | field visibility switches |
| `PUT /api/me/profile` | user-provided profile fields (bio, pronouns, colors, links, self-declared badges) |
| `PUT /api/me/profile-import` | replace selected, user-supplied fields for the signed-in account |
| `DELETE /api/me/profile-import` | forget imported fields only |
| `POST /api/me/component-preview` | private, non-persistent preview with budget diagnostics |
| `PUT /api/me/component-layout` | replace Discord preview layout |
| `PUT /api/me/card` | card/theme configuration |
| `PUT /api/me/slug` | custom profile URL |
| `POST`/`DELETE /api/me/api-key` | create (shown once) / revoke API key |
| `GET /api/me/export` | data export |
| `DELETE /api/me` | delete everything |
| `POST /api/me/preview` | render a draft card (Studio) |

## Rate limits

Per client IP, sliding 60 s windows: API 120, KV 60, render 30, auth 20, dashboard 240 (configurable).
Requests from Discord's unfurler (`Discordbot` user agent) use a separate 300/min budget. `429` responses carry
`Retry-After`.

### Profile import and link layout

Dashboard writes and private previews require same-origin session + CSRF. Use `application/json`.
Profile import accepts versions 1 and 2. Link layouts remain version 1. No extra or duplicate keys.
`400` invalid data or mismatched account, `413` oversized,
`415` wrong content type. `GET /api/me` and the account export include `profile_import` and
`component_layout`. Both PUTs replace their section, not the other settings.

`PUT /api/me/profile-import`, up to 96 KiB. Example with fictional data (use your own account ID):

```json
{
  "version": 2,
  "user_id": "123456789012345678",
  "profile": {
    "id": "123456789012345678",
    "bio": "**First line**\nSecond line",
    "pronouns": "they/them",
    "theme_colors": [2894892, 4442020]
  },
  "badges": [
    {"id":"future:demo","name":"Sample","displayed":true,"earned":true,
     "tier":2,"progress":3,"target":5}
  ],
  "profile_effect": {"type":"profile_effect","id":"example","sku_id":"123"},
  "connections": [{"type":"github","name":"example","url":"https://github.com/example"}]
}
```

Supply at least one selected field. `user_id` or `profile.id` must identify the signed-in Discord
account; if supplied, both must match. Version 1 still accepts top-level `bio`, `pronouns`,
`theme_colors`, `cosmetics` and `connected_accounts` instead of the version 2 sections.

- `profile`: bio ≤400 characters, pronouns ≤40, two 24-bit theme colors, accent color, identity and
  avatar/banner hashes and CDN references. `appearance.display_name_styles` stores font, effect and colors.
  `clan_badge` describes the equipped guild tag. Imported names never override OAuth identity.
- `badges`: ≤256 distinct IDs. Badge details can include a name, description, category, hash (`icon`),
  `icon_url`, `simple_icon`, `artwork`, `link`, `rarity`, dates, progression and ≤64 `milestones`.
  `nitro` and `boost` support `since`, `tier`, `unlocked_at`, `next_unlocked_at`, `progress`, `target`,
  `unit` and `milestone_text`. Dates are ISO strings. Undisplayed and unearned records are private.
- Equipped `avatar_decoration`, `nameplate`, `profile_effect`, `profile_frame` and ≤32 other
  `collectibles` retain identifiers, label and artwork metadata. Include `type` for each other
  collectible and at least one of `id`, `sku_id`, `product_id`, `item_id`, `asset` for each item.
  Effects can include up to 32 `effects` and a `still` image (`{src}`). Frames can include
  `inner_width`, `overflow_top`, `overflow_bottom`, `overflow_horizontal` and up to 16 `layers`
  with `src`, `type` (`staple`, `rail`, `border`), optional `order` (`front`, `back`),
  `anchor` (`top`, `bottom`, `center`) and boolean `responsive`.
  The public `cosmetics` projection resolves visible frame and effect SKUs automatically, including
  previously saved imports. It preserves `store_listing_id`, frame layer `id`, `static_frame_src`,
  `reduced_motion_src` and `thumbnail_preview_src` when supplied by Discord. Visibility flags
  `profile_frame` and `profile_effect` are independent of `nameplate`.
- ≤32 `connections` (`type`, `name`, optional public `id` and canonical profile `url`); ≤8
  `links` (`label`, HTTPS `url`, optional Unicode `emoji`). A supplied connection URL must agree
  with the server's service-specific public URL builder.
- `generated_at`, `source`, `assets` (≤512) and `badge_directory` (including ≤512 catalog records)
  are private reference data. `badge_directory.displayed_ids` controls order and visibility of
  submitted badges, never ownership. The API
  never downloads an asset at a submitted URL. Images use server-built CDN URLs or the bundled catalog.

[Source, precedence and privacy](profile-import.md) · [validation models](../src/statuscord/models/customization.py).

`PUT /api/me/component-layout` and `POST /api/me/component-preview` take the same payload, up to 24 KiB.
`{"version":1}` resets to the default preset. Example:

```json
{
  "version": 1,
  "modules": ["banner","identity","platforms","badges","bio","custom_status","activities","markdown","links","connections"],
  "avatar": true, "accent_color": null, "max_badges": 6, "max_activities": 3,
  "badges": null, "activities": null, "markdown": "**Hello**", "profile_links": true,
  "links": [{"label":"Site","url":"https://example.org/","emoji":"🌱"}],
  "connection_icons_only": false, "overflow_menu": false
}
```

Each enabled module appears once in order. Selection `null` follows the visible profile, `[]` selects
none, otherwise provide ordered IDs from the preview's `badges` and `activities` options. Counts:
0–6 badges (older limits up to 32 are capped at six) and 0–10 activities. Up to 1,000 Markdown characters, four custom links. The `connections` module (last by
default) renders connected accounts as link buttons with their `brand_<type>` Application Emoji. The URL is
built from fixed per-service templates, so arbitrary links are impossible. Accounts without a derivable public
URL (for example PlayStation, or Steam without its public ID) are listed on one small text line instead.
`connection_icons_only: true` drops the label from buttons that have a brand emoji (accounts without one keep
"Service: name"); labelled buttons also shrink to icon-only before accounts are dropped to fit. The built-in
Discord button has no text label and carries the `brand_discord` Application Emoji (registry entry, else Statuscord's
`1582700814500102294`) when application emoji are enabled.
`overflow_menu: true` merges link and account buttons into one row that ends in an Overflow Menu. The Discord
button and the first links stay buttons; accounts and any links that don't fit move into the menu, which holds
up to eight items. Module order decides who gets them. With more than eight accounts, the first ones stay
buttons if the row has room. There is no menu when it would hold only one item.
`connection_icons_only` applies to account buttons, not to menu items, which need a label. When space is tight,
buttons drop their label and menu items drop their emoji (reading "Service: name") before any account is left
out. The menu is off by default because, in link previews, it doesn't open in Discord for iOS before 359.1 or
Android before 359.24.
Hiding `links` in visibility settings also hides connected accounts. The preview returns
`layout`, `payload` (null for Open Graph fallback), options and `budget` (serialized bytes, components,
gallery items, text length and reduced/omitted module names). Only the resulting Component Embed, not
hidden settings, goes to Discord. See [packing rules](rendering.md#component-link-layout).
