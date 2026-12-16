# Reference projects, the Lanyard contract, and licensing (research notes)

- **Date:** 2026-12-16
- **Scope:** (A) the Lanyard REST, WebSocket and KV contract, (B) prior-art card renderers, (C) where the platform icons come from and how they are licensed, (D) how to handle Discord-originated assets in a GPL repository.
- **Method:**
  - Read-only source review at the pinned commits listed below. Repositories were cloned to `D:\tmp\statuscord-ref\`; nothing from them was executed.
  - Live probes against `api.lanyard.rest` over REST and WebSocket, using small scripts written for this research. The only user ID sent was the README's own example ID `94490510688792576`, plus the invalid ID `1`.
  - GitHub API and GitHub code search.
  - Official Discord documentation and policy pages.
- **Evidence tags used below:**
  - **[src]** verified in source at the pinned commit
  - **[live]** observed against production on 2026-12-16
  - **[doc]** official documentation
  - **[3p]** a third party's claim, not verified independently
  - **[inf]** my inference
  - **[unk]** unknown
- **Not legal advice.** Section D is a risk assessment based on Discord's published terms.

## Pinned sources

| Project | Repository | Commit / version | License (as published) |
|---|---|---|---|
| Lanyard | https://github.com/Phineas/lanyard | `5f22e15058fc51a08416fd3ca308e3699618e49c` (2026-12-01) | MIT (`LICENSE` L1-3, "Copyright (c) 2021 Phineas Walton") |
| Discord-PULSE | https://github.com/LienThuan04/Discord-PULSE | `ef7380634878c3b25d2c71109de359ac24761807` (2026-12-08) | MIT (`LICENSE`, `package.json` L7) |
| discord-profile-card | https://github.com/Nopalinto/discord-profile-card | `159c38406f1f5e632345ef559829c43b0cce4ad1` (2026-10-11) | **none** (no LICENSE in history, no `license` field, GitHub API `license: null`) |
| lanyard-profile-readme | https://github.com/cnrad/lanyard-profile-readme | `203a5d7c48f5c10b0f7da87061273b276f8563ac` (2026-03-28) | **none** (no LICENSE in history, GitHub API 404 for `/license`) |
| Vencord | https://github.com/Vendicated/Vencord | `a27255465f7c22389c6347a666dce4d70153e520` (main as of 2026-12-16) | GPL-3.0-or-later (`package.json` L10; file headers) |
| discord-api-docs | https://github.com/discord/discord-api-docs | `b8ab462b1d445a80e7a6235f0ad1a783dc276d25` | n/a (official docs) |
| Material Design Icons | https://github.com/google/material-design-icons | `10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7` | Apache-2.0 |
| use-lanyard (the client the README recommends) | https://github.com/alii/use-lanyard | `52538ffa029d1572e408a00efe0688b3179408a4` | MIT; wire logic lives in npm `@prequist/lanyard@2.0.0` |
| websock_adapter (Lanyard dependency) | https://github.com/phoenixframework/websock_adapter | tag `0.6.0` (locked in Lanyard `mix.lock`) | n/a |

URL shorthand used below:

| Prefix | Base URL |
|---|---|
| `LAN:` | `https://github.com/Phineas/lanyard/blob/5f22e15058fc51a08416fd3ca308e3699618e49c/` |
| `VC:` | `https://github.com/Vendicated/Vencord/blob/a27255465f7c22389c6347a666dce4d70153e520/` |
| `PULSE:` | `https://github.com/LienThuan04/Discord-PULSE/blob/ef7380634878c3b25d2c71109de359ac24761807/` |
| `DPC:` | `https://github.com/Nopalinto/discord-profile-card/blob/159c38406f1f5e632345ef559829c43b0cce4ad1/` |
| `LPR:` | `https://github.com/cnrad/lanyard-profile-readme/blob/203a5d7c48f5c10b0f7da87061273b276f8563ac/` |
| `DDOCS:` | `https://github.com/discord/discord-api-docs/blob/b8ab462b1d445a80e7a6235f0ad1a783dc276d25/` |
| `MDI:` | `https://github.com/google/material-design-icons/blob/10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7/` |

Append `path#Lx-Ly` to a prefix to get a full link.

---

## 0. Executive summary

1. **Lanyard's real contract has moved past its README** [src, live].
   - The presence object has 11 keys: `discord_user`, `discord_status`, `active_on_discord_web`, `active_on_discord_desktop`, `active_on_discord_mobile`, `active_on_discord_embedded`, `active_on_discord_vr`, `listening_to_spotify`, `spotify`, `activities`, `kv`.
   - WebSocket frames carry **no `seq`** and the server never acknowledges heartbeats.
   - KV validation errors are returned as **HTTP 404**.
   - Bot commands are now slash commands. The old `.` prefix still works, but only in DMs.
2. **`discord_user` is passed through unchanged** from Discord's gateway guild-member `user` object.
   - Keys seen live: `avatar, avatar_decoration_data, bot, collectibles, discriminator, display_name, display_name_styles, global_name, id, primary_guild, public_flags, username`.
   - Lanyard has **no** bio, banner, pronouns, profile effects, frames, or full badge list.
3. **WebSocket behavior** [src, live]:
   - Opcodes: 0 Event, 1 Hello (`{"heartbeat_interval":30000}`), 2 Initialize, 3 Heartbeat, 4 Unsubscribe.
   - Close codes: 4004 `unknown_opcode`, 4005 `requires_data_object`, 4006 `invalid_payload`.
   - The server closes after **60 s without client data** (observed close code 1002).
   - `?compression=zlib_json` sends every server message as an independent zlib-wrapped binary frame.
   - Op 2 can be sent repeatedly on one connection. The client `use-lanyard` depends on this.
4. **KV** [src]:
   - Keys look like `lnyd_` followed by 32 hex characters. They are sent as a raw `Authorization: <key>` header (no `Bearer`).
   - Endpoints: `PUT /v1/users/:id|@me/kv/:key` (raw body), `PATCH /v1/users/:id|@me/kv` (JSON object of strings), `DELETE /v1/users/:id|@me/kv/:key`. All return `204`.
   - Limits: key `^[a-zA-Z0-9_]*$` up to 255 bytes, value valid UTF-8 up to 30,000 bytes, at most 512 keys.
5. **Reference projects:**
   - **Discord-PULSE** (MIT) is the most sophisticated renderer: SVG with `foreignObject`, two-pass base64 inlining, and an SSRF-hardened fetcher. It takes profile extras from the **unofficial `dcdn.dstn.to` mirror** and undocumented Discord endpoints, and it **commits Discord CDN artwork** as test fixtures.
   - **discord-profile-card** has **no license**, so it is all rights reserved. It renders PNG through `@vercel/og` (Satori and Resvg), polls Lanyard, dstn and Lantern every 2 s from each embed, sends a browser-like User-Agent, and ships CSS copied from Discord's client.
   - **cnrad/lanyard-profile-readme** has **no license**. It is the canonical `foreignObject` + base64 SVG prior art, and it hard-codes Discord badge PNGs as base64 strings.
6. **Icon provenance:**
   - **Web** = Google Material Icons "public" (Apache-2.0).
   - **Embedded/console** = Google Material Symbols Outlined "sports_esports", FILL 1, cropped and scaled by ×0.03 (Apache-2.0).
   - **Desktop** = Discord's own client "Monitor" icon (Discord property).
   - Vencord's **mobile** icon (`viewBox="0 0 1000 1500"`) is Discord's mobile-status mask geometry, and its **VR** icon is Discord's `VrHeadsetIcon`. Both are Discord property.
   - All three of the owner's paths are byte-identical to Vencord's.
7. **Asset policy recommendation:**
   - Keep all Discord artwork (badges, decorations, nameplates, effects, guild-tag badges, Discord UI icons and masks, Discord CSS, gg sans) **out of git**.
   - Commit only identifiers, hashes and URL templates.
   - Fetch from Discord's CDN at render time, inline per request, cache ephemerally with TTLs, and purge on opt-out.
   - Attribute Discord and add a non-affiliation notice.
   - Replace Discord-derived icons with Apache-2.0 Material Symbols.
   - Do not use user tokens or third-party profile mirrors by default.

---

## A. Lanyard (Phineas/lanyard)

### A.1 License, language, architecture

- **License:** MIT [src: `LAN:LICENSE#L1-L3`].
- **Language and stack:** Elixir (`elixir: "~> 1.19"`) [src: `LAN:mix.exs#L8`].
  - Dependencies [src: `LAN:mix.exs#L23-L38`]: `plug`, `bandit` (HTTP server), `websock_adapter`, `websocket_client` (Discord gateway client), `jason`, `gen_registry`, `corsica` (CORS), `manifold` (fan-out), `finch` (HTTP client), `redix` (Redis), `prometheus_ex`.
  - Locked versions [src: `LAN:mix.lock`]: bandit 1.12.4, websock_adapter 0.6.0, corsica 2.1.3, redix 1.6.0.
  - Docker image `elixir:1.19-alpine` [src: `LAN:Dockerfile#L1-L29`].
- **Hosting (observation):** production responses carry `Server: railway-hikari` and `x-railway-*` headers, so the API runs on Railway [live].
- **Size:** `GET /` reported `monitored_user_count: 39548` on 2026-12-16 [live].
- **Repository created:** 2021-03-10 [GitHub API].

**Supervision tree** [src: `LAN:lib/lanyard.ex#L4-L22`]:
- ETS tables `:cached_presences` and `:global_subscribers`, plus `:slash_commands` from `CommandCache.init`.
- Finch pool.
- `GenRegistry` of `Lanyard.Presence` GenServers.
- Metrics.
- Redis client.
- `Lanyard.DiscordBot`, which supervises the gateway client.
- Bandit serving `Lanyard.Api.Router` on `PORT` (default 4001) [src: `LAN:config/runtime.exs#L5`].

**How presences are collected** [src: `LAN:lib/gateway/client.ex`]:
- **Connection:** the gateway URL is `wss://gateway.discord.gg/?v=10&encoding=json` (L22-L32). The client supports resume (L65-L74, L369-L380).
- **Intents:** `guilds` (1<<0), `guild_members` (1<<1), `guild_presences` (1<<8), `guild_messages` (1<<9), `direct_messages` (1<<12), giving mask 4867 (L12-L20). The README asks self-hosters to enable the privileged *Presence* and *Server Members* intents [src: `LAN:README.md#L391-L394`].
- **Identify:** sends `large_threshold: 250` and `compress: false`. The bot's own status comes from `BOT_PRESENCE` and `BOT_PRESENCE_TYPE` (L382-L409).
- **`GUILD_CREATE`:** creates presences for the members included, then sends op 8 *Request Guild Members* `{guild_id, limit: 0, query: "", presences: true}` because "The Lanyard guild is above the large_threshold" (L293-L308).
- **`GUILD_MEMBERS_CHUNK`:** for each member, `GenRegistry.lookup_or_start(Lanyard.Presence, user_id, [%{user_id, discord_presence, discord_user: member["user"]}])` (L359-L363, L417-L434).
- **`GUILD_MEMBER_ADD`:** op 8 for that single user with `presences: true` (L321-L335).
- **`PRESENCE_UPDATE`:** replaces `discord_presence` with the whole payload (L310-L319).
- **`GUILD_MEMBER_UPDATE`:** replaces `discord_user` with `payload.data["user"]` (L337-L346).
- **`GUILD_MEMBER_REMOVE`:** stops the user's GenServer and deletes the ETS cache entry (L348-L357).

**How monitored users are determined:**
- A user counts as monitored when a `Lanyard.Presence` process exists for them (`monitored?/1`) [src: `LAN:lib/presence/presence.ex#L186`].
- That process exists exactly while the user is a member of a guild the bot is in. **There is no guild-ID filter** in the code [src, client.ex above]. On the hosted bot this means "join the Lanyard Discord server" [src: `LAN:README.md#L9-L11`].
- Invites seen:
  - `discord.gg/UrXF2cfJ7F` (README)
  - `https://discord.gg/lanyard` (`GET /`)
  - `https://discord.gg/WScAm7vNGF` (`GET /discord`)

  All three are presumably the same server [live, inf].

