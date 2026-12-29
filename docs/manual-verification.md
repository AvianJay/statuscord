# Manual verification checklist

Automated tests cover normalization, privacy filtering, storage, the REST/WebSocket protocol, Components V2
payload rules and rendering output **offline**. The following Discord integrations have **not** been exercised
against real Discord services and must be verified with a real application before claiming they work.

## Gateway collector
- [ ] Bot connects with intents `GUILDS | GUILD_PRESENCES` (`/readyz` shows `connected: true`).
- [ ] `GUILD_CREATE` presences for opted-in members are stored; non-opted-in members are dropped
      (`/readyz` → `dropped_unmonitored` increases, `/v1/users/{id}` stays 404).
- [ ] Opting in triggers a member/presence request (op 8 with `user_ids`, `presences: true`) and the presence
      appears without the user changing status. Confirm whether this works without the Server Members intent.
- [ ] Per-platform statuses: desktop + mobile simultaneously with different statuses; web; **VR** (Meta Quest
      app) shows `vr`; check whether `embedded` (console) is ever received by a bot.
- [ ] Spotify, game Rich Presence (app assets, `mp:external` images), custom status with unicode and custom emoji.
- [ ] Custom status withheld for users whose Profile Privacy restricts it (expected: absent).
- [ ] Reconnect/resume after network loss; restart recovers presences.

## OAuth2
- [ ] `/auth/login` → consent → `/auth/callback` creates a session; the access token is not stored.
- [ ] A second `/auth/login` (`prompt=none`) skips the consent screen and returns straight to the dashboard.
- [ ] PKCE (`code_challenge` S256 + `code_verifier`) accepted together with the client secret.
- [ ] `/auth/login?join=1` with `STATUSCORD_DISCORD_OAUTH_AUTO_JOIN=true` adds the user to the home guild.

## Link previews (Discord clients: desktop, web, iOS, Android)
- [ ] Paste a profile URL with a fresh `?v=` query; the Component Embed renders (also check
      <https://discord.com/developers/embeds>).
- [ ] Application emoji (`desktop_online` …) render inside the component embed; if they show as `:name:` text,
      set `STATUSCORD_DISCORD_COMPONENT_EMBED_APP_EMOJI=false`.
- [ ] `<t:…:R>` timestamps render; avatar/album-art thumbnails load.
- [ ] Open Graph fallback shows the 2× PNG card with its configured layout, or the avatar when PNG is disabled.
- [ ] Cloudflare/WAF does not challenge `Discordbot`.

## Slash commands & emojis
- [ ] `statuscord discord sync-commands` registers `/presence` and `/statuscord`.
- [ ] `/presence` replies with a Components V2 message; non-public users get an ephemeral refusal.
- [ ] `statuscord assets emoji sync` (dry run) lists the plan; `--apply` uploads only missing emojis and records IDs.

## Rendering
- [ ] SVG card renders in a GitHub README (camo) with all images visible.
- [ ] PNG endpoint with `STATUSCORD_PNG_BACKEND=chromium` inside the `full` Docker image (fonts incl. CJK/emoji).
- [ ] PNG endpoint with `STATUSCORD_PNG_BACKEND=takumi` inside the `takumi` Docker image: compare real
      opted-in profiles with Chromium (`scripts/compare_png_backends.py`) before making it the default.
      Synthetic cards were compared on arm64 on 2026-12-17 ([report](research/takumi-png-backend.md)).
- [ ] Live iframe updates on presence change through a reverse proxy (WebSocket upgrade).

## Docker
- [ ] `docker build` for `slim` and `full` targets; `docker compose up`; health check turns healthy.

## Profile importer and layout

- [ ] With your own matching test account, verify the optional Web exporter, clipboard contents and
      no outbound export. Compare displayed badges with earned, non-displayed directory entries and
      check unavailable data is omitted. Verify stock Web separately from any named store adapter.
- [ ] Approve only selected fields; compare the private preview with an opted-in public page, JSON,
      SVG and PNG. Check visibility changes and deletion. Do not attach raw Discord responses to issues.
- [ ] Use the [official debugger](https://discord.com/developers/embeds) on a **public test URL** for
      this revision. Localhost or a private draft is not a valid crawler test. Confirm banner/thumbnail
      loading, a Unicode link button, and an application-registered badge and platform emoji. Compare
      the same account with app emoji disabled and a fresh query string. Capture pass/fail per client.

## Connection brand emojis and buttons (added 2026-12-16)

- [x] `statuscord assets brands fetch` verified all 20 pinned sources (sha256) and `assets emoji sync --brands --apply`
      uploaded 20 `brand_*` Application Emojis to the Statuscord application; a second dry run reports `20 ok`.
- [x] Paste a profile URL that has connected accounts: the Component Embed shows link buttons at the bottom **with**
      the `brand_*` emoji. Verified by the project owner on 2026-12-16: application-owned custom emojis render
      on CV2 link-preview buttons. Still undocumented by Discord; if that changes, set
      `STATUSCORD_DISCORD_COMPONENT_EMBED_APP_EMOJI=false` (labels then read "GitHub: name").
- [ ] Icon-only connection buttons (`connection_icons_only`) and the `brand_discord` emoji on the Discord button
      render in the link preview.
- [ ] Fresh deployment: with an empty data directory, `statuscord assets emoji restore --apply` records all
      existing `brand_*` emojis (including `brand_discord`) and a following `sync --brands` dry run plans no uploads.
- [ ] `/presence` for the same user shows the same buttons and multiline bio inside the container.
- [ ] Check the white/black backing tiles in Discord's light, dark and midnight themes at inline (22 px) size.
- [ ] Buttons with a static application emoji still show it now that the default `"animated": false` is omitted.
- [ ] Owner review of brand rules flagged in docs/assets-and-licensing.md (Instagram, YouTube); Xbox, Skype and
      Amazon Music stay unavailable unless permission is obtained.

## Overflow menu and collapsibles (added 2026-12-29)

- [ ] Turn on **Tuck accounts into a menu** and share a profile with several connected accounts, using a fresh
      `?v=` query. The `•••` button opens on desktop, web, iOS ≥ 359.1 and Android ≥ 359.24, and every item
      opens its link. The [Embed Debugger](https://discord.com/developers/embeds) reports no errors.
- [ ] `brand_*` application emoji show inside the menu, not only on buttons (undocumented by Discord).
- [ ] `/presence` with two or more activities: the first is open, the others expand to their text and artwork.
- [ ] `/presence` with a long bio that contains a spoiler: **About me** starts closed and the spoiler stays
      hidden after opening it.
