# Discord presence & profile data: capability matrix for Statuscord

Research date: **2026-12-16**. Scope: what a normal **bot** (no user tokens / no self-bots) connected to the Gateway in a
"home server", plus OAuth2 for opted-in users, can legally and technically get for presence and profile rendering.

> Not legal advice. Policy sections paraphrase/quote Discord's published terms. Have a qualified person review the
> branding and data-sharing points before launch.

## How this was researched

* **Official docs**: the developer docs moved to `https://docs.discord.com/developers/...` (every
  `https://discord.com/developers/docs/...` URL now returns `301` to it, checked 2026-12-16). Source of truth is the
  Mintlify source in [`discord/discord-api-docs`](https://github.com/discord/discord-api-docs), now under
  `developers/**.mdx` (not `docs/`). All doc quotes were checked against commit
  [`b8ab462`](https://github.com/discord/discord-api-docs/tree/b8ab462b1d445a80e7a6235f0ad1a783dc276d25)
  (main on 2026-12-16; SHA-1 of the downloaded files matches that commit).
* **Policies**: fetched via the Zendesk Help Center API of `support-dev.discord.com` / `support.discord.com`
  (the HTML pages return 403 to bots).
* **Client observations**: the public Discord web client at `https://discord.com/app`, build
  `bec3a7710311cabdb79a49cc09f80e4398c48fc3` (`SENTRY_RELEASE 2026-12-15-...-discord_web`), main bundle
  `https://discord.com/assets/web.706b2e7e47d2d23d.js` and CSS `https://discord.com/assets/952007.c35e970d024cff5f.css`.
  These filenames are content-hashed and **will change** with future builds.
* **Community code**: discord-api-types, discord.js, discord.py, JDA, serenity, twilight, discordgo, Vencord, Lanyard
  (links inline).
* **Live probes** (2026-12-16, anonymous `curl`, no tokens): CDN paths were tested only with **public** values: the
  docs' own example hashes, Discord's well-known global badge-icon hashes, and the official *Discord Developers* guild's
  public invite profile. No project-owner data was sent anywhere.

Legend used in every table:

| Label | Meaning |
|---|---|
| **CONFIRMED** | In the official docs, changelog or policy (source cited). Safe to build on. |
| **EXPERIMENTAL** | Undocumented for bots. Seen in payloads, the official client, community libraries or probes. Discord says it can change or vanish without notice. A docs maintainer wrote: *"We only document fields that apps can use and will remain available. You should ignore undocumented fields in responses."* ([PR #7694](https://github.com/discord/discord-api-docs/pull/7694)) |
| **UNSUPPORTED** | Only available through user-account (self-bot) endpoints, or not at all. Off-limits for Statuscord. |

---

## 0. Executive matrix (highlights)

| Capability | Status | Source |
|---|---|---|
| Live `status` (`online`/`idle`/`dnd`/`offline`) via `PRESENCE_UPDATE` (needs `GUILD_PRESENCES`) | CONFIRMED | [Presence Update](https://docs.discord.com/developers/events/gateway-events#presence-update) |
| `client_status` keys `desktop`, `mobile`, `web`, **`vr`** | CONFIRMED (`vr` added 2026-08-03) | [Client Status Object](https://docs.discord.com/developers/events/gateway-events#client-status-object), [PR #8511](https://github.com/discord/discord-api-docs/pull/8511) |
| `client_status.embedded` (console/game) | EXPERIMENTAL (not documented; not in the current web client's enum either) | [Lanyard](https://github.com/Phineas/lanyard/commit/c4f3d88fcdaf2ce9ec6de6d1722b34a3ee148361), [Vencord](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/stores/PresenceStore.d.ts) |
| Activities incl. `status_display_type`, `details_url`, `state_url`, `assets.large_url/small_url/invite_cover_image`, `flags`, `emoji`, `created_at`, `party` | CONFIRMED | [Activity Object](https://docs.discord.com/developers/events/gateway-events#activity-object) |
| Activity `platform`, `sync_id`, `session_id`, `id` | EXPERIMENTAL | [discord-api-types](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/gateway.ts) |
| Activity button **labels** only (no URLs) | CONFIRMED | [Activity Buttons](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-buttons) |
| Custom status (type 4) can be **withheld** (Profile Privacy, >200-member guilds) | CONFIRMED | [Changelog 2026-09-17](https://docs.discord.com/developers/change-log) |
| User: id, username, discriminator, global_name, avatar, banner, accent_color, public_flags, avatar_decoration_data, collectibles.nameplate, primary_guild | CONFIRMED | [User Object](https://docs.discord.com/developers/resources/user#user-object) |
| `premium_type` (Nitro) | CONFIRMED but **returns 0** unless the `identify.premium` scope is granted (approved partners only) | [Changelog 2026-05-05](https://docs.discord.com/developers/change-log) |
| `display_name_styles` (font/effect/colors), `avatar_decoration_data.expires_at`, nameplate `expires_at` | EXPERIMENTAL (appear in official *example payloads*, but not in field tables) | [Components reference examples](https://docs.discord.com/developers/components/reference), [Lanyard live sample](https://api.lanyard.rest/v1/users/94490510688792576), [Vencord types](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/common/Channel.d.ts) |
| Bio, pronouns, theme colors, profile effects, badge directory (Nitro tenure, boost level, quests, orbs, gifting, account age, streaming, game time/variety…), other users' connections | **UNSUPPORTED** | not in docs; see §3 |
| Opted-in user's **own** connections (`connections` scope) | CONFIRMED | [Get Current User Connections](https://docs.discord.com/developers/resources/user#get-current-user-connections) |
| CDN avatar/banner/member avatar/member banner/decoration/guild tag badge/app asset/emoji/sticker | CONFIRMED | [Image Formatting](https://docs.discord.com/developers/reference#image-formatting) |
| CDN `clan-badges/…`, `assets/collectibles/…` (nameplate), `badge-icons/…`, decoration `?passthrough=` | EXPERIMENTAL (work today) | probes §4 |
| Status-dot colors **online `#45a366`, idle `#ffc04e`** (owner's belief) | Verified in the current web client (not an official brand spec) | §7 |

---

## 1. Gateway presence

### 1.1 `PRESENCE_UPDATE` (dispatch) — CONFIRMED

Source: [gateway-events#presence-update](https://docs.discord.com/developers/events/gateway-events#presence-update)
(`developers/events/gateway-events.mdx` ~L1244).

* Requires the `GUILD_PRESENCES` intent. The event *"is sent when a user's presence or info, such as name or avatar, is
  updated."*
* Warning from the docs: the `user` object *"can be partial, the only field which must be sent is the `id` field …
  no fields are required, and the types of the fields are **not** validated."* Parse defensively.

| Field | Type | Notes |
|---|---|---|
| `user` | user object (partial) | only `id` guaranteed |
| `guild_id` | snowflake | |
| `status` | string | `"idle"`, `"dnd"`, `"online"`, or `"offline"` |
| `activities` | array of activity objects | |
| `client_status` | Client Status object | per-platform status |

`roles`, `premium_since` and `nick` were **removed** from Presence Update long ago (changelog, "Gateway v6 Intent
Restrictions" era; `developers/change-log.mdx` L4478). Do not expect them there.

The **"invisible"** status is only for sending. It is described as *"Invisible and shown as offline"*, so bots see
invisible users as `offline` ([Status Types](https://docs.discord.com/developers/events/gateway-events#update-presence-status-types)).
**"streaming"** is never sent as a `status` value. The official client works it out itself when a streaming activity is
present (see §7).

### 1.2 Client Status object

Source: [gateway-events#client-status-object](https://docs.discord.com/developers/events/gateway-events#client-status-object).
*"Active sessions are indicated with an "online", "idle", or "dnd" string per platform. If a user is offline or
invisible, the corresponding field is not present."*

| Key | Status | Evidence |
|---|---|---|
| `desktop` | CONFIRMED | docs: "desktop (Windows, Linux, Mac) application session" |
| `mobile` | CONFIRMED | docs: "mobile (iOS, Android) application session" |
| `web` | CONFIRMED | docs: "web (browser, bot user) application session" |
| `vr` | **CONFIRMED** since 2026-08-03 | docs: "active virtual reality application session". Added by commit [244b6fc](https://github.com/discord/discord-api-docs/commit/244b6fced882e5a84baf9d92ef273201385423e7) / [PR #8511](https://github.com/discord/discord-api-docs/pull/8511), with no changelog entry. Also in [discord-api-types `GatewayPresenceClientStatus.vr`](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/gateway.ts) (added 2026-08-06), [twilight](https://github.com/twilight-rs/twilight/blob/main/twilight-model/src/gateway/presence/client_status.rs), and Lanyard `active_on_discord_vr` ([commit 6d4dcf6](https://github.com/Phineas/lanyard/commit/6d4dcf616a9f7ef64b9842380a08c45fca2c00d5), 2026-03-04, "for when `client_status` has `vr`"). The web client has `ClientTypes.VR="vr"`, `PresenceStore.isVROnline()` and a `STATUS_ONLINE_VR` avatar mask ([web.js](https://discord.com/assets/web.706b2e7e47d2d23d.js)). |
| `embedded` | **EXPERIMENTAL** | Not documented. Lanyard (a bot-token service) added `active_on_discord_embedded` on 2025-05-01 ([commit c4f3d88](https://github.com/Phineas/lanyard/commit/c4f3d88fcdaf2ce9ec6de6d1722b34a3ee148361)). Vencord's client typings include `DiscordPlatform = "desktop" \| "mobile" \| "web" \| "embedded" \| "vr"` with the tooltip "Embedded (Console or Game)" ([PresenceStore.d.ts](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/stores/PresenceStore.d.ts), [platformIndicators](https://github.com/Vendicated/Vencord/blob/main/src/plugins/platformIndicators/index.tsx)). **However**, the current official web client's client-type enum is `DESKTOP="desktop", WEB="web", MOBILE="mobile", VR="vr", UNKNOWN="unknown"`. It has no `embedded` (web.js build `bec3a77`; the only `"embedded"` there is the *activity platform* enum). Whether bots receive it today is **unknown**. Accept it if present; never require it. |

Community library coverage (useful for knowing what parsers will drop):
discord.py `ClientStatus` has only desktop/mobile/web
([presences.py](https://github.com/Rapptz/discord.py/blob/master/discord/presences.py)).
JDA `ClientType` is DESKTOP/MOBILE/WEB/UNKNOWN
([ClientType.java](https://github.com/discord-jda/JDA/blob/master/src/main/java/net/dv8tion/jda/api/entities/ClientType.java)).
serenity and discordgo have desktop/mobile/web only
([serenity](https://github.com/serenity-rs/serenity/blob/current/src/model/gateway.rs),
[discordgo](https://github.com/bwmarrin/discordgo/blob/master/structs.go)).
discord.js passes the raw `client_status` object through, but its typedef and `equals()` only know web/mobile/desktop
([Presence.js](https://github.com/discordjs/discord.js/blob/main/packages/discord.js/src/structures/Presence.js)).
**Recommendation:** store `client_status` as an open map.

Client rendering rule (EXPERIMENTAL; mirrors the official client, web.js `PresenceStore`):
`isMobileOnline = mobile === "online" && desktop !== "online" && vr !== "online"` and
`isVROnline = vr === "online"`. The client draws the phone or VR avatar mask only when the overall status is `online`.

### 1.3 Activity object — CONFIRMED fields

Source: [gateway-events#activity-object](https://docs.discord.com/developers/events/gateway-events#activity-object)
(~L1278–1475).

| Field | Type | Notes |
|---|---|---|
| `name` | string | |
| `type` | integer | see 1.4 |
| `url?` | ?string | stream URL, validated when type is 1. *"Only `https://twitch.tv/` and `https://youtube.com/` urls will work."* |
| `created_at` | integer | Unix **ms** when added to the session |
| `timestamps?` | `{start?, end?}` | Unix **ms**. Listening/Watching can include both to show a time bar |
| `application_id?` | snowflake | |
| `status_display_type?` | ?integer | 0 Name, 1 State, 2 Details: which field the member-list status text uses (changelog 2025-07-17 "Clickable Links and Customizable Statuses in Rich Presence") |
| `details?` | ?string | |
| `details_url?` | ?string | link on the details text (changelog 2025-07-17 / 2025-08-11) |
| `state?` | ?string | party status, or custom-status text |
| `state_url?` | ?string | link on the state text |
| `emoji?` | ?`{name, id?, animated?}` | custom-status emoji |
| `party?` | `{id?, size?: [current, max]}` | |
| `assets?` | see 1.5 | |
| `secrets?` | `{join?, spectate?, match?}` | |
| `instance?` | boolean | |
| `flags?` | integer | see 1.6 |
| `buttons?` | see 1.7 | max 2 |

*"Bot users are only able to set `name`, `state`, `type`, and `url"`* (for the bot's own presence). Own-presence updates
are limited: *"Clients may only update their game status 5 times per 20 seconds."*

**EXPERIMENTAL activity fields** (sent but undocumented): `id`, `sync_id` ("The Spotify song id"), `platform`,
`session_id`. These are marked `@unstable` in
[discord-api-types `GatewayActivity`](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/gateway.ts).
discord.js documents `syncId` as "not documented by Discord … track id in spotify activities".
Lanyard's README example (received by a bot) shows a Spotify activity with `"id": "spotify:1"`, `sync_id`, `session_id`,
`party.id: "spotify:<user_id>"`, `flags: 48` ([Lanyard README](https://github.com/Phineas/lanyard/blob/main/README.md)).

**Activity `platform` values** (EXPERIMENTAL, undocumented): the web client enum is
`xbox, desktop, samsung, ios, android, ps4, ps5, embedded, meta_quest` (web.js build `bec3a77`).
discord-api-types `ActivityPlatform` lists the same values minus `meta_quest`, and warns "might be inaccurate".

### 1.4 Activity types — CONFIRMED

| ID | Name | Format |
|---|---|---|
| 0 | Playing | Playing `{name}` |
| 1 | Streaming | Streaming `{details}` |
| 2 | Listening | Listening to `{name}` |
| 3 | Watching | Watching `{name}` |
| 4 | Custom | `{emoji}` `{state}` |
| 5 | Competing | Competing in `{name}` |

Source: [Activity Types](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-types).

**Privacy filter (CONFIRMED, 2026-09-17):** *"If the presence author's Profile Privacy Setting is set to `Friends Only`,
or to `Friends & Small Servers Only` in a guild with more than 200 members, their custom status (activity type `4`) is
omitted from `activities` … This applies to any subscription to the guild's presence, including bots and apps."*
Other activity types are not affected by this, but *"may be controlled by Activity Sharing settings"*
([changelog "Custom Status Hidden by Profile Privacy Settings"](https://docs.discord.com/developers/change-log),
[commit e87d210](https://github.com/discord/discord-api-docs/commit/e87d2103a1200f6c8a4cf1f312a9e750c88a7c1c)).
The age-assurance rollout says the same for teens using Private Profiles: *"PRESENCE_UPDATE and GUILD_CREATE presences
may arrive without custom_status"* in servers with 200+ members
([Age Assurance: What Developers Need to Know](https://support-dev.discord.com/hc/en-us/articles/38338398970263)).
Profile Privacy also hides custom status, pronouns, badges, connected accounts, bio, widgets and wishlists from
non-friends in the client
([Profile Privacy Setting](https://support.discord.com/hc/en-us/articles/38859942749463)).

### 1.5 Activity assets and image keys

CONFIRMED structure ([Activity Assets](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-assets)):
`large_image?`, `large_text?`, `large_url?`, `small_image?`, `small_text?`, `small_url?`, `invite_cover_image?`
(game-invite banner).

CONFIRMED key formats ([Activity Asset Image](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-asset-image)).
The docs warn the value is *"user-specifiable and not sanitized"*:

| Type | Format | URL |
|---|---|---|
| Application Asset | `{application_asset_id}` | `https://cdn.discordapp.com/app-assets/{application_id}/{asset_id}.png` ([Image Formatting](https://docs.discord.com/developers/reference#image-formatting)) |
| Media Proxy Image | `mp:{image_id}` | `https://media.discordapp.net/{image_id}`. *"You will only receive the `mp:` prefix via the gateway."* External-URL assets may be GIF, animated WebP or AVIF; uploaded assets are PNG/JPEG/WebP, not animated. |

EXPERIMENTAL prefixes. These are third-party CDNs, not Discord's; the conversions below copy the official web client's
`ApplicationAssetUtils` (web.js build `bec3a77`):

| Prefix | Client conversion | Note |
|---|---|---|
| `spotify:{id}` | `https://i.scdn.co/image/{id}` | same in [discord.js](https://github.com/discordjs/discord.js/blob/main/packages/discord.js/src/structures/Presence.js) |
| `twitch:{login}` | `https://static-cdn.jtvnw.net/previews-ttv/live_user_{login}-{w}x{h}.jpg` (client requires a `[w,h]` size) | discord.js uses `live_user_{id}.png` |
| `youtube:{id}` | `https://i.ytimg.com/vi/{id}/hqdefault_live.jpg` | |
| `mp:{path}` | `https://media.discordapp.net/{path}`; if `.gif` the client adds `format=webp&animated=true`, if `.webp`/`.avif` it adds `animated=true` | the base mapping is CONFIRMED (above); the query params are client behaviour |
| (no prefix) | `https://cdn.discordapp.com/app-assets/{application_id}/{key}.png?size=N` | CONFIRMED |

If an activity has an `application_id` but no assets, the client shows the application icon
(`app-icons/{application_id}/{icon}.png`, CONFIRMED path). Getting **another** application's icon hash or asset list
needs `GET /api/v10/applications/{id}/rpc` and `GET /api/v10/oauth2/applications/{id}/assets`. Both answered `200`
without auth on 2026-12-16 but are **not documented** (EXPERIMENTAL).

### 1.6 Activity flags — CONFIRMED

| Name | Value |
|---|---|
| INSTANCE | `1 << 0` |
| JOIN | `1 << 1` |
| SPECTATE | `1 << 2` |
| JOIN_REQUEST | `1 << 3` |
| SYNC | `1 << 4` |
| PLAY | `1 << 5` |
| PARTY_PRIVACY_FRIENDS | `1 << 6` |
| PARTY_PRIVACY_VOICE_CHANNEL | `1 << 7` |
| EMBEDDED | `1 << 8` |

Source: [Activity Flags](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-flags).
The `EMBEDDED` *activity flag* is unrelated to the undocumented `client_status.embedded` key.

### 1.7 Activity buttons — CONFIRMED

*"When received over the gateway, the `buttons` field is an array of strings, which are the button labels. Bots cannot
access a user's activity button URLs."* When sending: `{label (1–32 chars), url (1–512 chars)}`, max 2
([Activity Buttons](https://docs.discord.com/developers/events/gateway-events#activity-object-activity-buttons)).
Statuscord can render button labels but **cannot link them** (UNSUPPORTED).

### 1.8 Privileged intents — CONFIRMED

Intents ([Gateway Intents](https://docs.discord.com/developers/events/gateway#gateway-intents)):
`GUILDS (1 << 0)`, `GUILD_MEMBERS (1 << 1)` (privileged: `GUILD_MEMBER_ADD/UPDATE/REMOVE`),
`GUILD_PRESENCES (1 << 8)` (privileged: `PRESENCE_UPDATE`).
Passing a privileged intent that is not enabled or approved closes the connection with **4014**.

Approval rules (changed **2026-06-10**; the old "<100 servers" rule no longer gates privileged intents):

| Situation | Rule | Source |
|---|---|---|
| App reaches **< 10,000 unique users** across all its servers | toggle the intents in the Developer Portal; no review | [Privileged Intents](https://docs.discord.com/developers/events/gateway#privileged-intents), [support-dev 40281523410967](https://support-dev.discord.com/hc/en-us/articles/40281523410967) |
| **≥ 10,000 users** | apply for review; **90 days** from notification; the app keeps working and can keep growing during review | same + [Getting Started with Privileged Intent Review](https://docs.discord.com/developers/gateway/getting-started-with-privileged-intent-review) |
| Access granted after review | **re-apply annually** | same |
| App Verification | now separate from intent review. Verification is still described as *"required for apps in 100+ guilds"* (a one-home-server bot does not hit this) | [Gateway Intents](https://docs.discord.com/developers/events/gateway#gateway-intents), [changelog 2026-06-10](https://docs.discord.com/developers/change-log) |
| Usage rule | *"You may only enable a privileged intent if your use case requires it to function and is consistent with our Developer Policy."* The review asks for data-handling and retention details | [Privileged Intents](https://docs.discord.com/developers/events/gateway#privileged-intents), review guide |

The review guide says presence data *"is not available through any other means"* and that `GET /users/{id}` gives
*"basic profile information (username, avatar, banner) without the intent"*
([You Might Not Need a Privileged Intent](https://docs.discord.com/developers/gateway/you-might-not-need-a-privileged-intent)).
Discord does not show an app's user count in the portal. The home server's member count drives the 10k threshold.

### 1.9 How presences arrive — CONFIRMED

| Mechanism | Behaviour | Source |
|---|---|---|
| Identify `large_threshold` | 50–250 (default 50): *"total number of members where the gateway will stop sending offline members in the guild member list"* | [Identify](https://docs.discord.com/developers/events/gateway-events#identify) |
| `READY` | contains only *unavailable* guild stubs; real data arrives in `GUILD_CREATE` | [Ready](https://docs.discord.com/developers/events/gateway-events#ready) |
| `GUILD_CREATE` | `members` plus `presences` (partial presence updates). *"will only include non-offline members if the size is greater than `large threshold`."* Without `GUILD_PRESENCES`, **or if the guild has over 75k members**, members and presences only contain the bot and users in voice | [Guild Create](https://docs.discord.com/developers/events/gateway-events#guild-create) |
| `PRESENCE_UPDATE` | incremental changes, incl. transitions to `offline` | §1.1 |
| `GUILD_MEMBER_ADD/UPDATE` | need `GUILD_MEMBERS`. `GUILD_MEMBER_UPDATE` *"will also fire when the user object of a guild member changes"* | [Guild Member Update](https://docs.discord.com/developers/events/gateway-events#guild-member-update) |
| **Op 8 Request Guild Members** | `presences: true` requires `GUILD_PRESENCES`. A full list (`query: ""`, `limit: 0`) requires `GUILD_MEMBERS`. One `guild_id` per request; prefix `query` max 100 results; `user_ids` max 100. Replies come as `GUILD_MEMBERS_CHUNK` (≤1000 members per chunk, `chunk_index/chunk_count`, `not_found`, `presences`). `nonce` ≤ 32 bytes | [Request Guild Members](https://docs.discord.com/developers/events/gateway-events#request-guild-members), [Guild Members Chunk](https://docs.discord.com/developers/events/gateway-events#guild-members-chunk) |
| Op 8 rate limit | requesting **all** members: **1 request per guild per bot every 30 s**. Excess requests get a `RATE_LIMITED` dispatch `{opcode: 8, retry_after, meta: {guild_id, nonce?}}` | [changelog 2025-08-14](https://docs.discord.com/developers/change-log), [Rate Limited](https://docs.discord.com/developers/events/gateway-events#rate-limited) |
| Offline users | `status: "offline"`; offline/invisible platforms are absent from `client_status`. In a guild above `large_threshold`, a member with no presence in `GUILD_CREATE` should be treated as offline (an inference from the doc text) | §1.1, §1.2 |

Reference implementation (EXPERIMENTAL pattern, not official): Lanyard identifies with
`GUILDS | GUILD_MEMBERS | GUILD_PRESENCES | GUILD_MESSAGES | DIRECT_MESSAGES` and `large_threshold: 250`. On
`GUILD_CREATE` it sends op 8 `{query:"", limit:0, presences:true}`. On `GUILD_MEMBER_ADD` it sends op 8
`{user_ids:[id], limit:1, presences:true}`
([lib/gateway/client.ex](https://github.com/Phineas/lanyard/blob/main/lib/gateway/client.ex)).

Other Gateway limits (CONFIRMED, [Gateway](https://docs.discord.com/developers/events/gateway)):
**120 gateway sends per connection per 60 s** (going over means an immediate disconnect),
**1000 IDENTIFY per 24 h** (going over resets the token), and the `max_concurrency` identify bucket.

---

## 2. User object and guild member object

### 2.1 User object fields by context

Source: [User Object](https://docs.discord.com/developers/resources/user#user-object) (`developers/resources/user.mdx`
L30–93). The docs give a "Required OAuth2 Scope" per field. They do **not** list which fields `GET /users/{id}` returns to
a bot. Where a column says "observed", the evidence is community-sourced.

| Field | Docs scope | OAuth `GET /users/@me` | Bot `GET /users/{id}` | Gateway member/presence `user` | Status / notes |
|---|---|---|---|---|---|
| `id`, `username`, `discriminator`, `global_name`, `avatar` | identify | yes | yes | yes (presence user may be partial) | CONFIRMED. Migrated users have `discriminator: "0"` ([changelog, unique usernames](https://docs.discord.com/developers/change-log)) |
| `bot?`, `system?` | identify | yes | yes | yes | CONFIRMED |
| `banner?`, `accent_color?` | identify | yes | yes ("username, avatar, banner": [guide](https://docs.discord.com/developers/gateway/you-might-not-need-a-privileged-intent)) | **not sent** (observed: discord.js "The user must be force fetched for this property", [User.js](https://github.com/discordjs/discord.js/blob/main/packages/discord.js/src/structures/User.js); also absent from the [Lanyard live sample](https://api.lanyard.rest/v1/users/94490510688792576)) | CONFIRMED field; refresh it with REST |
| `public_flags?` | identify | yes | yes | yes | CONFIRMED (bits in 2.2) |
| `flags?`, `locale?`, `mfa_enabled?` | identify | yes | not documented for other users (unknown) | — | CONFIRMED for `@me` |
| `email?`, `verified?` | email | with `email` scope | no | no | CONFIRMED |
| `premium_type?` | **identify.premium** | **`0`** unless the app is approved for `identify.premium` (*"only available to approved partners"*) | — | — | CONFIRMED (2026-05-05, [commit 78c8cb1](https://github.com/discord/discord-api-docs/commit/78c8cb182920d699dc5ecc5d8bdc6ff59a9d9efd)) |
| `avatar_decoration_data?` | identify | yes | yes | yes (Lanyard sample) | CONFIRMED: `{asset, sku_id}` only |
| `collectibles?` | identify | yes | yes | yes | CONFIRMED: `{nameplate?: {sku_id, asset, label, palette}}` |
| `primary_guild?` | identify | yes | yes | yes | CONFIRMED: `{identity_guild_id, identity_enabled, tag, badge}` |
| `display_name_styles` | — | — | — | **seen in bot gateway data** (Lanyard passes `member.user` through unchanged; sample shows `"display_name_styles": null`) | EXPERIMENTAL. Not in the User field table, but it **does appear in official example payloads**: the interaction `resolved.users` examples in [Components reference](https://docs.discord.com/developers/components/reference) (`developers/components/reference.mdx` ~L823) show `"display_name_styles": {"colors": [16777215], "effect_id": 4, "font_id": 3}`. Same shape as the client typing ([Vencord Channel.d.ts](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/common/Channel.d.ts)). The id→font/effect mapping is **undocumented/unknown**. In 2025-07 a maintainer called it a likely experiment ([PR #7694](https://github.com/discord/discord-api-docs/pull/7694)) |
| `display_name`, `clan` | — | — | — | seen (`clan: null` also appears in the official example payloads above) | EXPERIMENTAL. `clan` is the deprecated predecessor of `primary_guild` ([PR #7694](https://github.com/discord/discord-api-docs/pull/7694)); use `global_name` and `primary_guild` |
| `avatar_decoration_data.expires_at`, nameplate `expires_at`/`type` | — | — | — | nameplate `expires_at: null` and an a11y-key `label` (e.g. `"COLLECTIBLES_SPELL_WHITE_MANA_NP_A11Y"`) appear in the same official example payload | EXPERIMENTAL ([Vencord](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/common/Channel.d.ts)) |

Animated avatars and banners have hashes that start with `a_` (CONFIRMED, §4).

**Primary guild / server tag** (CONFIRMED, [User Primary Guild](https://docs.discord.com/developers/resources/user#user-object-user-primary-guild)):
`identity_guild_id` ?snowflake; `identity_enabled` ?boolean, which is *"null if the system clears the identity … false if
the user manually removes their tag"*; `tag` ?string (≤4 chars); `badge` ?string (badge hash). Render the tag only when
`identity_enabled === true`. Guild tags were documented on 2025-07-02
([changelog "Gradient Roles and Guild Tags"](https://docs.discord.com/developers/change-log)).

**Nameplate** (CONFIRMED, [Nameplate](https://docs.discord.com/developers/resources/user#nameplate)):
`sku_id`; `asset`, a path such as `nameplates/nameplates/twilight/`; `label` (*"Currently unused"*); `palette`, one of
`crimson, berry, sky, teal, forest, bubble_gum, violet, cobalt, clover, lemon, white`. The docs link `asset` to Image
Formatting, but **there is no nameplate row there** (see §4).

### 2.2 User flags (`public_flags`) — CONFIRMED list

Source: [User Flags](https://docs.discord.com/developers/resources/user#user-object-user-flags). Badge names come from
[Discord Profile Badges: What Each Badge Means](https://support.discord.com/hc/en-us/articles/44369363856663)
(updated 2026-12-15).

| Bit | Name | Docs description | Visible profile badge? |
|---|---|---|---|
| `1 << 0` | STAFF | Discord Employee | Yes: "Discord Staff" |
| `1 << 1` | PARTNER | Partnered Server Owner | Yes: "Partnered Server Owner" (legacy) |
| `1 << 2` | HYPESQUAD | HypeSquad Events Member | Yes: "HypeSquad Events" (legacy) |
| `1 << 3` | BUG_HUNTER_LEVEL_1 | Bug Hunter Level 1 | Yes: "Bug Hunter" |
| `1 << 6` | HYPESQUAD_ONLINE_HOUSE_1 | House Bravery Member | Yes: HypeSquad House (legacy) |
| `1 << 7` | HYPESQUAD_ONLINE_HOUSE_2 | House Brilliance Member | Yes: HypeSquad House (legacy) |
| `1 << 8` | HYPESQUAD_ONLINE_HOUSE_3 | House Balance Member | Yes: HypeSquad House (legacy) |
| `1 << 9` | PREMIUM_EARLY_SUPPORTER | Early Nitro Supporter | Yes: "Early Supporter" (legacy) |
| `1 << 10` | TEAM_PSEUDO_USER | User is a team | No |
| `1 << 14` | BUG_HUNTER_LEVEL_2 | Bug Hunter Level 2 | Yes: "Golden Bug Hunter" |
| `1 << 16` | VERIFIED_BOT | Verified Bot | Not listed as a profile badge (app verification mark) |
| `1 << 17` | VERIFIED_DEVELOPER | Early Verified Bot Developer | Documented flag, but **not listed** in the current badge article (display status unknown) |
| `1 << 18` | CERTIFIED_MODERATOR | Moderator Programs Alumni | Yes: "Moderator Program Alumni" (legacy) |
| `1 << 19` | BOT_HTTP_INTERACTIONS | HTTP-interactions bot | No |

* `1 << 22 ACTIVE_DEVELOPER` was **removed from the docs on 2026-03-30**
  ([commit 10f9a02](https://github.com/discord/discord-api-docs/commit/10f9a02aed744ca62a98a70f5d06cdcd143d749c)).
  discord-api-types marks it `@deprecated` and the current badge article does not list it. Treat as EXPERIMENTAL/legacy.
* Undocumented bits known to discord-api-types (`@unstable`): `1<<4` MFA_SMS, `1<<5` PREMIUM_PROMO_DISMISSED,
  `1<<13` HAS_UNREAD_URGENT_MESSAGES, `1<<20` SPAMMER, `1<<21` DISABLE_PREMIUM, `1<<44` QUARANTINED,
  `1<<50` COLLABORATOR, `1<<51` RESTRICTED_COLLABORATOR
  ([user.ts](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/user.ts)). Do not render them.
* Users can **hide** badges on their Discord profile (*"Everyone can hide badges"*,
  [How to Manage Your Discord Profile Badges](https://support.discord.com/hc/en-us/articles/44393096706583)).
  `public_flags` does not show this choice, so Statuscord should let users pick which flag badges to display.

### 2.3 Guild Member object (home-server specific) — CONFIRMED

Source: [Guild Member Object](https://docs.discord.com/developers/resources/guild#guild-member-object).

| Field | Use for profile cards |
|---|---|
| `nick?` | per-guild nickname |
| `avatar?` / `banner?` | per-guild avatar/banner hashes (CDN `guilds/{guild_id}/users/{user_id}/avatars/{hash}` and `…/banners/{hash}`) |
| `roles` | role ids. Role objects carry `colors` (gradient; `color` is deprecated) per the 2025-07-02 changelog |
| `joined_at`, `premium_since?` | `premium_since` = boosting **this** guild only |
| `flags` | guild member flags (e.g. `AUTOMOD_QUARANTINED_GUILD_TAG` `1 << 10`) |
| `avatar_decoration_data?`, `collectibles?` | per-guild decoration/collectibles |
| `communication_disabled_until?`, `pending?`, `deaf`, `mute`, `permissions?` | not profile data |

**Per-guild bio is write-only for the bot's own member** (`PATCH /guilds/{guild.id}/members/@me` accepts `bio`, since
2025-09-10; [Modify Current Member](https://docs.discord.com/developers/resources/guild#modify-current-member)). Other
members' bios are not readable (UNSUPPORTED).

---

## 3. Profile fields not exposed to bots/OAuth — UNSUPPORTED

A full-text search of the docs source (`developers/**`, `snippets/**` at `b8ab462`, 2026-12-16) finds no mention of
user `pronouns`, `theme_colors`, `profile_effect`, a user `bio`, `/users/{id}/profile`, `badge-icons`, `clan-badges`,
`collectibles/nameplates` or `passthrough=`. The only hits are an unrelated use of "pronounced" and the
`display_name_styles` example payloads noted in §2.1. The `collectibles` docs explicitly say they exclude *"Avatar Decorations and Profile Effects"*
([Collectibles](https://docs.discord.com/developers/resources/user#collectibles)). The Developers docs warn against
automating user accounts (*"self-bots"*) ([Bot vs User Accounts](https://docs.discord.com/developers/topics/oauth2#bot-vs-user-accounts)),
so the only route to these fields, a user token, is off-limits.

| Field / feature | Where the client gets it (observed) | Status for Statuscord |
|---|---|---|
| Bio / About Me (global and per-guild) | `GET /api/v9/users/{id}/profile` (user token) | UNSUPPORTED. Discord staff in [issue #3095](https://github.com/discord/discord-api-docs/issues/3095) (2021): banners would be serialized, *"As for bios … we're not comfortable making those accessible right now."* Still not exposed in 2026 |
| Pronouns | profile endpoint | UNSUPPORTED |
| Profile theme colors | profile endpoint | UNSUPPORTED (only `accent_color`, the banner color, is CONFIRMED) |
| Profile effects | profile endpoint | UNSUPPORTED (excluded from `collectibles`) |
| Badge directory: Nitro (+tenure), Server Booster (+streak level), Account Age, Game Time, Game Variety, Gifting, Orbs, Quests, Streaming, Last Meadow Online, Legacy Username | `badges[]` in the profile response, `GET /api/v9/users/@me/badges` (see `.assets/README.md`) | UNSUPPORTED. These badges are listed in the [badge article](https://support.discord.com/hc/en-us/articles/44369363856663) but have no flag or field. Partial substitutes: account creation time is derivable from the snowflake id ([Snowflakes](https://docs.discord.com/developers/reference#snowflakes)), but badge level thresholds are **unknown**. Boosting is visible only for the home guild (`premium_since`). Nitro needs `identify.premium` (partners only) |
| Connected accounts of *other* users | profile endpoint | UNSUPPORTED |
| Opted-in user's **own** connections | `GET /users/@me/connections` + `connections` scope | **CONFIRMED** ([Get Current User Connections](https://docs.discord.com/developers/resources/user#get-current-user-connections)). Fields: `id, name, type, revoked?, integrations?, verified, friend_sync, show_activity, two_way_link, visibility` (0 None = only the owner, 1 Everyone). Services: amazon-music, bungie, bluesky, crunchyroll, domain, ebay, epicgames, facebook, github, instagram\*, mastodon, paypal, playstation, reddit, roblox, spotify, skype\*, steam, tiktok, twitch, twitter (X), xbox, youtube (\* = can no longer be added). Riot/LoL connections are no longer returned (from 2026-07-10) and neither is Battle.net (from 2026-09-22) ([changelog](https://docs.discord.com/developers/change-log)). Recommend showing only `visibility: 1` entries the user picks |
| Activity button URLs | — | UNSUPPORTED (labels only, §1.7) |
| Nitro subscription level | `premium_type` | effectively UNSUPPORTED (`0` without `identify.premium`) |
| Game Stats Widgets on profiles | Application Identity Profile API | CONFIRMED but only for **claimed games** writing their own players' data ([changelog 2026-08-26](https://docs.discord.com/developers/change-log)). Not relevant to reading other profiles |
| `activities.read` ("Now Playing/Recently Played") | OAuth scope | *"not currently available for apps"* ([OAuth2 Scopes](https://docs.discord.com/developers/topics/oauth2#shared-resources-oauth2-scopes)) |

---

## 4. CDN image formatting

Base `https://cdn.discordapp.com/`. Formats are picked by extension; `?size=` accepts *"any power of two between 16
and 4096."* Hashes beginning `a_` are animated: *"These images can be retrieved as animated WebP or AVIF using the
`.webp` or `.avif` file extension and `?animated=true` querystring parameter"*. AVIF output arrived on **2026-12-04**.
Formats: JPEG `.jpg/.jpeg`, PNG, WebP, AVIF, GIF, Lottie `.json`. Source: [Image Formatting](https://docs.discord.com/developers/reference#image-formatting)
(`developers/reference.mdx` L336–402).

### 4.1 Official templates (CONFIRMED)

| Type | Path | Formats |
|---|---|---|
| User Avatar | `avatars/{user_id}/{user_avatar}.png` (animated: `.webp?animated=true`, `.avif?animated=true`, `.gif`) | PNG, JPEG, WebP, AVIF, GIF |
| Default User Avatar | `embed/avatars/{index}.png`, index = **`(user_id >> 22) % 6`** for migrated users, **`discriminator % 5`** for legacy users; `size` ignored | PNG only (probe: `0.webp` → 404; `6.png` → 404) |
| User Banner | `banners/{user_id}/{user_banner}.png` | PNG, JPEG, WebP, AVIF, GIF |
| Guild Member Avatar | `guilds/{guild_id}/users/{user_id}/avatars/{member_avatar}.png` | PNG, JPEG, WebP, AVIF, GIF |
| Guild Member Banner | `guilds/{guild_id}/users/{user_id}/banners/{member_banner}.png` | PNG, JPEG, WebP, AVIF, GIF |
| Avatar Decoration | `avatar-decoration-presets/{avatar_decoration_data.asset}.png` | PNG |
| **Guild Tag Badge** | `guild-tag-badges/{guild_id}/{badge_hash}.png` | PNG, JPEG, WebP, AVIF |
| Application Asset | `app-assets/{application_id}/{asset_id}.png` | PNG, JPEG, WebP, AVIF |
| Application Icon / Cover | `app-icons/{application_id}/{icon or cover_image}.png` | PNG, JPEG, WebP, AVIF |
| Achievement Icon | `app-assets/{application_id}/achievements/{achievement_id}/icons/{icon_hash}.png` | PNG, JPEG, WebP, AVIF |
| Custom Emoji | `emojis/{emoji_id}.png` (recommended `.webp`, animated `.webp?animated=true`, [Emoji Formats](https://docs.discord.com/developers/resources/emoji#emoji-object-emoji-formats)) | PNG, JPEG, WebP, AVIF, GIF |
| Sticker | `stickers/{sticker_id}.png` (PNG/APNG), `.json` (Lottie), `.gif`; GIF stickers live at `https://media.discordapp.net/stickers/{id}.gif`; `size` ignored | PNG, Lottie, GIF |
| Role Icon | `role-icons/{role_id}/{role_icon}.png` | PNG, JPEG, WebP, AVIF |
| Guild Icon / Banner / Splash | `icons/…`, `banners/{guild_id}/…`, `splashes/…` | see docs |
| Media proxy (activity `mp:`) | `https://media.discordapp.net/{image_id}` | §1.5 |

### 4.2 Client-observed patterns compared (probes 2026-12-16)

| Pattern | Official? | Probe result |
|---|---|---|
| `https://cdn.discordapp.com/clan-badges/{guild_id}/{badge}.png?size=16` | **EXPERIMENTAL alias** of the official `guild-tag-badges/…` | Using the public *Discord Developers* guild profile (`613425648685547541`, tag `CODE`, `badge_hash fabe3300…`, from `GET /api/v10/invites/discord-developers`): `guild-tag-badges/….png` → 200, 64×64. `clan-badges/….png` → 200, same bytes. `clan-badges/…?size=16/40` → 16×16 / 40×40. `guild-tag-badges/…?size=32` → 32×32, `.webp` OK. A miss on `guild-tag-badges/…` returns `{"message":"Invalid resource \"https://cdn.discordapp.com/clan-badges/…\""}`, so the official path is internally rewritten to `clan-badges`. **Use `guild-tag-badges/`.** Note: `size=40` (not a power of two) worked, though the docs only promise powers of two. discord.js uses `guild-tag-badges` too ([CDN.ts](https://github.com/discordjs/discord.js/blob/main/packages/rest/src/lib/CDN.ts)) |
| `https://cdn.discordapp.com/assets/collectibles/{nameplate.asset}{static.png\|img.png\|asset.webm}` | **EXPERIMENTAL** (undocumented; a community PR to document it, [#7783](https://github.com/discord/discord-api-docs/pull/7783), has been **open since 2025-08-26**) | Docs example `nameplates/nameplates/twilight/`: `static.png` → 200 PNG 672×126; `img.png` → 200 animated PNG (~750 KB); `asset.webm` → 200 `video/webm`. `size` is ignored. The second docs example asset `nameplates/spell/white_mana/` (components reference) also returns 200 for all three files, so asset paths do not always start `nameplates/nameplates/` |
| `https://cdn.discordapp.com/media/v1/collectibles-shop/{sku_id}/{static\|animated\|video}` | EXPERIMENTAL (client bundle only, per `.assets/README.md`) | not probed (unknown) |
| `https://cdn.discordapp.com/badge-icons/{hash}.png` | **EXPERIMENTAL** (not in the CDN table). The `icon` hash comes only from user-only profile responses; well-known global hashes are hard-coded by community projects | `badge-icons/2ba85e8026a8614b640c2837bcdfe21b.png` and `…8a88d63823d8a71cd5e390baa45efa02.png` → 200 PNG 72×72; `size` ignored. See the branding risk in §6 |
| `avatar-decoration-presets/{asset}.png?passthrough=false` | `passthrough` is EXPERIMENTAL | For the docs example `a_fed43ab12698df65902ba06727e20c0e`: the default (and `passthrough=true`) returns an **animated APNG 288×288** and ignores `size`. `passthrough=false` returns a **static** PNG (128×128, or `?size=96` → 96×96). `.webp` → 200 (undocumented) |

---

## 5. OAuth2 for opt-in

Sources: [OAuth2](https://docs.discord.com/developers/topics/oauth2), [OpenID configuration](https://discord.com/.well-known/openid-configuration).

| Topic | Details | Status |
|---|---|---|
| Endpoints | authorize `https://discord.com/oauth2/authorize`, token `https://discord.com/api/oauth2/token`, revoke `https://discord.com/api/oauth2/token/revoke`, metadata `/.well-known/oauth-authorization-server`, `/.well-known/openid-configuration`. Token and revoke accept **only** `application/x-www-form-urlencoded` | CONFIRMED |
| Authorization code grant | `response_type=code&client_id&scope (space-separated)&redirect_uri&state&prompt(consent\|none)&integration_type`. The redirect carries `code`, `state` and (since 2026-10-14) `iss=https://discord.com` (RFC 9207; verify it if you support several IdPs) | CONFIRMED |
| Client auth | `client_secret_basic`, `client_secret_post`, `none`. *"Any application can use `none` for an authorization code exchange, as long as the request includes an S256 PKCE `code_verifier`. Refresh token requests using `none` are only accepted for applications configured as public clients."* | CONFIRMED |
| PKCE | `code_challenge_methods_supported: ["S256"]` (OIDC doc). The implicit grant section says to use *"authorization code grant with PKCE"*. `code_challenge`/`code_challenge_method` appear in the RPC/Embedded SDK authorize docs and `code_verifier` in the token exchange of the [account linking guide](https://docs.discord.com/developers/discord-social-sdk/development-guides/account-linking-with-discord) | CONFIRMED |
| Token lifetime | `expires_in: 604800` (7 days); refresh with `grant_type=refresh_token`. **Refresh-token lifetime is not documented (unknown).** A failed refresh returns HTTP 400 `invalid_grant` | CONFIRMED / unknown |
| Revocation | POST `token` (+ optional `token_type_hint`). *"any active access or refresh tokens associated with that authorization will be revoked"*. The Social SDK guide adds that all of the app's tokens for that user are invalidated | CONFIRMED |
| Deauthorization signal | webhook event `APPLICATION_DEAUTHORIZED` `{user}` (Webhook Events URL configured in the portal) → trigger data deletion | CONFIRMED ([Webhook Events](https://docs.discord.com/developers/events/webhook-events#application-deauthorized)) |
| Idle tokens | Discord *"may also limit, suspend, or terminate your Application's access tokens … that have not been used or accessed within at least the prior 30-day period"* (Developer Terms §9a) | CONFIRMED |

Scopes relevant to Statuscord ([OAuth2 Scopes](https://docs.discord.com/developers/topics/oauth2#shared-resources-oauth2-scopes)):

| Scope | Purpose | Notes |
|---|---|---|
| `identify` | `GET /users/@me` without email | required (who opted in) |
| `guilds.join` | `PUT /guilds/{guild.id}/members/{user.id}` | joins the user to the home server, see below |
| `connections` | `GET /users/@me/connections` | optional profile "connections" panel (snapshot; no gateway updates) |
| `email` | adds `email`/`verified` | not needed; avoid (data minimisation) |
| `guilds.members.read` | `GET /users/@me/guilds/{guild.id}/member` | redundant with the bot's own view |
| `role_connections.write` | linked-role metadata (`PUT/GET/DELETE /users/@me/applications/{app}/role-connection`) | optional; cannot be used with the implicit grant |
| `identify.premium` | real `premium_type` | approved partners only |
| `activities.read` | — | not available for apps |

**`guilds.join` requirements** (CONFIRMED, [Add Guild Member](https://docs.discord.com/developers/resources/guild#add-guild-member)):
the body needs `access_token` (granted to the same application with `guilds.join`); `nick`, `roles`, `mute`, `deaf` are
optional and need the matching permissions. *"The Authorization header must be a Bot token (belonging to the same
application used for authorization), and the bot must be a member of the guild with `CREATE_INSTANT_INVITE`
permission."* The call returns `201` + member, or `204` if the user is already a member. With Membership Screening on,
new members are added as `pending`. OAuth docs: *"In order to add a user to a guild, your bot has to already belong to
that guild."*

---

## 6. Policy constraints

Sources:
* [Developer Terms of Service](https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service) ("DTOS"), effective 2024-07-08
* [Developer Policy](https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy) ("DP"), effective 2024-07-08 (both are the current versions as of 2026-12-16)
* [Brand Guidelines](https://discord.com/branding)
* [Terms of Service](https://discord.com/terms), effective 2026-12-15

| Topic | Clause (quoted/paraphrased) | Implication for Statuscord |
|---|---|---|
| **Publishing data to third parties** | DTOS §5(b): *"You will not share API Data with any third party, except … (iii) when a user of your Application expressly directs you to share their API Data with the third party (and you will provide us proof thereof upon request)."* | A public presence/profile API is sharing with third parties. Publish **only** users who explicitly opted in. **Keep consent records** (who, when, which fields, consent-text version) and let users pick which fields are public |
| Purpose limitation | DP 15: use API Data only *"as necessary to provide your Application's stated … functionality"*. DP 16: do not *"profile Discord users"* | Drop presences of home-server members who did not opt in. No history analytics or profiling beyond the stated feature |
| No selling or brokering | DP 17 (no data brokers/ad networks), DP 18 (no selling/licensing API Data) | No monetised data feeds |
| No scraping / self-bots | DP 20 (*"Do not mine or scrape any data"*); OAuth docs: refrain *"from automating standard user accounts (generally called "self-bots")"*; ToS: no scraping *"using any robot, spider, crawler, scraper"* without written consent | Bot + OAuth only; never `/users/{id}/profile` with user tokens |
| Don't bypass privacy | DP 3: *"Do not enable your Application to bypass or circumvent Discord's privacy, safety, and/or security features … must respect user decisions to opt out"* | Respect withheld custom status / activity sharing; don't reconstruct hidden data |
| Account changes need consent | DP 1: *"Functionality that intends to make any changes to a Discord account (e.g., adding the account to a server) must clearly … inform … and receive explicit permission"* | `guilds.join` only after explicit user action, with a clear explanation |
| Privacy policy | DTOS §5(a): a privacy policy that *"clearly, accurately, and fully describes … what data you collect, how you use and share such data … and how users can request deletion"*, linked in the Developer Portal and easy to reach from the app | Ship a privacy policy before launch |
| Retention and deletion | DTOS §5(b): *"promptly delete the API Data when: (a) retaining it is no longer necessary …; (b) you stop operating …; (c) we request …; (d) the applicable user requests …"* and *"give users an easily accessible way to ask for their API Data to be modified and deleted"*. **No fixed retention period is specified** (unknown) | Delete on opt-out, on leaving the guild, on `APPLICATION_DEAUTHORIZED`, and on request. Keep only the current state, with short TTL caches |
| Security | DTOS §5(c): *"encryption of the data at rest"* plus safeguards; report breaches to users (as the law requires) and to Discord | Encrypt stored data (DB, Redis snapshots, backups) |
| Termination | DTOS §9(b): on termination, *"delete any cached or stored API Data"* | Teardown procedure needed |
| Credentials in open source | DTOS §2(d): *"developer credentials may not be embedded in open source projects"* | Keep tokens and secrets out of the GPL repo |
| Contacting users | DP 5/7: no unsolicited DMs, no off-Discord contact using API Data | — |
| **Branding / look-and-feel** | Brand Guidelines, Don'ts: *"Incorporate the Discord Marks or any mark that is confusingly similar … into the name of … product name (including any bots developed for the Discord platform)"* and *"Copy or imitate the look and feel of the Discord website, desktop app or mobile app … including … color combinations, graphics, … imagery, **presence icons**, typefaces, or stylization used by Discord"*. DTOS §8(c): no statements suggesting partnership/endorsement; §8(b): Discord brand features only for attribution per the guidelines. DP 12: do not impersonate Discord services | **Highest legal risk.** "Discord-style profile cards" that copy Discord's status dot shapes/colors, badge artwork (`badge-icons`), or nameplate presentation may conflict with the look-and-feel clause. Prefer a distinct visual design, add an "unofficial, not affiliated with Discord" notice, and do not use Discord logos. The guidelines do **not** mention the substring "cord"; the test is "confusingly similar" (risk for "Statuscord" is unknown, get legal review). Separately, usernames cannot contain `discord` ([User resource](https://docs.discord.com/developers/resources/user)) |
| API limits | DP "API Limits" + DTOS §2(b)(iv): do not exceed or circumvent limits. Docs: **50 requests/s global per bot** (interaction endpoints excluded); **10,000 invalid requests (401/403/429) per 10 min per IP** → temporary Cloudflare ban; per-route buckets via `X-RateLimit-*` headers ([Rate Limits](https://docs.discord.com/developers/topics/rate-limits)); gateway limits in §1.9 | Cache aggressively (CDN URLs are unsigned and do not expire for the standard endpoints) |
| App Review drift | DTOS §6: once approved, *"you will not materially change your Application's functionality (including the scope of API Data you collect …)"* without re-review | Applies after any privileged-intent review (10k users) |

---

## 7. Status colors

Discord publishes **no official status-color spec**. The [brand page](https://discord.com/branding) lists only
Blurple `#5865F2`, Light Blurple `#E0E3FF` and Black `#000000`. The values below come from the **current public web
client** (build `bec3a7710311cabdb79a49cc09f80e4398c48fc3`, release 2026-12-15) and can change at any time.

### 7.1 Status indicator dot (avatar status). This is what users see

Module `935154` in [`web.706b2e7e47d2d23d.js`](https://discord.com/assets/web.706b2e7e47d2d23d.js) maps status to color
through `unsafe_rawColors`, resolved with `{saturation: 1}`. The colors are theme-independent and ignore the
saturation accessibility setting:

| Status | Raw token | Hex |
|---|---|---|
| online | `GREEN_NEW_38` | **`#45a366`** (matches the owner's belief) |
| idle | `YELLOW_NEW_30` | **`#ffc04e`** (matches the owner's belief) |
| dnd | `RED_NEW_46` | `#da3e44` |
| streaming | `PLATFORM_TWITCH` | `#9147ff` |
| offline / invisible / unknown | `NEUTRAL_34` | `#84858d` |

The same module picks the masks `STATUS_ONLINE_MOBILE` / `STATUS_ONLINE_VR` only for `online` + mobile/VR. The client
shows **streaming** in place of the status when the user has a streaming activity (and is not offline). Avatar
components call a helper on `activities` to pick `clD.STREAMING`.

### 7.2 Semantic CSS tokens (icons/text), theme-dependent

From [`952007.c35e970d024cff5f.css`](https://discord.com/assets/952007.c35e970d024cff5f.css) and the token table in web.js:

| Token | `.theme-dark` / `.theme-darker` / `.theme-midnight` | `.theme-light` |
|---|---|---|
| `--icon-status-online` / `--text-status-online` | `GREEN_NEW_40` `#3d9e60` | `GREEN_NEW_55` `#01783e` |
| `--icon-status-idle` / `--text-status-idle` | `YELLOW_NEW_22` `#ffcb6e` | `YELLOW_NEW_45` `#faaa00` |
| `--icon-status-dnd` / `--text-status-dnd` | `RED_NEW_45` `#dc4247` | `RED_NEW_50` `#d22d39` |
| `--icon-status-offline` / `--text-status-offline` | `NEUTRAL_27` `#9d9ea5` | `NEUTRAL_45` `#5f606a` |

The legacy semantic token `STATUS_ONLINE` still maps to `GREEN_360` (raw `#23a55a`, the pre-refresh online green) for
dark themes and `GREEN_400` (`#24934e`) for light. Under the `.visual-refresh` selector, the CSS aliases
`--green-360: var(--green-new-40)` (`#3d9e60`). There are no `--status-idle`, `--status-dnd` or `--status-offline` CSS
custom properties in the current build. Branding caveat: see §6 (imitating "presence icons" / "color combinations").

---

## 8. Practical implications for Statuscord (recommendations, not sourced facts)

1. Identify with `GUILDS | GUILD_MEMBERS | GUILD_PRESENCES`. Use op 8 (`user_ids`, `presences:true`) on join, and use
   `GET /users/{id}` (cached) for `banner`/`accent_color`.
2. Store `client_status` as an open map: render `desktop`/`mobile`/`web`/`vr`, and treat `embedded` and unknown keys as
   optional extras.
3. Treat the CONFIRMED fields as the contract. Put EXPERIMENTAL fields (`display_name_styles`, `platform`, `sync_id`,
   nameplate/`clan-badges`/`badge-icons` CDN paths, `passthrough`) behind feature flags with fallbacks.
4. Explain in onboarding that custom status disappears with Profile Privacy "Friends Only" (or "Friends & Small Servers
   Only" once the home server has >200 members), and that Activity Sharing must be on. Never try to work around it.
5. Keep consent records. Implement per-field publish toggles, opt-out, delete-on-leave, delete on
   `APPLICATION_DEAUTHORIZED`, and encryption at rest.
6. Plan for the 10,000-user privileged-intent review (90-day window, annual re-apply) once the home server grows.
7. Get a branding/legal check of the name and of any Discord-lookalike visuals (status dots, badge art) before launch.

## 9. Unknowns

* Whether bots currently receive `client_status.embedded`. Undocumented, absent from the official web client enum.
* Refresh-token lifetime, and whether refresh tokens rotate on each refresh. Undocumented.
* The exact field set of bot `GET /users/{id}` (e.g. whether `flags`/`locale` are omitted). The docs don't enumerate it.
* `display_name_styles` `font_id`/`effect_id` meanings. Undocumented.
* Whether `VERIFIED_DEVELOPER` / `ACTIVE_DEVELOPER` badges still display in clients.
* Account Age badge level thresholds. Not public.
* Whether a "-cord" product name is "confusingly similar" under the Brand Guidelines. Needs a legal judgment.

## 10. Source index

Official docs (all `https://docs.discord.com/developers/…`; source repo `discord/discord-api-docs@b8ab462`):
[gateway-events](https://docs.discord.com/developers/events/gateway-events) ·
[gateway](https://docs.discord.com/developers/events/gateway) ·
[user](https://docs.discord.com/developers/resources/user) ·
[guild](https://docs.discord.com/developers/resources/guild) ·
[reference / image formatting](https://docs.discord.com/developers/reference#image-formatting) ·
[emoji](https://docs.discord.com/developers/resources/emoji) ·
[oauth2](https://docs.discord.com/developers/topics/oauth2) ·
[rate-limits](https://docs.discord.com/developers/topics/rate-limits) ·
[webhook-events](https://docs.discord.com/developers/events/webhook-events) ·
[privileged intent review](https://docs.discord.com/developers/gateway/getting-started-with-privileged-intent-review) ·
[you might not need a privileged intent](https://docs.discord.com/developers/gateway/you-might-not-need-a-privileged-intent) ·
[account linking (tokens)](https://docs.discord.com/developers/discord-social-sdk/development-guides/account-linking-with-discord) ·
[change-log](https://docs.discord.com/developers/change-log) (source: `developers/change-log.mdx`) ·
[OIDC discovery](https://discord.com/.well-known/openid-configuration).

Docs repo history: [PR #8511 (vr)](https://github.com/discord/discord-api-docs/pull/8511) ·
[PR #7783 (nameplate CDN, open)](https://github.com/discord/discord-api-docs/pull/7783) ·
[PR #7694 (undocumented fields stance)](https://github.com/discord/discord-api-docs/pull/7694) ·
[issue #3095 (bios)](https://github.com/discord/discord-api-docs/issues/3095) ·
[commit 10f9a02 (ACTIVE_DEVELOPER removed)](https://github.com/discord/discord-api-docs/commit/10f9a02aed744ca62a98a70f5d06cdcd143d749c) ·
[commit 78c8cb1 (identify.premium)](https://github.com/discord/discord-api-docs/commit/78c8cb182920d699dc5ecc5d8bdc6ff59a9d9efd) ·
[commit e87d210 (private profiles)](https://github.com/discord/discord-api-docs/commit/e87d2103a1200f6c8a4cf1f312a9e750c88a7c1c).

Policy/help: [Developer Terms](https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service) ·
[Developer Policy](https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy) ·
[Privileged intent changes](https://support-dev.discord.com/hc/en-us/articles/40281523410967) ·
[Age assurance](https://support-dev.discord.com/hc/en-us/articles/38338398970263) ·
[Profile Privacy](https://support.discord.com/hc/en-us/articles/38859942749463) ·
[Profile badges](https://support.discord.com/hc/en-us/articles/44369363856663) ·
[Manage badges](https://support.discord.com/hc/en-us/articles/44393096706583) ·
[Brand Guidelines](https://discord.com/branding) · [Terms of Service](https://discord.com/terms).

Community/client: [discord-api-types gateway.ts](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/gateway.ts) ·
[user.ts](https://github.com/discordjs/discord-api-types/blob/main/payloads/v10/user.ts) ·
[discord.js Presence.js](https://github.com/discordjs/discord.js/blob/main/packages/discord.js/src/structures/Presence.js) ·
[discord.js User.js](https://github.com/discordjs/discord.js/blob/main/packages/discord.js/src/structures/User.js) ·
[discord.js CDN.ts](https://github.com/discordjs/discord.js/blob/main/packages/rest/src/lib/CDN.ts) ·
[discord.py presences.py](https://github.com/Rapptz/discord.py/blob/master/discord/presences.py) ·
[Vencord PlatformIndicators](https://github.com/Vendicated/Vencord/blob/main/src/plugins/platformIndicators/index.tsx) ·
[Vencord PresenceStore.d.ts](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/stores/PresenceStore.d.ts) ·
[Vencord Channel.d.ts](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/common/Channel.d.ts) ·
[Lanyard presence.ex](https://github.com/Phineas/lanyard/blob/main/lib/presence/presence.ex) ·
[Lanyard client.ex](https://github.com/Phineas/lanyard/blob/main/lib/gateway/client.ex) ·
[Lanyard README](https://github.com/Phineas/lanyard/blob/main/README.md) ·
[Lanyard public sample](https://api.lanyard.rest/v1/users/94490510688792576) ·
[Discord web client bundle](https://discord.com/assets/web.706b2e7e47d2d23d.js) ·
[Discord web client CSS](https://discord.com/assets/952007.c35e970d024cff5f.css) ·
local notes `.assets/README.md` (client-observed URL patterns).