**How presences are stored:**
- **Per-user GenServer state:** `user_id, discord_user, discord_presence, kv, subscriber_pids, refmap` [src: `LAN:lib/presence/presence.ex#L29-L35`]. On start it loads KV with `HGETALL lanyard_kv:<id>` (L41-L42), builds the pretty presence, attaches all global subscribers and pushes them a `PRESENCE_UPDATE` (L44-L76).
- **ETS `:cached_presences`:** holds the last built pretty presence per user ID (L263). REST reads it first (L210-L228).
- **ETS `:global_subscribers`:** one row per socket pid that used `subscribe_to_all` [src: `LAN:lib/socket/socket_handler.ex#L76`, `#L178-L180`].
- **Redis** [src: `LAN:lib/connectivity/redis.ex`, `LAN:lib/bot/commands/api_key.ex#L48-L60`]:
  - `lanyard_kv:<user_id>` is a hash holding the KV store.
  - `api_key:<key>` maps to a user ID.
  - `user_api_key:<user_id>` maps to the key.
  - The pub/sub channel `lanyard:global_sync` carries `{node_id, user_id, diff}`. `Presence.sync` publishes KV diffs to other nodes, and a node ignores its own messages (`node_id = :erlang.phash2(node())`) [src: `LAN:lib/presence/presence.ex#L283-L309`, `LAN:lib/connectivity/redis.ex#L26-L58`].
- **Multi-node behavior** [src: `LAN:lib/lanyard.ex#L24-L41`, `LAN:lib/gateway/client.ex#L260-L291`]: `BOT_IDEMPOTENCY_ENV_KEY` (`is_idempotent?`) decides which node registers slash commands and answers commands. Each node runs its own gateway session [inf].

**How presences are distributed:**
- **REST:** Plug router on Bandit [src: `LAN:lib/api/router.ex`].
- **WebSocket:** `WebSockAdapter.upgrade(Lanyard.SocketHandler, params, timeout: 60_000)` [src: `LAN:lib/api/router.ex#L88-L107`].
- **Fan-out:** every sync sends `Manifold.send(subscriber_pids, {:remote_send, %{op: 0, t: "PRESENCE_UPDATE", d: pretty_presence}})` [src: `LAN:lib/presence/presence.ex#L131-L170`].

```
Discord Gateway v10 ──(GUILD_CREATE / MEMBERS_CHUNK / PRESENCE_UPDATE / MEMBER_UPDATE)──► Gateway.Client
      │ per user: GenRegistry → Lanyard.Presence GenServer (state + subscriber pids)
      │                └─ build_pretty_presence → ETS :cached_presences
      ├─► REST  GET /v1/users/:id  (ETS hit, else GenServer call)
      ├─► WS    Manifold fan-out of {op:0,t:"PRESENCE_UPDATE"} to subscriber pids
      └─ Redis  KV hash + API keys + pub/sub lanyard:global_sync (KV diffs between nodes)
```

### A.2 REST API

#### A.2.1 Endpoints

| Method and path | Auth | Success | Errors | Source |
|---|---|---|---|---|
| `GET /` | – | `200 {"success":true,"data":{"info":"Lanyard provides Discord presences as an API and WebSocket. Find out more here: https://github.com/Phineas/lanyard","monitored_user_count":<int>,"discord_invite":"https://discord.gg/lanyard"}}` | – | `LAN:lib/api/router.ex#L77-L86` [live] |
| `GET /v1/users/:user_id` | none | `200` presence | `404 user_not_monitored` | `LAN:lib/api/routes/v1/users.ex#L27-L31` [live] |
| `GET /v1/users/@me` | `Authorization: <api key>` | `200` presence of the key owner | `401 no_permission`, `404 user_not_monitored` | `users.ex#L11-L25` [live 401] |
| `PUT /v1/users/:id/kv/:key` | API key; `:id` is the owner's ID or `@me` | `204` (empty body) | `401 no_permission`, `404 kv_validation_failed` | `users.ex#L58-L76` [live 401] |
| `PATCH /v1/users/:id/kv` | same | `204` | `401`, `404 kv_validation_failed`, `404 invalid_kv_value` | `users.ex#L33-L56` [live 401] |
| `DELETE /v1/users/:id/kv/:key` | same | `204`, also for keys that do not exist | `401` | `users.ex#L78-L89` [live 401] |
| `GET /socket` | – | `101` WebSocket upgrade | `400 upgrade_failed` "Request failed to upgrade" | `router.ex#L88-L107` [live] |
| `GET /:user_id.(png\|gif\|webp\|jpg\|jpeg)` | – | proxied avatar bytes with Discord's headers | `404 user_not_monitored`, `404 not_found`, `502 upstream_error` | `router.ex#L113-L123`, `LAN:lib/api/routes/quicklinks/discord_cdn.ex` [live] |
| `GET /discord` | – | `302 Location: https://discord.gg/WScAm7vNGF` | – | `LAN:lib/api/routes/discord.ex#L8-L11` [live] |
| `GET /metrics` | **none (public)** | `200` Prometheus text | – | `router.ex#L111` [live] |
| `OPTIONS *` | – | CORS preflight answered by Corsica (`200` observed); router fallback is `204` | – | `router.ex#L15-L20`, `#L125-L128` [live] |
| anything else | – | – | `404 not_found` "Route does not exist" | `LAN:lib/api/util.ex#L54-L57` [live] |

There is **no** GET endpoint for KV alone: `GET /v1/users/:id/kv` returns `404 not_found` [live]. Read KV from the presence's `kv` field.

The access check is the same for all three KV write routes and for `@me` [src: `users.ex#L95-L110`]:
- The `Authorization` header holds the raw key. Empty means no key [src: `LAN:lib/api/util.ex#L11-L18`].
- The key must resolve through `api_key:<key>`.
- The path `:id` must be `@me` or equal the resolved user ID.
- The user must currently be monitored. This was added on 2026-11-04 in commit `eb1130a112a664ba8fa60f5dacf28b6a1709782b`.
- `@me` for KV routes was added on 2026-07-08 in commit `85c7c5584efa920a05ed72059b728adc039696c5`.

#### A.2.2 `GET /v1/users/:user_id` response

**Envelope:** `{"success": true, "data": <presence>}` with `Content-Type: application/json; charset=utf-8` [src: `LAN:lib/api/util.ex#L26-L31`; live].

**Presence struct.** This is the authoritative field list and default values [src: `LAN:lib/presence/presence.ex#L6-L19`]:

```elixir
defmodule Lanyard.Presence.PrettyPresence do
  @derive Jason.Encoder
  defstruct discord_user: %{},
            discord_status: "offline",
            active_on_discord_web: false,
            active_on_discord_desktop: false,
            active_on_discord_mobile: false,
            active_on_discord_embedded: false,
            active_on_discord_vr: false,
            listening_to_spotify: false,
            spotify: nil,
            activities: [],
            kv: %{}
end
```

**How each field is derived** [src: `LAN:lib/presence/presence.ex#L230-L266`]:

| Field | Type | Derivation |
|---|---|---|
| `discord_user` | object | Raw Discord `user` object from the guild-member payload, passed through unmodified (see A.2.3). |
| `discord_status` | `"online" \| "idle" \| "dnd" \| "offline"` | `discord_presence["status"]`. Defaults to `"offline"` when Lanyard has no presence for the user yet (for example, offline at chunk time). |
| `active_on_discord_web` / `_desktop` / `_mobile` / `_embedded` / `_vr` | bool | `Map.has_key?(discord_presence["client_status"], "web"\|"desktop"\|"mobile"\|"embedded"\|"vr")` (L246-L250). `web` was added 2021-08-18 (`ae969d6`), `embedded` 2025-04-30 (`c4f3d88`), `vr` 2026-03-03 (`6d4dcf6`). |
| `listening_to_spotify` | bool | `true` when some activity has `id == "spotify:1"` (config `discord_spotify_activity_id`) [src: `LAN:config/config.exs#L3-L4`]. |
| `spotify` | object or `null` | Built from that activity (table below). |
| `activities` | array | Raw `discord_presence["activities"]` with two normalizations: an integer `application_id` becomes a string, and an integer `emoji.id` becomes a string [src: `LAN:lib/presence/activity.ex#L1-L22`]. |
| `kv` | `{string: string}` | Redis hash `lanyard_kv:<id>`. Always an object, possibly empty. |

When Lanyard has no presence for the user, only `discord_user` and `kv` come from data. Every other field keeps the default above: `"offline"`, all `false`, `spotify: null`, `activities: []` (L256-L261).

**`spotify` object.** Built by `Lanyard.Presence.Spotify.build_pretty_spotify/1` [src: `LAN:lib/presence/spotify.ex#L1-L33`]:

| Field | Source in the Spotify activity |
|---|---|
| `track_id` | `sync_id` if it is a string, else `null` |
| `artist` | `state` |
| `song` | `details` |
| `album` | `assets.large_text`, else `null` |
| `album_art_url` | `"https://i.scdn.co/image/" <> id`, where `assets.large_image` is `"spotify:<id>"` (split on `:` into exactly 2 parts); else `null` |
| `timestamps` | the activity's `timestamps` object as-is (`{start, end}` in ms), or `null` |

**Exact README example.** This is historic: it predates `active_on_discord_web`, `_embedded` and `_vr` [src: `LAN:README.md#L85-L160`]:

```js
{
  "success": true,
  "data": {
    "active_on_discord_mobile": false,
    "active_on_discord_desktop": true,
    "listening_to_spotify": true,
    // Lanyard KV
    "kv": {
      "location": "Los Angeles, CA"
    },
    // Below is a custom crafted "spotify" object, which will be null if listening_to_spotify is false
    "spotify": {
      "track_id": "3kdlVcMVsSkbsUy8eQcBjI",
      "timestamps": {
        "start": 1615529820677,
        "end": 1615530068733
      },
      "song": "Let Go",
      "artist": "Ark Patrol; Veronika Redd",
      "album_art_url": "https://i.scdn.co/image/ab67616d0000b27364840995fe43bb2ec73a241d",
      "album": "Let Go"
    },
    "discord_user": {
      "username": "Phineas",
      "public_flags": 131584,
      "id": "94490510688792576",
      "discriminator": "0001",
      "avatar": "a_7484f82375f47a487f41650f36d30318"
    },
    "discord_status": "online",
    // activities contains the plain Discord activities array that gets sent down with presences
    "activities": [
      {
        "type": 2,
        "timestamps": {
          "start": 1615529820677,
          "end": 1615530068733
        },
        "sync_id": "3kdlVcMVsSkbsUy8eQcBjI",
        "state": "Ark Patrol; Veronika Redd",
        "session_id": "140ecdfb976bdbf29d4452d492e551c7",
        "party": {
          "id": "spotify:94490510688792576"
        },
        "name": "Spotify",
        "id": "spotify:1",
        "flags": 48,
        "details": "Let Go",
        "created_at": 1615529838051,
        "assets": {
          "large_text": "Let Go",
          "large_image": "spotify:ab67616d0000b27364840995fe43bb2ec73a241d"
        }
      },
      {
        "type": 0,
        "timestamps": {
          "start": 1615438153941
        },
        "state": "Workspace: lanyard",
        "name": "Visual Studio Code",
        "id": "66b84f5317e9de6c",
        "details": "Editing README.md",
        "created_at": 1615529838050,
        "assets": {
          "small_text": "Visual Studio Code",
          "small_image": "565945770067623946",
          "large_text": "Editing a MARKDOWN file",
          "large_image": "565945077491433494"
        },
        "application_id": "383226320970055681"
      }
    ]
  }
}
```

**Current live response** for the README's example user, captured 2026-12-16 05:38 UTC [live]. KV values are elided; key order is exactly as sent:

