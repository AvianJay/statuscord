# Deploying Statuscord

## 1. Discord application

1. Create an application at <https://discord.com/developers/applications>.
2. **OAuth2** → add the redirect `https://<your-domain>/auth/callback`. Copy the client ID and secret.
3. **Bot** → create the bot, copy the token, enable the privileged **Presence Intent**. (Server Members Intent
   is optional — only for `STATUSCORD_DISCORD_MEMBERS_INTENT=true`.) Privileged intents are self-serve until
   the app reaches 10,000 users; after that Discord reviews them.
4. Create a "home" server, invite the bot (scopes `bot applications.commands`; permissions: View Channels and,
   if you enable auto-join, Create Instant Invite). Put the server ID in `STATUSCORD_DISCORD_HOME_GUILD_IDS`.
5. Register slash commands: `statuscord discord sync-commands` (see `statuscord --help`).
6. Run one collector per application. At startup it restores the registry from the existing app,
   keeping manual mappings and dropping deleted synced IDs. Standard Compose mounts `./data` at
   `/data` for both collector and API. Keep the registry there and writable by the container user.
   The API reloads it on changes. Set `STATUSCORD_EMOJI_AUTO_SYNC=false` for restore-only mode;
   otherwise the collector also syncs missing platform/status and visible profile badge artwork.
   To restore manually, run `docker compose run --rm statuscord statuscord assets emoji restore --apply`.
   See [emoji commands](assets-cli.md#badge-emoji) for manual overrides.

Never commit tokens. `.env`, `rawcurlfetch.txt`, HAR files and `data/` are git-ignored.

## 2. Configuration

Copy `examples/statuscord.conf` to `.env` and set `STATUSCORD_ENV=production` for production.
Required in production: `STATUSCORD_SECRET_KEY` (≥ 32 random chars),
`STATUSCORD_PUBLIC_URL` (https), Discord credentials. `statuscord check-config` prints the effective
configuration with secrets redacted and fails on problems.

## 3. Docker

```bash
docker compose up -d                       # API + collector + SQLite in one container (image target "full")
docker compose --profile tunnel up -d      # + Cloudflare Tunnel (CLOUDFLARE_TUNNEL_TOKEN)
docker compose build statuscord            # build once before starting split services
docker compose --profile split up -d api collector  # starts Valkey, not the all-in-one service
STATUSCORD_IMAGE_TARGET=takumi docker compose up -d # PNG cards via the native Takumi CLI, no browser
STATUSCORD_IMAGE_TARGET=slim docker compose up -d   # no PNG renderer → PNG cards disabled
```

| Image target | PNG backend | Size (arm64) |
| --- | --- | --- |
| `full` (default) | Chromium via Playwright | about 2.4 GB |
| `takumi` | Takumi CLI 0.3.4 (static binary, SHA-256 pinned) and Noto fonts | about 470 MB |
| `slim` | none | about 350 MB |

The `takumi` target sets `STATUSCORD_PNG_BACKEND=takumi`, `STATUSCORD_TAKUMI_EXECUTABLE` and
`STATUSCORD_TAKUMI_FONTS` itself and builds on amd64 and arm64. To upgrade Takumi, change
`TAKUMI_VERSION` and both `TAKUMI_SHA256_*` build arguments together, then re-run
`scripts/compare_png_backends.py` (see [research/takumi-png-backend.md](research/takumi-png-backend.md)).

* Data lives in `./data` (SQLite database, emoji registry). Put it on an **encrypted volume** — Discord's
  Developer Terms (§5(c)) require encryption of stored API data at rest.
* The container listens on 8080 and binds to `127.0.0.1` in compose; publish it through a reverse proxy.
  In split mode the API uses host port **8081**. Use one mode at a time; stop the all-in-one
  service before switching. The bundled `tunnel` profile targets the all-in-one service.
* Health checks: `/healthz` (process), `/readyz` (gateway connected when the collector runs).
* Logs are JSON lines on stdout (`STATUSCORD_LOG_FORMAT=json`). Do not log OAuth callback query
  strings or request headers at the proxy. `statuscord serve` disables raw access logs.

### Reverse proxy / Cloudflare Tunnel

* Route both `statuscord.com` and `api.statuscord.com` to the same service (or split if you prefer).
* WebSocket upgrade must be allowed for `/socket`.
* Set `STATUSCORD_TRUST_FORWARDED_HEADERS=true` **only** when the proxy sets `CF-Connecting-IP` /
  `X-Forwarded-For`; otherwise clients could spoof their IP for rate limiting.
* **Allow Discord's unfurler.** Bot challenges (Cloudflare "verify you are human", WAF rules) break link
  previews. Exempt user agents containing `Discordbot` for `/@*`, `/u/*`, `/card/*`, `/oembed` and
  `/v1/users/*/component-embed` (optionally verify source IPs against Discord's published list).

## 4. Without Docker

```bash
uv sync --all-extras
uv run --all-extras playwright install --with-deps chromium  # PNG cards with STATUSCORD_PNG_BACKEND=chromium
# or: a takumi binary on PATH (https://github.com/kane50613/takumi/releases, takumi-cli@0.3.4) and
#     STATUSCORD_PNG_BACKEND=takumi; install fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji
cd web && npm ci && npm run build && cd ..
uv run --all-extras statuscord serve
```

## 5. Before going public

* Publish a privacy policy (Developer Terms §5(a)) describing collected data, sharing, retention and deletion,
  and link it in the Developer Portal.
* Review the branding risk in [`architecture.md`](architecture.md#7-risks-and-open-items).
* Run through [`manual-verification.md`](manual-verification.md).