```json
{
  "data": {
    "kv": { "location": "…", "lyrics": "…", "test": "…", "waifu": "…" },
    "discord_user": {
      "avatar": "6b8c6a21ee4e549695f20c51036642e2",
      "avatar_decoration_data": null,
      "bot": false,
      "collectibles": null,
      "discriminator": "0",
      "display_name": "Phineas",
      "display_name_styles": null,
      "global_name": "Phineas",
      "id": "94490510688792576",
      "primary_guild": null,
      "public_flags": 131584,
      "username": "phin"
    },
    "activities": [],
    "discord_status": "dnd",
    "active_on_discord_web": false,
    "active_on_discord_desktop": true,
    "active_on_discord_mobile": false,
    "active_on_discord_embedded": false,
    "active_on_discord_vr": false,
    "listening_to_spotify": false,
    "spotify": null
  },
  "success": true
}
```

JSON key order is not guaranteed. Lanyard encodes Elixir maps and structs; clients must not depend on order [inf].

#### A.2.3 `discord_user` (passthrough)

Lanyard stores `member["user"]` from `GUILD_CREATE` and `GUILD_MEMBERS_CHUNK`, and replaces it on `GUILD_MEMBER_UPDATE` [src: client.ex L424-L428, L342]. It never takes the user from `PRESENCE_UPDATE`. Discord documents that the user object in that event "can be partial, the only field which must be sent is the `id` field" [doc: `DDOCS:developers/events/gateway-events.mdx#L1251-L1253`].

Fields to expect:
- **Documented** [doc: `DDOCS:developers/resources/user.mdx#L30-L56`]: `id`, `username`, `discriminator`, `global_name`, `avatar`, `bot?`, `public_flags?`, `avatar_decoration_data? {asset, sku_id}`, `collectibles? {nameplate? {sku_id, asset, label, palette}}`, `primary_guild? {identity_guild_id, identity_enabled, tag, badge}`. For the nested structures see L128-L172.
- **Observed live but undocumented:** `display_name`, `display_name_styles` [live].
- Third-party type definitions additionally model:
  - `display_name_styles: {font_id, effect_id, colors[]}` and `expires_at` on decorations and nameplates [3p: `PULSE:src/lib/lanyard/schema.ts#L12-L17`];
  - the deprecated `clan` alongside `primary_guild` [3p: `@prequist/lanyard@2.0.0` `dist/index.d.ts` L123-L174].

#### A.2.4 Error envelope, codes and HTTP statuses

The error envelope is `{"success": false, "error": {"code": "<string>", "message": "<string>"}}` [src: `LAN:lib/api/util.ex#L38-L52`]. On the wire the key order is `{"error":{...},"success":false}` [live].

**Quirk:** `respond(conn, {:error, code, reason})` without an explicit HTTP code **defaults to 404** [src: `util.ex#L33-L36`]. That is why KV validation errors come back as 404.

| `code` | HTTP | `message` (exact) | Source |
|---|---|---|---|
| `user_not_monitored` | 404 | `User is not being monitored by Lanyard` | `LAN:lib/presence/presence.ex#L201-L203` [live] |
| `not_found` | 404 | `Route does not exist` | `util.ex#L54-L57` [live] |
| `no_permission` | 401 | `You do not have permission to access this resource` | `util.ex#L59-L65` [live] |
| `kv_validation_failed` | **404** | one of the KV messages in A.4.3 | `users.ex#L46`, `#L70` [src] |
| `invalid_kv_value` | **404** | `body must be an object` (invalid JSON, or JSON that is not an object, in PATCH) | `users.ex#L48-L51` [src] |
| `upgrade_failed` | 400 | `Request failed to upgrade` | `router.ex#L95-L101` [live] |
| `upstream_error` | 502 | `Failed to fetch avatar from Discord CDN` | `discord_cdn.ex#L42-L48` [src] |
| (exception) | status of the conn | plain text `Internal Server Error` | `router.ex#L70-L75` [src] |

#### A.2.5 CORS, caching and rate limits

- **CORS:** `Corsica` with `origins: "*", max_age: 600, allow_methods: :all, allow_headers: :all` [src: `router.ex#L15-L20`]. Observed `access-control-allow-origin: *`. A preflight echoes the requested method and headers with `access-control-max-age: 600` [live].
- **Caching:** JSON responses carry Plug's default `Cache-Control: max-age=0, private, must-revalidate`, with no `ETag` or `Last-Modified` [live].
- **Rate limits:**
  - There is **no** rate-limiting code [src].
  - No rate-limit headers were observed [live].
  - Whether Railway or the edge throttles is [unk].
  - Discord's own Request Guild Members limit applies on Lanyard's side: 1 all-members request per guild per bot every 30 s, rolled out 2025-10-01 [doc: `DDOCS:developers/change-log.mdx#L2072-L2117`].

#### A.2.6 Avatar quicklink

The route is `https://api.lanyard.rest/<id>.<png|gif|webp|jpg|jpeg>` [src: `LAN:README.md#L355-L362`; `router.ex#L13`, `#L113-L123`; `discord_cdn.ex#L9-L85`]. Behavior:
- The user must be monitored.
- The avatar comes from `https://cdn.discordapp.com/avatars/{id}/{avatar}.{ext}?size=1024`. If `gif` is requested for a non-animated hash, `jpg` is served instead.
- **Default avatars:** with no avatar and `discriminator == "0"`, Lanyard serves `/embed/avatars/((id >> 22) % 6).png`. Otherwise it uses `discriminator % 5`.
- Upstream response headers are merged into the reply. For example, Discord's `Cache-Control: public, max-age=31536000` and its Cloudflare `cf-ray` and `nel` headers appear [live].
- There is **no badge or banner endpoint**.

### A.3 WebSocket protocol (`wss://api.lanyard.rest/socket`)

#### A.3.1 Connection, encoding and compression

- **Compression:** the only query parameter parsed is `compression`. With `compression=zlib_json` the server deflates **each outgoing message separately** with a fresh `:zlib` stream (default zlib wrapper) and sends it as a **binary** frame. Any other value means plain JSON in **text** frames [src: `LAN:lib/socket/socket_handler.ex#L16-L30`, `#L182-L205`].
  - Observed frames start with `0x78 0x9C` and each inflates on its own (`zlib.inflateSync`) [live].
  - This is **not** Discord's shared `zlib-stream` context [inf].
- **Encoding:** there is no `encoding` parameter. `encoding: "json"` is hard-coded (L25).
- **Client messages:** must be JSON. Text and binary frames are both accepted (`handle_in({json, _type}, ...)`, L36).

#### A.3.2 Opcodes

From the README table [src: `LAN:README.md#L299-L307`] and behavior in source:

| Opcode | Name | Direction | Payload | Behavior in source |
|---|---|---|---|---|
| 0 | Event | server → client | `t` = `"INIT_STATE"` or `"PRESENCE_UPDATE"`, plus `d` | `socket_handler.ex#L103`, `presence.ex#L63-L66`, `#L164-L167` |
| 1 | Hello | server → client, sent on connect | `d: {"heartbeat_interval": 30000}` | `socket_handler.ex#L29` |
| 2 | Initialize | client → server | `d` must contain `subscribe_to_ids` (string[]), `subscribe_to_id` (string) or `subscribe_to_all: true` | L42-L104; **may be sent repeatedly** (no state check) |
| 3 | Heartbeat | client → server | anything (`d` ignored) | L107-L109: no-op, **no ACK frame** |
| 4 | Unsubscribe | client → server | `unsubscribe_from_ids` (list), `unsubscribe_from_id` (string) or `unsubscribe_from_all: true` | L111-L153: no response; unrecognized `d` is silently ignored |
| other or missing | – | – | – | close 4004 `unknown_opcode` (L155-L157) |

#### A.3.3 Exact server frames

Wire key order shown as observed. Frames carry **no `seq` field**: the source never sets one, so the README examples with `seq: 1` and `seq: 2` are outdated [src: L29, L103; `presence.ex#L65`, `#L166`; live].

```json
{"op":1,"d":{"heartbeat_interval":30000}}
```

`INIT_STATE` after `subscribe_to_id` (d = a single presence object) [live]:

```json
{"op":0,"d":{"kv":{…},"discord_user":{…},"activities":[],"discord_status":"dnd","active_on_discord_web":false,"active_on_discord_desktop":true,"active_on_discord_mobile":false,"active_on_discord_embedded":false,"active_on_discord_vr":false,"listening_to_spotify":false,"spotify":null},"t":"INIT_STATE"}
```

`INIT_STATE` after `subscribe_to_id` for an unmonitored ID [live; src L66-L67]:

```json
{"op":0,"d":{},"t":"INIT_STATE"}
```

`INIT_STATE` after `subscribe_to_ids` or `subscribe_to_all` (d = `user_id → presence` map). Unmonitored IDs are simply absent; an empty list gives `{}` [live; src `presence.ex#L268-L281`]:

```json
{"op":0,"d":{"94490510688792576":{"kv":{…},"discord_user":{…},"activities":[],"discord_status":"dnd", "…":"…"}},"t":"INIT_STATE"}
```

`PRESENCE_UPDATE`, for both single and multi subscriptions [src: `presence.ex#L164-L167`]:
- `d` is **one full presence object with no top-level user ID**. Key it by `d.discord_user.id`. The client `@prequist/lanyard` (used by `use-lanyard`) does exactly this [src: `@prequist/lanyard@2.0.0 dist/index.js` L267-L280].
- The same event is emitted after KV changes [src: `LAN:README.md#L165`; `LAN:lib/kv/interface.ex#L43`, `#L64`, `#L74`].

```json
{"op":0,"t":"PRESENCE_UPDATE","d":{"discord_user":{"id":"94490510688792576","…":"…"},"discord_status":"online","…":"…"}}
```

#### A.3.4 Client frames

```json
{"op":2,"d":{"subscribe_to_id":"94490510688792576"}}
{"op":2,"d":{"subscribe_to_ids":["94490510688792576","156114103033790464"]}}
{"op":2,"d":{"subscribe_to_all":true}}
{"op":3}
{"op":4,"d":{"unsubscribe_from_id":"94490510688792576"}}
{"op":4,"d":{"unsubscribe_from_ids":["94490510688792576","156114103033790464"]}}
{"op":4,"d":{"unsubscribe_from_all":true}}
```

Sources: README L230-L297 and `socket_handler.ex#L41-L153`. `{"op":3}` without `d` is what `@prequist/lanyard` sends (`dist/index.js` L240-L242).

#### A.3.5 Subscription semantics

| Case | Behavior | Evidence |
|---|---|---|
| Op 2 sent twice on one socket | Each op 2 adds subscriptions and gets its own `INIT_STATE` covering only the IDs requested in that message | [live]; src L41-L104 has no `awaiting_init` check |
| Subscribing to the same ID again | Deduplicated: the presence process ignores a pid it already monitors | `presence.ex#L88-L107` |
| `subscribe_to_all` | Adds the pid to ETS `:global_subscribers` and sets `trap_exit`. `INIT_STATE` holds **every** monitored presence (about 39.5k users on 2026-12-16), so expect a very large frame [inf]. Newly monitored users are pushed to global subscribers when their process starts. | src L70-L80; `presence.ex#L50-L66` |
| A user leaves the guild | The process stops; **no event is sent**. If the user later rejoins, existing per-ID subscribers are **not** re-attached; only global subscribers are. | [inf] from `client.ex#L348-L357` and `presence.ex#L50-L56` |
| `subscribe_to_ids` is not a list | The handler crashes: close **1011**, empty reason | [live] |
| Op 4 with an unknown shape | Ignored and the connection stays open | [live]; src L149-L153 |

#### A.3.6 Heartbeats, idle timeout and close codes

- **Heartbeat:** the server advertises 30,000 ms. Op 3 is accepted and ignored, with no ACK.
- **Idle timeout:** the real liveness rule is the WebSock idle timeout `timeout: 60_000` [src: `router.ex#L93`]. websock_adapter 0.6.0 documents it as "the number of milliseconds to wait after no client data is received before closing the connection. Defaults to `60_000`" [src: websock_adapter `0.6.0` `lib/websock_adapter.ex` L40-L41].
- **Observed:** a socket that sent op 2 and then nothing was closed at about 60.6 s with **close code 1002** and an empty reason [live]. Any client frame, op 3 included, resets the timer.
- **Pings:** WebSocket ping control frames are accepted (L32-L34).

Close codes [src L42-L45, L86-L88, L155-L162; live]:

| Code | Reason (exact) | Trigger |
|---|---|---|
| 4004 | `unknown_opcode` | `op` missing or not in {2, 3, 4} |
| 4005 | `requires_data_object` | op 2 with `d` missing, `null`, not an object, or an empty object |
| 4006 | `invalid_payload` | Not JSON, or JSON that is not an object. Also op 2 whose `d` has none of the three keys, or `subscribe_to_all` that is not exactly `true`. |
| 1011 | (empty) | Server crash in the handler, for example a non-list `subscribe_to_ids` [live] |
| 1002 | (empty) | Idle timeout of 60 s without client data [live] |

#### A.3.7 Size limits

- **Inbound frames:** at most 10,000,000 bytes. `WebSockAdapter.upgrade/4` applies `Keyword.put_new(opts, :max_frame_size, 10_000_000)` [src: websock_adapter `0.6.0` L44-L45, L64], and Lanyard does not override it.
- **Outbound frames:** no cap [src].
- **Compression:** `compress` (permessage-deflate) is not enabled. It defaults to off and Lanyard passes only `timeout` [src: `router.ex#L93`].

#### A.3.8 README drift to be aware of

- The README shows `seq` in events; the source never sends it.
- The README example presence lacks `active_on_discord_web`, `_embedded` and `_vr`.
- The README still says KV values may be up to "30,000 characters". The code limits **bytes** since commit `3a153b5b491fb46ccf341a991c063c438ad759ff` (2026-11-04).

[src: README L173-L178, L315-L341]

### A.4 KV store

#### A.4.1 API keys

- **How to get one:**
  - The slash command **`/apikey`** ("Generate (or regenerate) your private Lanyard API key") replies **ephemerally** [src: `LAN:lib/bot/commands/api_key.ex#L6-L30`].
  - The DM prefix command **`.apikey`** answers with a normal message in the DM (L13-L18).
  - The README says: "DM the Lanyard bot (`Lanyard#5766`) with `/apikey` or use it in the Server" [src: `LAN:README.md#L180-L188`].
- **Format:** `"lnyd_" <> hex(16 random bytes)`, which is `lnyd_` plus 32 lowercase hex characters (L48-L49).
- **Rotation:**
  - Regenerating deletes the old `api_key:<old>` mapping and writes `api_key:<key> → user_id` and `user_api_key:<user_id> → key` (L51-L57).
  - Commit `15796bd` (2026-07-06) "fix broken unsubscribe + weak api key generation (#295)" means keys issued before that date had a weaker format [src: git log].
- **Leak guard:** `/set`, `/get` and `/del` refuse to run, and show a warning embed, if an argument equals the user's own key [src: `api_key.ex#L32-L46`; `set.ex#L23-L25`, `#L50-L56`].
- **Header format:** `Authorization: lnyd_…`, the raw key with no scheme [src: `LAN:lib/api/util.ex#L11-L18`; README L188].
- **Never ship the key to browsers:** README L182-L184.

#### A.4.2 REST semantics

All KV routes return `204` with an empty body on success. Each change also triggers `PRESENCE_UPDATE` and a Redis `global_sync` publish [src: `users.ex`, `LAN:lib/kv/interface.ex`].

- **`PUT /v1/users/:id/kv/:key`:**
  - The value is the **raw request body**; `Content-Type` is ignored.
  - The README says "The body can be any type of data, but it will be string-encoded". The code stores the bytes as received, and they must be valid UTF-8 [src: `users.ex#L58-L76`; `interface.ex#L93-L98`].
- **`PATCH /v1/users/:id/kv`:**
  - The body must be a JSON object whose values are **all strings**. Nested objects, numbers and booleans fail with `kv_validation_failed` "value must be a UTF-8 string".
  - Invalid JSON, or a JSON array, gives `invalid_kv_value` "body must be an object".
  - The new pairs are merged; existing keys are overwritten [src: `users.ex#L33-L56`; `interface.ex#L49-L68`; README L209-L210].
- **`DELETE /v1/users/:id/kv/:key`:** no validation. Always `204` and always emits an update [src: `users.ex#L78-L89`; `interface.ex#L70-L75`].

Example:

```http
PUT /v1/users/@me/kv/location HTTP/1.1
Host: api.lanyard.rest
Authorization: lnyd_<32 hex>

Los Angeles, CA
```

→ `HTTP/1.1 204 No Content`

```http
PATCH /v1/users/@me/kv HTTP/1.1
Authorization: lnyd_<32 hex>
Content-Type: application/json

{"location":"Los Angeles, CA","status_note":"brb"}
```

→ `204`.

The validation-failure shape below is derived from source and was **not** live-tested, because that needs a real key:

```json
{"success":false,"error":{"code":"kv_validation_failed","message":"key must be alphanumeric (a-zA-Z0-9_)"}}
```

It is returned with **HTTP 404**.

#### A.4.3 Limits and validation messages

Constants [src: `interface.ex#L5-L7`]: `@key_count_limit 512`, `@key_length_limit 255`, `@value_length_limit 30000`.

Validation runs in this order [src: `interface.ex#L77-L110`]:

| # | Check | Exact message |
|---|---|---|
| 1 | `byte_size(key) > 255` | `key must be 255 characters or less` (measured in bytes) |
| 2 | key not `~r/^[a-zA-Z0-9_]*$/` | `key must be alphanumeric (a-zA-Z0-9_)` |
| 3 | value not a valid UTF-8 binary | `value must be a UTF-8 string` |
| 4 | `byte_size(value) > 30000` | `value must be 30000 bytes or less` |
| – | PUT would exceed 512 keys (checked **before** the pair) | `request would exceed key limit (512), please delete keys first` (L28-L34) |
| – | PATCH would exceed 512 keys (checked **after** the pairs) | `request would exceed the key limit (512), please delete some keys first` (L50-L60) |

README version of the limits [src: README L173-L178]: "Keys and values can only be strings; Values can be 30,000 characters maximum; Keys … (a-zA-Z0-9_) … at most 255 characters; maximum of 512 key->value pairs".

#### A.4.4 Bot commands

Slash commands are registered globally with `PUT https://discord.com/api/v9/applications/{application_id}/commands`, once per boot, on the idempotent node [src: `LAN:lib/bot/command_registration.ex#L7-L40`; `client.ex#L260-L268`]. Commands switched to slash commands on 2026-11-02 in commit `e2fa667fe48b39a22dd13aa35a6b3f166c260d47`.

| Slash command | Options | Legacy DM-only prefix form (default prefix `.`, env `COMMAND_PREFIX`) | Source |
|---|---|---|---|
| `/apikey` | – | `.apikey` | `api_key.ex#L6-L11` |
| `/set` | `key` (string, required), `value` (string, required) | `.set <key> <value…>` (value = remaining words joined by spaces) | `set.ex#L8-L41` |
| `/get` | `key` | `.get <key>` | `get.ex#L8-L39` |
| `/del` | `key` | `.del <key>` | `del.ex#L7-L34` |
| `/kv` | – (lists keys) | `.kv` | `kv.ex#L7-L16` |
| `/help` | – (ephemeral) | `.help` | `help.ex#L6-L19` |
| `/about` | – | `.about` | `about.ex#L7-L22` |

Rules [src: `LAN:lib/bot/command_handler.ex#L16-L59`; `LAN:lib/bot/interaction_handler.ex#L17-L34`]:
- **Who can use commands:** only monitored users, since commit `eb1130a…` on 2026-11-04. Everyone else gets the "Not monitored" embed: "Lanyard only works for members of its Discord server: https://discord.gg/lanyard" [src: `LAN:lib/bot/embed.ex#L12-L17`].
- **Prefix commands:** handled **only in DMs**. A DM without the prefix gets a hint embed. Mentioning the bot in a guild returns the About embed.

### A.5 Known limitations (verified or inferred)

1. **No profile data.**
   - Only the bot-visible guild-member `user` object and the presence are stored [src A.1].
   - There is no bio, pronouns, banner, banner or accent color, theme colors, profile effects or frames, connected accounts, Nitro information, or full badge list. Badges are limited to `public_flags`.
   - The documented User object has no bio or pronouns at all [doc: `DDOCS:developers/resources/user.mdx#L36-L56`].
   - `banner` and `accent_color` exist in the User object and can be fetched by bots with `GET /users/{id}` (L44-L45, L251-L254), but Lanyard never calls REST [src].
2. **Opt-in is public tracking.**
   - Joining the server is the whole opt-in. After that, anyone who knows your ID can read your presence over REST or WebSocket.
   - Anyone can `subscribe_to_all` and stream every monitored user in real time [src: `socket_handler.ex#L70-L80`].
   - The privacy policy (last updated July 22, 2026) says "Your current Discord presence may be publicly accessible through the Lanyard API", "You can opt out at any time by leaving the server", and "Key/value data … may be stored until you delete it or request its deletion" [doc: https://privacy.lanyard.rest/].
   - The policy also says "When you leave, Lanyard stops processing your Discord presence and removes your data". In the code, however, KV is **not** deleted on leave. Leaving stops the GenServer and clears ETS, but the Redis hash `lanyard_kv:<id>` stays and is reloaded on rejoin [src: `client.ex#L348-L357`, `presence.ex#L41-L42`].
3. **Depends on one bot and one guild.**
   - Availability depends on one gateway session per node and one guild.
   - Discord's limits on very large guilds apply. Above 75k members, `GUILD_CREATE` only carries the bot and users in voice [doc: gateway-events.mdx L188, L768]. All-member requests are limited to 1 per guild per bot per 30 s [doc: change-log.mdx L2072-L2117].
4. **Invisible looks like offline.** Discord omits `client_status` fields "if a user is offline or invisible" [doc: gateway-events.mdx L1267-L1276].
5. **Embedded is undocumented.** The documented `client_status` keys are `desktop`, `mobile`, `web` and `vr`. `embedded` is not documented, but Lanyard reports it [doc ibid.; src].
6. **Spotify only.** `listening_to_spotify` and `spotify` cover Spotify alone. Other music sources appear only in `activities` [src].
7. **No history.** Lanyard keeps a snapshot only: no history and no "last seen" [src; privacy policy].
8. **WebSocket gaps.**
   - No `seq`, no resume, no heartbeat ACK, no leave event.
   - Per-ID subscriptions do not survive a leave and rejoin [inf].
   - `subscribe_to_all` produces huge `INIT_STATE` frames [inf].
   - After a reconnect, clients must re-initialize and receive full state.
9. **KV limits.** Values are public strings only. There are no private keys and no TTL. Validation errors come back as `404` [src].
10. **No read protection.** Reads have no auth and no rate limiting. `/metrics` is public [src, live].

### A.6 Compatibility checklist for Statuscord's Lanyard-compatible API

These are the behaviors existing clients can observe. Clients include `use-lanyard`, which the README recommends [src: README L37-L50], and Discord-PULSE's socket client, which re-sends op 2 as a liveness probe [src: `PULSE:src/lib/lanyard/socket.ts#L80-L88`].

- **REST envelope:** `{"success":true,"data":…}`, `204` for KV writes, and `{"success":false,"error":{"code","message"}}` with the codes and messages in A.2.4.
  - Decide deliberately whether to keep the **404 for KV validation**. Clients may treat any 4xx as an error.
- **Presence object:** all 11 keys must always be present, with the defaults from A.2.2.
  - `discord_user.id` must always be present.
  - `spotify` is `null` unless the user is listening to Spotify.
  - `kv` is always an object.
  - Extra keys are probably safe, but namespace them (for example under `statuscord`) to avoid colliding with future Lanyard fields [inf].
- **WebSocket:**
  - Send Hello first with `heartbeat_interval` 30000.
  - Accept op 3 without replying.
  - Allow repeated op 2 and send an `INIT_STATE` per request.
  - Single subscription → `INIT_STATE` with a presence or `{}`. Multi subscription → map.
  - `PRESENCE_UPDATE` carries one presence, keyed by the client through `discord_user.id`.
  - Op 4 variants are silent.
  - Close with 4004, 4005 and 4006 using the exact reason strings.
  - Support `?compression=zlib_json` as per-message zlib in binary frames.
  - Keep an idle timeout of at least 2× the heartbeat interval.
- **KV:** raw `Authorization` key; support `@me`; PUT takes the raw body, PATCH takes a JSON object of strings, DELETE always returns 204; same limits; emit `PRESENCE_UPDATE` on every change.
- **Other:** CORS `*` with max-age 600. Optionally `/<id>.<ext>` avatar redirect or proxy, `GET /` info, and `GET /discord`.

---

## B. Reference projects

### B.1 LienThuan04/Discord-PULSE

- **Purpose:** "Profile User Live Status Engine". Discord presence cards for GitHub READMEs, with 16 themes, plus a live iframe card for websites [src: `PULSE:README.md#L8-L15`].
  - It renders "activities, Spotify, custom status, devices, avatar decorations, nameplates, server tags, display-name styles and public badges", plus "vivid profile effects and collectible frames" (L15).
  - It credits cnrad's and kyrie25's lanyard-profile-readme as inspiration (L169).
- **License:** **MIT**, "Copyright (c) 2026 LianHarman(LienThuan04)" [src: `PULSE:LICENSE`; `package.json#L7`].
- **Stack:**
  - Next.js 16.5.0, React 19.3.1, zod 4.6.7, TypeScript, vitest; Node 24.x; pnpm 11 [src: `package.json#L14`, `#L30-L34`].
  - Deploys to Vercel, or to Cloudflare Workers through OpenNext [src: `README.md#L140-L149`].
  - Optional Upstash Redis "profile store" [src: `README.md#L129-L134`; `.env.example#L30-L32`].
- **Data acquisition:**
  - **Lanyard REST**, 5 s timeout [src: `PULSE:src/lib/lanyard/client.ts#L15-L29`; `.env.example#L2`].
  - **Lanyard WebSocket** with `subscribe_to_id` for `/live/{id}` [src: `src/lib/lanyard/socket.ts#L39`; `README.md#L123`].
  - **Official Discord API (optional):** `GET https://discord.com/api/v10/users/{id}` with `Authorization: Bot <token>` for banner and accent color [src: `PULSE:src/lib/discord/profile.ts#L516`; `.env.example#L13-L17`].
  - **Unofficial profile mirror, on by default:** `https://dcdn.dstn.to/profile/{id}` (`DISCORD_PROFILE_PROVIDER=dstn`) supplies bio, pronouns, banner color, theme colors, profile effect, collectibles and the full badge list [src: `profile.ts#L102`, `#L519`; `.env.example#L19-L23`; `README.md#L127`, `#L136`].
    - The mirror returns the shape of Discord's client-only profile response: `user_profile`, `badges`, `connected_accounts`, `premium_since`, `premium_type`, `premium_guild_since`, `legacy_username`, `widgets` [live probe of `dcdn.dstn.to/profile/94490510688792576`].
    - That suggests user-account access on the mirror's side [inf; mirror internals unknown].
    - Discord-PULSE's own notes say dstn.to belongs to Lanyard's second-largest contributor [3p: `PULSE:docs/memory/gotchas.md#L125`]. GitHub confirms `dustinrouillard` (blog `https://dstn.to`) has 111 commits to Lanyard, second after Phineas.
  - **Undocumented Discord endpoints:** unauthenticated `GET /api/v10/collectibles-products/{sku}` for effect and frame art [src: `profile.ts#L10`, `#L290`, `#L544`, `#L563`], and `GET /api/v10/applications/{id}/rpc` for app icons [src: `PULSE:src/lib/discord/cdn.ts` `appRpcUrl`].
  - **User-declared KV keys:**
    - `bio`, `banner`, `pronouns`, `location`, `website`, `accent` [src: `PULSE:src/lib/lanyard/normalize.ts#L74-L78`];
    - `profile_effect` and `profile_frame`, each a SKU or `none` [src: `profile.ts#L409-L420`].
  - No `japi.rest`. No user tokens on its own side ("no user token is needed", `README.md#L136`).
- **Fields rendered:**
  - avatar, plus default avatars `(id>>22)%6`;
  - avatar decoration, static or animated WebP;
  - nameplate: static PNG, or `asset.webm` video in live mode;
  - guild tag and badge (`/guild-tag-badges/…`);
  - `display_name_styles` colors and fonts;
  - `public_flags` badges using hard-coded `badge-icons` hashes [src: `PULSE:src/lib/discord/badges.ts#L41-L54`], plus mirror badges;
  - bio and pronouns; banner, banner color and Nitro theme colors; profile effect (multi-layer APNG); collectible frame;
  - platforms (desktop, web, mobile, embedded, vr) drawn with **its own stroke icons** [src: `PULSE:src/card/parts/identity.tsx#L44-L54`];
  - custom status with Twemoji; activities with assets; Spotify [src: `normalize.ts#L28-L82`; `profile.ts#L76-L89`].
- **Outputs:**
  - `/api/{id}` returns **SVG** (`image/svg+xml`) [src: `PULSE:src/app/api/%5Bid%5D/route.ts#L49-L54`].
  - `/live/{id}` is an HTML iframe card over WebSocket.
  - `/api/{id}/profile` returns normalized JSON [src: `PULSE:src/app/api/%5Bid%5D/profile/route.ts#L9-L21`].
  - Studio exports Markdown, HTML, Picture, iframe or SVG URL [src: `README.md#L23`].
- **Rendering technique:**
  - `renderToStaticMarkup(<svg><foreignObject><div xmlns="http://www.w3.org/1999/xhtml">…)` [src: `PULSE:src/lib/svg/render.tsx#L14`].
  - **Two passes:** render once to collect asset URLs, download them in parallel, render again with `data:` URIs (L20-L26).
  - XML-forbidden control characters and lone surrogates are stripped (L15-L17).
  - **Inliner** [src: `PULSE:src/lib/svg/assets.ts`]:
    - host allowlist (L10);
    - per-role byte caps (L18-L26);
    - public-IP check that fails closed (L62-L79);
    - DNS-pinned HTTPS with no redirects (L82-L106);
    - magic-byte validation (L108-L118);
    - total budget of 2.2 MiB, with identity art budgeted before decorative art (L172-L183);
    - fallback chains and a transparent placeholder (L9, L184-L202).
  - Animation is pure CSS.
  - **Cache headers tuned for GitHub Camo:** complete cards get `public, max-age=0, s-maxage=30, stale-while-revalidate=3600`; partial cards get `public, max-age=0, s-maxage=5` [src: `PULSE:src/lib/cache-policy.ts#L7`, `#L13`].
- **Ideas worth adopting:**
  - the two-pass inline renderer;
  - the hardened asset fetcher (SSRF-safe, budgets, magic bytes);
  - Camo-aware caching that separates complete from partial renders;
  - user-declared KV cosmetics as a consent-based substitute for scraping;
  - a never-throwing profile lookup with a 1.5 s budget, where official data wins over mirror data [src: `profile.ts#L95`, `mergeProfile` at `#L319-L337`];
  - a pure state-machine WebSocket client with backoff, polling fallback and an op 2 liveness probe [src: `socket.ts#L45-L100`];
  - tolerant option parsing [src: `README.md#L55`];
  - original branding: "It does not reproduce Discord's logo" [src: `README.md#L171-L173`].
- **Limitations and ToS concerns:**
  1. Defaults to an **unofficial mirror** that likely relies on user-account automation, which Discord forbids for self-bots (see D.1). It also sends requested user IDs to a third party; the README acknowledges this at L136.
  2. Uses undocumented Discord endpoints.
  3. **Commits Discord artwork under an MIT label.** `tests/fixtures/example-assets/manifest.json` lists about 36 `cdn.discordapp.com` files (avatar decorations, badge icons, collectibles media, banners, avatars, emojis, guild-tag badges), plus Spotify, YouTube and Twitch art. Committed `public/examples/*.svg` files embed them as `data:` URIs [src; counted from the manifest].
  4. **Imitates Discord's look and feel.** It has a "discord profile popout" theme [src: `README.md#L35`] and draws "Discord-style presence shapes" [src: `PULSE:src/card/parts/status-glyph.tsx#L3-L23`]. Discord's brand guidelines list this as a "Don't" (D.1).

### B.2 Nopalinto/discord-profile-card

- **Purpose:** "A modern, feature-rich Next.js application for generating beautiful Discord profile cards", for GitHub profiles, portfolios and Obsidian. It also offers mini widgets: a status shield and a Spotify bar [src: `DPC:README.md#L3-L14`, `#L46-L53`].
- **License:** **none.** No LICENSE file has ever existed (`commits?path=LICENSE` returns 0), `package.json` has no `license` field, and GitHub's API reports `license: null`. **All rights reserved: do not copy its code or CSS.**
- **Stack:**
  - Next.js ^16.0.10, React ^19.2.3, Tailwind 3, `@vercel/og` ^0.8.5, `next-auth` ^4.24.13 (Discord OAuth provider), `redis` ^5, `ws` [src: `DPC:package.json#L22-L35`; `DPC:src/lib/auth.ts#L1-L9`].
  - A Node worker (`ws` + `redis`) runs on AWS EC2, writing to Vercel Redis (Upstash) [src: `DPC:INFRASTRUCTURE.md#L8-L30`].
  - `html2canvas` is listed but unused in `src` [src: grep].
- **Data acquisition:**
  - **Lanyard REST polling:** in the browser every **2 s** for `/embed` [src: `DPC:src/app/embed/EmbedContent.tsx#L49-L62`]. The hook's default interval is 500 ms [src: `DPC:src/hooks/useAllRealTimeUpdates.ts#L26`, `#L109`].
  - **dstn mirror** `https://dcdn.dstn.to/profile/{id}` for banner, bio, pronouns and badges [src: `DPC:src/lib/api/dstn.ts#L7`].
  - **Lantern** `https://lantern.rest/api/v1/users/{id}` for status, platforms and last seen [src: `DPC:src/lib/api/lantern.ts#L7`]. Lantern is a Lanyard-like service whose README says GPL-3.0.
  - **RAWG** for game art. User-supplied RAWG keys are stored with `aes-256-gcm` [src: `DPC:src/lib/encryption.ts#L3`].
  - **Spoofed User-Agent:** every third-party fetch sends the browser-like `User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36` [src: `DPC:src/lib/api/common.ts#L29`].
  - **Worker:** subscribes to Lanyard over WebSocket with `subscribe_to_ids`. It re-sends op 2 when new users are tracked and heartbeats at the Hello interval [src: `DPC:worker/lanyard-redis-sync.mjs#L7`, `#L308-L319`, `#L401-L418`]. It stores `discord-activities:*`, `discord-history:*` (last 20 items) and `discord-streaks:*` in Redis (L36-L40, L150-L159).
  - No bot or user tokens, no `japi.rest`.
- **Fields rendered:**
  - avatar and decoration (`avatar-decoration-presets`);
  - banner, bio and pronouns from dstn;
  - badges from a hard-coded `public_flags` map to `badge-icons` hashes, plus dstn badges [src: `DPC:src/lib/utils/profile.ts#L23-L36`, `#L62`]. Several hashes differ from Discord-PULSE's verified list, for example Staff `5e74e9b61934ec1ca76d772cc9adc3e2` vs `5e74e9b61934fc1f67c65515d1f7e60d`, so treat them as unverified;
  - guild tags (`/clan-badges/…`, L104-L150);
  - display-name fonts and effects, theme colors;
  - activities, Spotify, last seen, streaks and history.
  - No nameplates and no profile effects (grep: 0 files).
- **Outputs:**
  - **PNG** through `@vercel/og`, which "uses Satori and Resvg to convert HTML and CSS into PNG" [doc: https://vercel.com/docs/og-image-generation]:
    - `/api/og`, 1200×630 [src: `DPC:src/app/api/og/route.tsx#L1`, `#L51`, `#L261-L262`];
    - `/api/badge/status`, 120×20, edge runtime [src: `DPC:src/app/api/badge/status/route.tsx#L1-L3`, `#L72-L75`];
    - `/api/badge/spotify` and `/api/badge/streak`.
  - **HTML** `/embed` iframe [src: `README.md#L68-L77`].
- **Rendering technique:**
  - Satori flexbox JSX produces the PNGs.
  - The embed is client-side React styled by `src/styles/styles.css` (3,866 lines). That file contains **Discord client hashed class names**, for example `.dnsFont__89a31` at L399 and `.neonGlow_dfb989` at L535, with 65 matches. It is mapped from `ProfileCard.tsx#L668-L679`. This points to CSS copied from Discord's client [src].
- **Ideas worth adopting:**
  - the tiny shields-style status badge;
  - "last seen" and "last activity when offline", backed by a WebSocket worker;
  - per-user third-party keys encrypted at rest.
  - All of these must be **re-implemented**, not copied (no license).
- **Limitations and ToS concerns:**
  1. No license.
  2. Copies Discord's CSS (Discord ToS §6 and §9, see D.1).
  3. Depends on an unofficial mirror and on Lantern, and spoofs the User-Agent.
  4. Polls three community APIs every 2 s per viewer instead of using Lanyard's WebSocket.
  5. Keeps activity history and streaks. Lanyard's own privacy policy says Lanyard does not build "historical activity profiles", and Discord's Developer Policy #16 forbids profiling users [doc].

### B.3 cnrad/lanyard-profile-readme (prior art)

- **License:** **none.** No LICENSE file in history, and GitHub `/license` returns 404, so all rights reserved. Created 2021-06-17. TypeScript on Next 15, deployed to Cloudflare Workers through OpenNext [src: `LPR:package.json`; `LPR:wrangler.jsonc#L7-L9`].
- **Technique:**
  - `GET /api/[id]` fetches Lanyard REST with `cache: "no-store"` [src: `LPR:src/app/api/%5Bid%5D/route.ts#L41-L46`].
  - Avatar, decoration, clan badge, activity assets, emoji and album art are downloaded and **base64-inlined** [src: `LPR:src/utils/fetchUserImages.ts#L41-L77`; `LPR:src/utils/toBase64.ts#L4-L45`].
  - The output is rendered with `ReactDOMServer.renderToStaticMarkup` into `<svg …><foreignObject x="0" y="0" width="410" …><div xmlns="http://www.w3.org/1999/xhtml">` [src: `LPR:src/components/ProfileCard.tsx#L138-L146`, `#L712`; route L70].
  - It is served as `image/svg+xml` with `Cache-Control: public, max-age=60, s-maxage=60` (route L79-L84).
- **Notable:**
  - **Discord badge artwork is committed** as 13 base64 PNG strings in `src/utils/badges.ts` (Bug Hunter, HypeSquad houses, Nitro, and others) [src: `LPR:src/utils/badges.ts#L1-L28`].
  - Inlining is required because browsers will not load external resources from an SVG used as an image. MDN: "External resources (e.g., images, stylesheets) cannot be loaded, though they can be used if inlined through `data:` URLs" [doc: https://developer.mozilla.org/en-US/docs/Web/SVG/Guides/SVG_as_an_image].

### B.4 Side by side

| | Discord-PULSE | discord-profile-card | lanyard-profile-readme |
|---|---|---|---|
| License | MIT | none (all rights reserved) | none (all rights reserved) |
| Presence source | Lanyard REST and WS | Lanyard REST polling; WS in worker; Lantern | Lanyard REST |
| Profile extras | dstn mirror (default); bot `GET /users/{id}`; KV; undocumented `collectibles-products` | dstn mirror | none |
| Output | SVG (`foreignObject`, base64) and live HTML | PNG (Satori and Resvg) and HTML iframe | SVG (`foreignObject`, base64) |
| Discord artwork in repo | yes (fixtures and example SVGs) | none found in repo (fetched at runtime) | yes (13 badge PNGs as base64) |
| Discord CSS copied | not found | yes (hashed client class names) | not found |
| Look-and-feel imitation | strong (popout, presence shapes) | strong | moderate |

### B.5 Takeaways for Statuscord

- **Adopt:**
  - two-pass inline SVG rendering with strict byte budgets and an SSRF-safe fetcher;
  - Camo-aware cache headers that separate complete from partial renders;
  - KV-declared, consent-based profile extras;
  - official bot `GET /users/{id}` for banner and accent color;
  - a WebSocket worker instead of browser polling;
  - original iconography and branding.
- **Avoid:**
  - unofficial mirrors by default;
  - spoofed User-Agents;
  - committing Discord or user artwork, even as test fixtures (use synthetic images);
  - copying Discord's CSS or presence shapes;
  - copying code from the two unlicensed projects.

---

## C. Platform icon provenance and licensing

### C.1 Verdicts

| Icon (owner's path) | Same as Vencord? | Google Material? | Discord client? | Verdict |
|---|---|---|---|---|
| **Web** `M12 2C6.48 2 2 6.48 …5.39Z` | **Byte-identical** to `VC:src/plugins/platformIndicators/index.tsx#L81` [src, programmatic compare] | **Yes:** Material Icons "public", `MDI:src/social/public/materialicons/24px.svg`. Identical except closepath case (`z` vs `Z`). | The same glyph also appears among datamined Discord client assets as "Public" (absolute-coordinate form, geometry identical), so Discord also uses Google's glyph | **Google Material Icons "public": Apache-2.0** |
| **Desktop** `M4 2.5c-1.103 0-2 .897…h16Z` | **Byte-identical** to `index.tsx#L80` | No. Material `desktop_windows` (`MDI:src/hardware/desktop_windows/materialicons/24px.svg`) differs, and boxicons `bx-desktop` is similar but different. | **Yes:** geometrically identical (24 segments, programmatic compare) to Discord's legacy "Monitor" icon in two independent datamines of Discord's client (links in C.2) | **Discord artwork: proprietary, do not ship** |
| **Embedded / console** `M3.06 20.4q-1.53 0-2.37-1.065…` (excerpt) | The excerpt is an **exact prefix** of `index.tsx#L83`; Vencord's full path continues `Zm14.94-7.2q.51 0 …` | **Yes:** Material Symbols Outlined `sports_esports`, FILL 1, `MDI:symbols/web/sports_esports/materialsymbolsoutlined/sports_esports_fill1_24px.svg`, after the affine map *x' = 0.03(x − 80), y' = 0.03(y + 880)* (crop the 800-unit live area of the 960 grid, scale to 24). **Every command matched** after transformation. | Discord's datamined "Controller" icon differs | **Google Material Symbols "sports_esports": Apache-2.0** |

Confirm that the owner's full embedded path matches Vencord's L83 beyond the `…`. The buttons and D-pad continue with `Zm14.94-7.2q.51 0 .855-.345T19.2 12…M6.9 13.2h1.8v-2.1h2.1v-1.8h-2.1v-2.1h-1.8v2.1h-2.1v1.8h2.1v2.1Z`, which maps exactly from Material's `…M310-440h60v-70h70v-60h-70v-70h-60v70h-70v60h70v70Z`.

### C.2 Evidence

- **Material "public":** the file content is `<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z"/>` [src: `MDI:src/social/public/materialicons/24px.svg`].
- **Material Symbols `sports_esports` FILL1:** the path begins `M182-200q-51 0-79-35.5T82-322l42-300q9-60 53.5-99T282-760h396…` in `viewBox="0 -960 960 960"`. For example, `q-51 0-79-35.5` maps to `q-1.53 0-2.37-1.065`, and `T82-322` maps to `T.06 16.74` [src, programmatic transform].
- **Discord "Monitor":**
  - Path: `M4 2.5C2.897 2.5 2 3.397 2 4.5V15.5C2 16.604 2.897 17.5 4 17.5H11V19.5H7V21.5H17V19.5H13V17.5H20C21.103 17.5 22 16.604 22 15.5V4.5C22 3.397 21.103 2.5 20 2.5H4ZM20 4.5V13.5H4V4.5H20Z`.
  - Found in `https://github.com/tako-discord/discord-asset-datamining/blob/9f724a0770f85c39228339febb5e07ffe4b17356/svg/Monitor_%280f68f9a18833288bd6736c4642ef7a1a%29.svg` ("Datamining for all sorts of assets added to the Canary Discord Client").
  - Also in `https://github.com/Commandtechno/discasset-datamine/blob/9c0afdbaeaeb0c64f29ac76748282cc726d00b6d/svg/Monitor_%2815fc1dc9fb5a78e9c1f203e8683ea6fb%29.svg`.
  - The same datamine has "Public" (`…/svg/Public_%28be6584ef37305fcb411b4f045b99b2c2%29.svg`), the Material glyph in absolute form.
  - The earliest plugin use I found is BetterDiscord PlatformIndicators v0.0.1 (2021-03-20), which used the absolute Discord form: `https://github.com/Strencher/BetterDiscordStuff/blob/4da287cdc0ad26aadd834d58e77b7b31cdcda82f/PlatformIndicators/PlatformIndicators.plugin.js#L110-L113`.
  - Vencord's version is a minified relative form, present since the plugin's first commit on 2022-11-21 (`33c33eb0fd293c5efc75624862110181b012350c`, PR #227).
- **The Desktop path is not a common icon-set glyph:** boxicons `bx-desktop` is `M20 3H4c-1.103 0-2 .897-2 2v11c0 1.103.897 2 2 2h7v2H8v2h8v-2h-3v-2h7…`. It is similar in style but has a different geometry [src: `https://raw.githubusercontent.com/atisawd/boxicons/master/svg/regular/bx-desktop.svg`].

### C.3 Vencord PlatformIndicators: exact definitions and platform logic

- **License:** GPL-3.0-or-later. The file header reads "Copyright (c) 2022 Vendicated and contributors … either version 3 of the License, or (at your option) any later version" [src: `VC:src/plugins/platformIndicators/index.tsx#L1-L17`; `VC:package.json#L10` `"license": "GPL-3.0-or-later"`]. Vencord's license covers Vencord's code. **It cannot license Discord's artwork.** Discord's ToS states "We retain all intellectual property rights in our content" (D.1).

**Icon table** [src: `index.tsx#L79-L85`]:

```tsx
const Icons = {
    desktop: Icon("M4 2.5c-1.103 0-2 .897-2 2v11c0 1.104.897 2 2 2h7v2H7v2h10v-2h-4v-2h7c1.103 0 2-.896 2-2v-11c0-1.103-.897-2-2-2H4Zm16 2v9H4v-9h16Z"),
    web: Icon("M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2Zm-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93Zm6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39Z"),
    mobile: Icon("M 187 0 L 813 0 C 916.277 0 1000 83.723 1000 187 L 1000 1313 C 1000 1416.277 916.277 1500 813 1500 L 187 1500 C 83.723 1500 0 1416.277 0 1313 L 0 187 C 0 83.723 83.723 0 187 0 Z M 125 1000 L 875 1000 L 875 250 L 125 250 Z M 500 1125 C 430.964 1125 375 1180.964 375 1250 C 375 1319.036 430.964 1375 500 1375 C 569.036 1375 625 1319.036 625 1250 C 625 1180.964 569.036 1125 500 1125 Z", { viewBox: "0 0 1000 1500", height: 17, width: 17 }),
    embedded: Icon("M3.06 20.4q-1.53 0-2.37-1.065T.06 16.74l1.26-9q.27-1.8 1.605-2.97T6.06 3.6h11.88q1.8 0 3.135 1.17t1.605 2.97l1.26 9q.21 1.53-.63 2.595T20.94 20.4q-.63 0-1.17-.225T18.78 19.5l-2.7-2.7H7.92l-2.7 2.7q-.45.45-.99.675t-1.17.225Zm14.94-7.2q.51 0 .855-.345T19.2 12q0-.51-.345-.855T18 10.8q-.51 0-.855.345T16.8 12q0 .51.345 .855T18 13.2Zm-2.4-3.6q.51 0 .855-.345T16.8 8.4q0-.51-.345-.855T15.6 7.2q-.51 0-.855.345T14.4 8.4q0 .51.345 .855T15.6 9.6ZM6.9 13.2h1.8v-2.1h2.1v-1.8h-2.1v-2.1h-1.8v2.1h-2.1v1.8h2.1v2.1Z", { viewBox: "0 0 24 24", height: 20, width: 20 }),
    vr: Icon("M8.46 8.64a1 1 0 0 1 1 1c0 .44-.3.8-.72.92l-.11.07c-.08.06-.2.19-.2.41a.99.99 0 0 1-.98.86h-.06a1 1 0 0 1-.94-1.05l.02-.32c.05-1.06.92-1.9 1.99-1.9ZM15.55 5a5.5 5.5 0 0 1 5.15 3.67h.3a2 2 0 0 1 2 2v3.18a2 2 0 0 1-2 1.99h-.2A4.54 4.54 0 0 1 16.55 19a4.45 4.45 0 0 1-3.6-1.83 1.2 1.2 0 0 0-1.9 0 4.44 4.44 0 0 1-3.9 1.82 4.54 4.54 0 0 1-3.94-3.15H3a2 2 0 0 1-2-2v-3.18c0-1.1.9-1.99 2-1.99h.3A5.5 5.5 0 0 1 8.46 5h7.09Zm-7.1 2C6.6 7 5.06 8.5 4.97 10.41l-.02.66v3.18c0 1.43 1.05 2.66 2.34 2.74.85.06 1.63-.32 2.14-1.01a3.2 3.2 0 0 1 2.57-1.3c1 0 1.97.48 2.57 1.3.5.69 1.3 1.08 2.14 1.01 1.3-.08 2.34-1.31 2.34-2.74l-.02-3.84a3.54 3.54 0 0 0-3.49-3.43H8.45Z", { viewBox: "0 4 24 16", height: 20, width: 20 }),
} satisfies Record<DiscordPlatform, any>;
```

These are quoted only to identify them. The desktop, mobile and VR paths are Discord-derived; **do not ship them.**

**Mobile icon (exact):**
- Path as in the `mobile` line above.
- **`viewBox="0 0 1000 1500"`**, rendered at **17×17** px, or 14×14 in "small" mode (L82, L107-L123).
- Provenance: PR #1160 "PlatformIndicators: make mobile icon match Discord's" (2023-05-17, commit `f6fd7cf37a177aed043addeaddd11b6aaad06419`) [src: https://github.com/Vendicated/Vencord/pull/1160].
- The geometry is Discord's `svg-mask-status-online-mobile` mask scaled to 1000×1500:

  ```html
  <rect width="1" height="1" rx="0.1875" ry="0.125">
  <rect x="0.125" y="0.16666666666666666" width="0.75" height="0.5">
  <ellipse cx="0.5" cy="0.8333333333333334" rx="0.125" ry="0.08333333333333333">
  ```

  Scaling gives corner radius 187.5, screen rectangle 125,250 → 875,1000, and the circle at 500,1250 with r=125.
- A public copy of the mask is at `https://github.com/dustinrouillard/personal-site/blob/44db6bf54348dc9726a8242592c9bdc3f5962667/src/components/status.tsx#L69-L100` [src, computed].
- Before PR #1160 (2022–2023), Vencord used a 24-unit phone `M15.5 1h-8A2.5 2.5 0 0 0 5 3.5v17…`, the same as Discord's datamined "MobileDevice" asset.

**Embedded icon:**
- `viewBox="0 0 24 24"`, 20×20 (L83).
- Introduced 2026-08-11 by commit `2f786a2ee5f4183f6b491e580042068cd2e1b27d`, "PlatformIndicators: use better embedded icon".
- It replaced the earlier `console` icon (`M14.8 2.7 9 3.1V47h3.3…` in `viewBox="0 0 50 50"`, used since 2022), whose provenance is [unk].
- The tooltip label changed from "Console" to **"Embedded (Console or Game)"**.
- The key `console` was renamed to `embedded` in 2024 (PR #2546, which cites unofficial documentation).

**VR icon:**
- `viewBox="0 4 24 16"`, 20×20 (L84), added in PR #4036 (2026-03-08, commit `fb30985af83fb4b90e2a37f8dc52637c4de2ca98`).
- The path is **byte-identical to the two concatenated subpaths of Discord's `VrHeadsetIcon`**. That file is marked "Generated by scripts/extract-icons.mjs from Discord build 681377" [src: `https://github.com/Darker-Ink/discord-components/blob/1f08248f4f871ac3c240dbf9ba57ab9bd990ed3b/packages/icons/src/generated/VrHeadsetIcon.tsx#L1`; programmatic compare].

**Sizes and color** [src: L107-L123, L129-L135]:
- Default size is 20×20 with `viewBox` `0 0 24 24`; `small` subtracts 3 px.
- `fill` is the platform's **own** status color, from `useStatusFillColor(status)`.
- An unknown platform key falls back to `Icons.desktop`.

**Tooltips** [src: L50-L53, L125-L127]: `{ embedded: "Embedded (Console or Game)", vr: "VR" }`; any other key is capitalized ("Desktop", "Web", "Mobile").

**Which `client_status` keys are read:**
- **Other users:** `PresenceStore.getClientStatus(user.id)` returns a `ClientStatusMap = Partial<Record<"desktop" | "mobile" | "web" | "embedded" | "vr", OnlineStatus>>`. Vencord renders **one icon per key present** (`Object.entries`), so both platform and color follow Discord's `client_status` [src: `index.tsx#L185-L221`; `VC:packages/discord-types/src/stores/PresenceStore.d.ts#L9`, `#L11`, `#L31`].
- **The current user:** the map is built from `SessionsStore.getSessions()`. It uses `clientInfo.client` (sessions with `"unknown"` are skipped), sorted so the `online` status wins over `idle` (L137-L157).
- **Bots** are skipped (L162, L208).
- **Display locations:** member list, profile badges and messages (L61-L77).
- **`colorMobileIndicator` (default on):** patches Discord so the mobile mask shows for any status (L99-L104, L243-L290).
- For comparison, Discord's documented `client_status` keys are `desktop?`, `mobile?`, `web?` and `vr?` [doc: `DDOCS:developers/events/gateway-events.mdx#L1267-L1276`]. Lanyard additionally reports `embedded` (A.2.2).

### C.4 License implications for a GPL-3.0-or-later repository

Statuscord declares `license = "GPL-3.0-or-later"` in `pyproject.toml` L6.

1. **Web (Material "public") and Embedded (Material Symbols "sports_esports"): fine to ship.**
   - Apache-2.0 "is a free software license, compatible with version 3 of the GNU GPL" [doc: https://www.gnu.org/licenses/license-list.html#apache2].
   - **Obligations** [src: `MDI:LICENSE#L95-L107`]:
     - (a) "give any other recipients … a copy of this License", for example `LICENSES/Apache-2.0.txt`;
     - (b) "cause any modified files to carry prominent notices stating that You changed the files". Note the ×0.03 crop and scale of `sports_esports`;
     - (c) retain notices.
   - The repository has **no NOTICE file**; its root holds only `.gitignore`, `LICENSE` and `README.md` [GitHub API].
   - Google: "We'd love attribution in your app's *about* screen, but it's not required" [src: `MDI:README.md#L138-L140`].
   - These paths are licensed by Google whether you take them from Google or from Vencord. Credit Google; Vencord's GPL is irrelevant for these two.
2. **Desktop (Discord "Monitor"), and Vencord's mobile and VR: do not ship.**
   - They are Discord's artwork. Neither Vencord's GPL nor any other relicensing grants rights to them.
   - Discord's brand guidelines explicitly prohibit imitating its "presence icons" (D.1).
   - Even simple shapes carry trade-dress risk in this context [inf; not legal advice].
3. **Copying Vencord code.** Logic such as icon sizing or the session-sorting idea is GPL-3.0-or-later and compatible with Statuscord's license, provided you keep Vencord's copyright notice. Prefer reimplementation: Statuscord's data comes from Lanyard-style booleans, not Discord's `PresenceStore`.

### C.5 Recommended Apache-2.0 replacement set (Material Symbols, `viewBox="0 -960 960 960"`)

All files are under `MDI:symbols/web/<name>/materialsymbolsoutlined/<name>_fill1_24px.svg` and verified HTTP 200 at the pinned commit.

| Platform | Symbol | Note |
|---|---|---|
| web | `public` (also available: `language`) | Material Icons 24 px "public" is what the owner already has |
| desktop | `desktop_windows` (or `computer`, `monitor`) | FILL1 path: `M320-120v-80h80v-80H160q-33 0-56.5-23.5T80-360v-400q0-33 23.5-56.5T160-840h640q33 0 56.5 23.5T880-760v400q0 33-23.5 56.5T800-280H560v80h80v80H320Z` |
| mobile | `smartphone` (or `phone_iphone`) | FILL1 path: `M280-40q-33 0-56.5-23.5T200-120v-720q0-33 23.5-56.5T280-920h400q33 0 56.5 23.5T760-840v720q0 33-23.5 56.5T680-40H280Zm0-200h400v-480H280v480Z` |
| embedded | `sports_esports` (or `stadia_controller`, `videogame_asset`) | identical to the owner's current path after transform |
| vr | `head_mounted_device` | replaces Discord's `VrHeadsetIcon` |

---

## D. Discord-originated assets: licensing guidance

### D.1 What Discord's documents say (verbatim)

**Brand guidelines** [doc: https://discord.com/branding, fetched 2026-12-16]:
- Ownership: "DISCORD, DISCORD NITRO, the "Clyde" Logo and any other trademark owned by Discord and its affiliates (the "Discord Marks") and other brand materials such as logos, trade dress, the Discord look and feel, and other aesthetic features unique to the brand (the "Brand Assets") are the exclusive property of Discord Inc. You must have permission from Discord before using any of the Discord Marks or Brand Assets except as permitted here."
- Do's:
  - "Use the Discord Marks to inform people that you are a Discord user and/or that you have a Discord server, but such use must comply with these Brand Guidelines and cannot imply that you are Discord, or somehow sponsored by or acting on behalf of Discord."
  - "Use the Discord Marks and Brand Assets only on digital assets (i.e. in a digital-only capacity)."
- Don'ts:
  - "Incorporate the Discord Marks or any mark that is confusingly similar to the Discord Marks into the name of a Discord server, or your brand, company or organization name, URL or domain name, event, product name (including any bots developed for the Discord platform), logo, social media account, or trademark."
  - "**Copy or imitate the look and feel of the Discord website, desktop app or mobile app or Discord marketing, including, but not limited to, characters, color combinations, graphics, sounds, imagery, presence icons, typefaces, or stylization used by Discord (or anything similar thereto).**"
  - "Use the Discord Marks or Brand Assets on merchandise."

**Terms of Service** (Effective December 15, 2026) [doc: https://discord.com/terms]:
- §5 "Discord's content": "Our services include some content that belongs to us, such as the design of our apps and websites, our art and images, and content written by us. … You may only use our trademarks (or other brand indicia) and copyrights as permitted in our Brand Guidelines or with our prior written permission. We retain all intellectual property rights in our content."
- §6 Software: "You may not copy, modify, create derivative works based upon, distribute, sell, lease, or sublicense any of our software or services. You also may not reverse engineer or decompile our software or services…"
- §9 Restrictions: "…scraping our services without our written consent, including by using any robot, spider, crawler, scraper, or other automatic device, process, or software; selling, licensing, or otherwise commercializing content or data obtained from our services; … copying, dismantling, or reverse engineering any of our services or using our intellectual property without permission…"

**Developer Terms of Service** (effective July 8, 2024) [doc: https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service; linked from `DDOCS:developers/policies/developer-terms-of-service.mdx`]:
- §2(b): you will not "modify, create derivative works, copy, reproduce, redistribute, rent, lease, sell, or syndicate access to the APIs".
- §5(b):
  - "You will not share API Data with any third party, except … (iii) when a user of your Application expressly directs you to share their API Data with the third party".
  - Delete API Data when "(d) the applicable user requests you delete it".
  - "You will give users an easily accessible way to ask for their API Data to be modified and deleted."
- §7(a): "you do not acquire ownership of any rights in our APIs, API Data … or any derivative works", and "API Data may be subject to intellectual property rights, and, if so, you may not use it unless you are licensed to do so by the owner of that API Data or are otherwise permitted by law."
- §8(a)/(b):
  - "the Terms do not grant either party any right, title, or interest in or to the other party's Brand Features".
  - Discord grants a limited license "solely to display Discord's Brand Features for required attribution(s) or in an incidental manner while promoting or advertising your Application … in accordance with the Terms and Discord's Brand Guidelines".

**Developer Policy** (effective July 8, 2024) [doc: https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy]:
- #4: never "request or attempt to obtain login credentials … This includes … account access or login tokens".
- #15: use API Data only "as necessary to provide your Application's stated … functionality".
- #16: do not use API Data to "profile Discord users".
- #17–#18: do not sell API Data or give it to data brokers.
- #20: "Do not mine or scrape any data, content, or information available on or through Discord services."

**Self-bots** [doc: https://support.discord.com/hc/en-us/articles/115002192352-Automated-user-accounts-self-bots]: "Automating normal user accounts (generally called "self-bots") outside of the OAuth2/bot API is forbidden, and can result in an account termination if found."

**CDN usage** [doc: `DDOCS:developers/reference.mdx#L344`, `#L364-L389`]:
- "Discord uses ids and hashes to render images in the client. These hashes can be retrieved through various API requests, like Get User."
- **Documented** CDN endpoints include avatars, banners, default avatars, **Avatar Decoration** (`avatar-decoration-presets/{asset}.png`, L376), emoji, app icons and assets, and **Guild Tag Badge** (`guild-tag-badges/{guild_id}/{badge_hash}.png`, L388).
- Nameplates are documented as `collectibles.nameplate.asset` ("path to the nameplate asset") with palette names [doc: `DDOCS:developers/resources/user.mdx#L160-L172`]. Their CDN paths (`assets/collectibles/{asset}static.png` and `…asset.webm`) are **not** in the endpoint table.
- `badge-icons/{hash}.png`, profile-effect, `collectibles-shop` and `clan-badges` paths are **undocumented** (client-internal).

### D.2 Redistributing in git vs referencing at runtime

**Committing Discord artwork to a public GPL repository is high risk.** This covers badge icons, avatar decorations, nameplates (`static.png`, `asset.webm`), profile effects and frames, guild-tag and clan badge art, Discord UI icons and masks (Monitor, `VrHeadsetIcon`, the mobile status mask, presence shapes), client CSS excerpts, the gg sans font, and screenshots used as fixtures.
- It copies "our art and images" without the permission §5 requires, and amounts to "using our intellectual property without permission" under §9.
- The GPL cannot cover these files, so a GPL-labeled repository would misstate their license to downstream users [inf].
- **CSS** copied from Discord's client is Discord's software or design. ToS §6 forbids copying it, and it is also "look and feel" under the brand guidelines.
- **Real users' avatars and banners** are third-party IP under Developer ToS §7(a) and personal API Data under §5(b). Never commit them as fixtures either.

**Fetching at render time from Discord's CDN** with IDs and hashes taken from API Data is the integration pattern Discord's image-formatting docs describe. Guidance:
- Prefer the **documented** endpoints: avatars, banners, decorations, guild-tag badges, emoji, app assets.
- Treat undocumented ones (badge icons, nameplate media, effects) as best-effort, with fallbacks.
- **Re-serving bytes** is required for GitHub, because SVG used as an image cannot load external resources (MDN, B.3). This includes base64-inlining into SVG and proxying, which Lanyard itself does for avatars (A.2.6). Keep it ephemeral and scoped: only the opted-in user's own assets, only for that user's card request, a cache with a TTL, and **purge on opt-out or deletion request** (Developer ToS §5(b)). No bulk mirroring, archives or public asset browsers [inf, risk-minimizing].
- **The residual risk is trade dress.** A pixel-faithful Discord profile popout with Discord's presence icons and colors is exactly what the "look and feel … presence icons" Don't describes. To reduce exposure:
  - make the default theme an original design language;
  - make any "Discord-like" theme opt-in, with a disclaimer;
  - never use the Discord logo or Clyde as Statuscord's own branding;
  - do not bundle gg sans [inf].
- **Naming:** the guidelines forbid product names containing Discord Marks "or any mark that is confusingly similar". "Statuscord" does not contain "Discord", and the "-cord" suffix is common in the ecosystem, but the owner should weigh this [inf; low to moderate].

### D.3 Recommended policy for Statuscord

1. **Git hygiene.**
   - **Never commit** Discord CDN downloads, Discord UI SVGs, masks or CSS, Discord fonts, or real users' images.
   - **Do commit** identifiers and URL templates, for example `public_flags bit → {id, label, icon_hash}` with `https://cdn.discordapp.com/badge-icons/{hash}.png`, nameplate palette names, and guild-tag badge type IDs. Also original CSS and SVG, Apache-2.0 Material Symbols with their license, and **synthetic** fixtures: generated placeholder PNGs and fake snowflakes.
   - Keep the local dumps ignored (`/.assets/` and `/discord-profile-popout.css` already are, `.gitignore` L243-L244). Add a CI or pre-commit check that rejects binary images under source or test paths unless they are allowlisted.
2. **Runtime asset service.**
   - Allowlist hosts: `cdn.discordapp.com` and `media.discordapp.net`, plus `i.scdn.co` for Spotify art.
   - HTTPS only, no redirects, private-IP rejection, magic-byte checks, per-asset and per-card byte budgets.
   - Ephemeral cache: disk or Redis, with short TTLs for user assets, longer for global assets such as badges, never in git.
   - Purge on opt-out; honor deletion requests; inline per request.
3. **Attribution and disclaimer** (README, site footer, SVG `<desc>`): "Statuscord is not affiliated with or endorsed by Discord Inc. Discord, Nitro and related marks, badges, avatar decorations, nameplates and other artwork are property of Discord Inc. and are fetched at runtime from Discord's CDN. User avatars and banners belong to their owners. Platform icons: Google Material Symbols (Apache-2.0)."
4. **Icons.** Ship the C.5 Material Symbols set with `LICENSES/Apache-2.0.txt`, a third-party notice and modification notes. **Remove the Discord-derived Desktop icon.** Draw original status indicators rather than Discord's masks.
5. **Data sources.** Use the bot gateway with opt-in by guild join or OAuth, plus bot `GET /users/{id}` for banner and accent color [doc: `DDOCS:developers/resources/user.mdx#L251-L254`, `#L44-L45`]. Add user-declared KV, as Discord-PULSE does, for bio, pronouns and cosmetics. Third-party mirrors (dstn, Lantern) should be **off by default**, opt-in, and documented as sending user IDs to a third party.
6. **Privacy.** Do not build activity history or "streak" profiles by default (Developer Policy #16). Document the public nature of the data, give an opt-out path, and delete KV on request.

### D.4 Data-access red lines

- Do not use user tokens or automate user accounts (the self-bot rule; Developer Policy #4).
- Do not scrape Discord's client: no fetching of `discord.com/app` bundles to harvest assets or URL patterns in production (ToS §6 and §9; Developer Policy #20).
- Client-only endpoints such as `GET /api/v9/users/{id}/profile` and `GET /api/v9/users/@me/badges` need a user session. **Do not automate them.**
- The local, gitignored `.assets/README.md` describes assets derived from a capture of that profile endpoint and from Discord's web bundle. It is fine as private reference material; it is not a production data path [inf].

### D.5 Current repository observations (read-only)

- `.gitignore` already excludes `rawcurlfetch.txt` (L230), `/.assets/` (L243) and `/discord-profile-popout.css` (L244). I did not open `rawcurlfetch.txt`.
- `.assets/` holds about 1,900 Discord-origin files: badge icons, badge directory SVGs and PNGs, clan badges, nameplates. **Keep it ignored.**
- `.scripts/fetch_assets.py` is untracked and **not** ignored. It downloads from `cdn.discordapp.com` (badge-icons, clan-badges, collectibles) and references `https://discord.com/app`. If it is ever committed, document it as a local research tool; do not run it in production (D.4).

---

## E. Unknowns and open questions

- Whether `api.lanyard.rest` applies edge rate limits [unk]. None appear in source or headers.
- The exact close-code semantics of Bandit's idle timeout [unk]. Code 1002 was observed at about 60 s.
- How the `dcdn.dstn.to` mirror and Lantern obtain profile data [unk]. The mirror's payload shape suggests user-account access [inf].
- Whether Discord considers Lanyard-style public re-exposure of presence compliant under Developer ToS §2(b) and §5(b) [unk]. The user's own direction, by joining and opting in, is the relevant exception. No official Discord statement was found.
- Whether the desktop and VR paths match Discord's *current* production bundle exactly. They match datamined and extracted copies (Canary datamine; "Discord build 681377"). I did not inspect Discord's live bundle.
- Provenance of Vencord's pre-2026 `console` icon (`viewBox 0 0 50 50`) [unk]. It is no longer used.
- Copyrightability of very simple icons and short CSS varies by jurisdiction. The recommendations above minimize risk rather than state legal conclusions.

## Appendix: source index (pinned)

| Item | URL |
|---|---|
| Lanyard README | `LAN:README.md` |
| Lanyard router / util / users | `LAN:lib/api/router.ex`, `LAN:lib/api/util.ex`, `LAN:lib/api/routes/v1/users.ex` |
| Lanyard presence / spotify / activity | `LAN:lib/presence/presence.ex`, `LAN:lib/presence/spotify.ex`, `LAN:lib/presence/activity.ex` |
| Lanyard socket | `LAN:lib/socket/socket_handler.ex` |
| Lanyard gateway | `LAN:lib/gateway/client.ex`, `LAN:lib/gateway/utility.ex` |
| Lanyard KV / Redis | `LAN:lib/kv/interface.ex`, `LAN:lib/connectivity/redis.ex` |
| Lanyard bot | `LAN:lib/bot/commands/*.ex`, `LAN:lib/bot/command_handler.ex`, `LAN:lib/bot/interaction_handler.ex`, `LAN:lib/bot/command_registration.ex`, `LAN:lib/bot/embed.ex` |
| Lanyard avatar proxy | `LAN:lib/api/routes/quicklinks/discord_cdn.ex` |
| Lanyard privacy policy | https://privacy.lanyard.rest/ (last updated July 22, 2026) |
| websock_adapter 0.6.0 | https://github.com/phoenixframework/websock_adapter/blob/0.6.0/lib/websock_adapter.ex (L40-L45, L64) |
| @prequist/lanyard 2.0.0 | https://registry.npmjs.org/@prequist/lanyard/-/lanyard-2.0.0.tgz (`dist/index.d.ts` L60-L174, L325-L351; `dist/index.js` L207-L280) |
| Vencord plugin | `VC:src/plugins/platformIndicators/index.tsx`; history in commits `33c33eb0fd29…` (PR #227), `f6fd7cf37a17…` (PR #1160), `fb30985af83f…` (PR #4036), `2f786a2ee5f4…` |
| Material Icons / Symbols | `MDI:src/social/public/materialicons/24px.svg`; `MDI:symbols/web/sports_esports/materialsymbolsoutlined/sports_esports_fill1_24px.svg`; `MDI:LICENSE`; `MDI:README.md#L136-L140` |
| Discord datamines | tako-discord/discord-asset-datamining@`9f724a07`; Commandtechno/discasset-datamine@`9c0afdba`; Darker-Ink/discord-components@`1f08248f` |
| Discord docs | `DDOCS:developers/resources/user.mdx`; `DDOCS:developers/reference.mdx`; `DDOCS:developers/events/gateway-events.mdx`; `DDOCS:developers/change-log.mdx` |
| Discord policies | https://discord.com/branding; https://discord.com/terms; https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service; https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy; https://support.discord.com/hc/en-us/articles/115002192352-Automated-user-accounts-self-bots |
| FSF license list | https://www.gnu.org/licenses/license-list.html#apache2 |
| MDN SVG-as-image | https://developer.mozilla.org/en-US/docs/Web/SVG/Guides/SVG_as_an_image |
| Vercel OG | https://vercel.com/docs/og-image-generation |
