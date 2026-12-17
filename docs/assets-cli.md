# `statuscord` CLI: server, configuration and asset/emoji tooling

The `statuscord` command (also `python -m statuscord`) is installed with the package:

```console
$ uv run statuscord --help
usage: statuscord [-h] [--version] {serve,check-config,assets} ...
```

Configuration always comes from `STATUSCORD_*` environment variables or a `.env` file in the
working directory (see `src/statuscord/config.py`). The CLI **never prints tokens or secrets**.

| Command | Talks to Discord | Writes files |
|---|---|---|
| `serve` | collector restores emoji IDs; uploads when auto-sync is enabled | registry and runtime data |
| `check-config` | no | no |
| `assets render` | no | `--out` directory |
| `assets emoji list` | `GET` only | no |
| `assets emoji sync` | `GET`; `POST` only with `--apply` | registry, only with `--apply` |
| `assets emoji restore` | `GET` only | registry, only with `--apply` |
| `assets emoji import` | no | registry |

Exit status: `0` success, `1` error or configuration problems, `2` usage error / invalid configuration.

---

## `serve`

```console
$ uv run statuscord serve                       # STATUSCORD_HOST / STATUSCORD_PORT (127.0.0.1:8080)
$ uv run statuscord serve --host 0.0.0.0 --port 9000
$ uv run statuscord serve --reload              # development only
```

* Loads settings and configures logging (`STATUSCORD_LOG_LEVEL`, `STATUSCORD_LOG_FORMAT`).
* Refuses to start (exit 1) when `Settings.validate_for_runtime()` reports problems, e.g. a short
  `STATUSCORD_SECRET_KEY` or a non-https `STATUSCORD_PUBLIC_URL` in production.
* Runs uvicorn with the application factory `statuscord.app:create_app` (`factory=True`).
* `X-Forwarded-*` proxy headers are honoured **only** when `STATUSCORD_TRUST_FORWARDED_HEADERS=true`
  (uvicorn's own default would trust them). Which proxies are trusted is controlled by
  `--forwarded-allow-ips` (or uvicorn's `FORWARDED_ALLOW_IPS` env var; default `127.0.0.1`).

## `check-config`

```console
$ uv run statuscord check-config
Effective configuration (environment variables use the STATUSCORD_ prefix):
  env                               production
  secret_key                        ******** (set)
  discord_bot_token                 ******** (set)
  redis_url                         redis://default:****@cache:6379/0
  ...
Derived:
  effective_emoji_registry_path  data/emoji.json (25 entries)
  ...
No problems found.
```

Secrets (`SecretStr` settings and anything named like a token/secret/password) are shown as
`******** (set)` / `(not set)`; passwords inside URLs are masked. Exit status 1 if there are problems.

---

## Emoji naming scheme

Discord Components V2 messages cannot embed SVG, so Statuscord shows platform and status indicators
as **Application Emojis** (owned by the bot's application, usable everywhere the bot posts, no
`USE_EXTERNAL_EMOJIS` permission needed, up to 2000 per app).

Every client platform has its own presence state, so there is one emoji per platform × status, plus
status-only indicators — 25 emojis in total:

| Kind | Names |
|---|---|
| Platform × status | `{desktop,mobile,web,embedded,vr}_{online,idle,dnd,offline}` e.g. `desktop_online`, `mobile_dnd`, `vr_idle` |
| Status only | `status_online`, `status_idle`, `status_dnd`, `status_offline`, `status_streaming` |

Names come from `statuscord.assets.icons.emoji_name(platform, status)` and
`statuscord.assets.emoji.status_emoji_name(status)`; the full list is
`statuscord.assets.emoji.canonical_emoji_names()`. Platform icons are drawn in the status color
(`STATUS_COLORS`); status-only emojis use the status shapes (dot, crescent, dash, ring, play).
Valid emoji names match `^[A-Za-z0-9_]{2,32}$`.

## `assets render`

Writes every canonical emoji to files plus a `manifest.json`. PNG output needs the optional
`resvg-py` dependency: `uv sync --extra assets` (or `pip install 'statuscord[assets]'`).

```console
$ uv run statuscord assets render                          # PNG 128x128 -> data/assets/emoji/
$ uv run statuscord assets render --format both --size 256 --out build/emoji
$ uv run statuscord assets render --format svg             # no resvg needed
```

* `--out DIR` default: `<STATUSCORD_DATA_DIR>/assets/emoji` (i.e. `data/assets/emoji`).
* `--size` 16–1024 (default 128, the size Discord expects for emojis).
* `--format png|svg|both` (default `png`).

`manifest.json`:

```json
{
  "version": 1, "generated_at": "2026-12-16T12:00:00+00:00", "size": 128, "formats": ["png"],
  "emojis": [
    {"name": "desktop_online", "file": "desktop_online.png", "format": "png",
     "sha256": "89b3…", "bytes": 884, "size": 128,
     "kind": "platform", "platform": "desktop", "status": "online"}
  ]
}
```

## `assets brands` (connection brand emojis)

```bash
statuscord assets brands list [-v]        # documented services, sources, licenses, guideline notes
statuscord assets brands fetch            # download pinned SVGs into <data_dir>/assets/brands, verify sha256
statuscord assets render --brands --format both   # 128x128 transparent PNGs -> <data_dir>/assets/brand-emoji
statuscord assets emoji sync --brands     # dry run
statuscord assets emoji sync --brands --apply
```

`--brands` uploads one `brand_<type>` emoji per available service through the same sync path as the status
emojis. It skips names that already exist, retries on HTTP 429, uploads sequentially, saves the registry after
every upload, and never edits or deletes. A missing or tampered source file stops the command instead of
being skipped. See [assets-and-licensing.md](assets-and-licensing.md#connection-brand-emojis) for sources and
brand rules.

## `assets emoji list`

Requires `STATUSCORD_DISCORD_BOT_TOKEN` and `STATUSCORD_DISCORD_APPLICATION_ID`. Lists the
application's emojis (`GET /applications/{id}/emojis`) and compares them with the registry and the
expected set. Read-only.

```console
$ uv run statuscord assets emoji list [--registry PATH]
NAME                 STATE         APP ID                REGISTRY ID           NOTE
desktop_online       ok            1311111111111111111   1311111111111111111
desktop_idle         unregistered  1311111111111111112   -                     not in the registry (run restore --apply)
vr_online            external      -                     1311111111111111198   manual id is not an application emoji (guild emoji?)
status_online        missing       -                     -
...
Unknown application emojis (not in the canonical set; left untouched):
  party_parrot                     1311111111111111114  (animated)
```

States: `ok`, `missing` (neither on Discord nor in the registry), `unregistered` (on Discord, not
recorded), `id-mismatch` (registry id differs from the application emoji with that name),
`renamed` (registry id is an application emoji with another name), `external` (manual id that is not
an application emoji), `stale` (synced id no longer exists on the application).

The expected set is the 25 canonical names plus every `brand_<type>` name (all documented connection services,
including those without a licensed source) and `brand_discord`. Missing brand rows carry a hint: fetch and sync
for available brands, or upload by hand and run `restore` for the others.

## `assets emoji restore`

Rebuilds the registry from the application's existing emojis **by name**, for a fresh deployment of an
application that already has its emojis (the registry lives in the gitignored data directory). It only sends
`GET /applications/{id}/emojis`; it never renders or uploads, so it cannot create duplicates. **Dry run by
default.**

```console
$ uv run statuscord assets emoji restore            # plan
$ uv run statuscord assets emoji restore --apply    # write data/emoji.json
```

Recognized names: the canonical platform/status names, every `brand_*` name (see above) and operator
`badge_*` emojis. Other application emojis are listed as ignored. Per name the action is `record` (not in the
registry yet), `update` (outdated synced id), `keep` (a manual registry id differs; left as is) or `ok`.
Emojis you upload by hand later, such as `brand_xbox`, are picked up by re-running it. A registry that belongs
to another application is refused.

## `assets emoji sync`

Uploads missing canonical emojis and records IDs. **Dry run by default** — it prints the plan and
changes nothing:

```console
$ uv run statuscord assets emoji sync
Emoji sync plan for application 1300000000000000001 (2 emoji(s) on Discord; registry data/emoji.json)
  record  desktop_online       already on Discord as 1311111111111111111; will be recorded in the registry
  upload  desktop_idle         PNG 128x128, 824 B, sha256 ed256570793f
  keep    vr_online            id 1311111111111111198 (manual)
...
Dry run: nothing was uploaded and the registry was not changed. Re-run with --apply to execute.

$ uv run statuscord assets emoji sync --apply
$ uv run statuscord assets emoji sync --apply --names status_online,status_streaming
$ uv run statuscord assets emoji sync --apply --registry /srv/statuscord/emoji.json
```

Per emoji the plan is one of:

| Action | When | Effect with `--apply` |
|---|---|---|
| `upload` | no application emoji with that name exists (and no manual registry entry) | PNG rendered in memory (128×128, checked < 256 KiB) is uploaded with `POST /applications/{id}/emojis`; id + sha256 recorded (`source: synced`) |
| `record` | an application emoji with that name exists but is not in the registry | its id is recorded; **nothing is uploaded** |
| `update` | the registry has an outdated *synced* id for an existing application emoji | registry id updated to the application's |
| `keep` | manual registry entry, or the registry id is an application emoji under another name | nothing |
| `ok` | registry and application agree | nothing |

Rules:

* **Never duplicates**: an emoji is uploaded only if no application emoji with that name exists.
* **Never deletes or modifies Discord emojis.** There is no delete/edit code path at all. If an
  existing emoji looks wrong (animated, artwork differs from the current render according to the
  recorded sha256, ids disagree) the sync only reports it under `Notes:`.
* Uploads are sequential; `DiscordRest` waits and retries on HTTP 429.
* Partial failure: the sync stops at the first failed upload. The registry is saved after every
  successful upload, so re-running continues where it stopped (exit status 1 on failure).
* A registry recorded for another application id is refused (emoji IDs only work for the
  application that owns them); a corrupt registry file is reported and never overwritten.

## `assets emoji import`

Records IDs of emojis uploaded by hand (`source: manual`). Works offline and does not need the bot
token. All entries are validated (names and snowflake ids) before anything is written.

```console
$ uv run statuscord assets emoji import --set desktop_online=1312345678901234561 \
      --set mobile_online=1312345678901234562 --set status_streaming=1312345678901234563:animated
$ uv run statuscord assets emoji import --file ids.json
```

`--set name=id[:animated]` (flag `animated`/`a`/`true` or `static`/`false`). `--file` accepts:

```jsonc
{"desktop_online": "1312345678901234561", "vr_idle": {"id": "1312345678901234562", "animated": false}}
// or a registry file ({"version": 1, "emojis": {...}})
// or Discord emoji objects: [{"name": "...", "id": "..."}] / {"items": [...]} (API output)
```

Manual entries are authoritative: `sync` will not upload over a manual entry whose id is not an
application emoji (e.g. a guild emoji), and reports a mismatch instead of replacing it. Re-import to
change a manual id.

Suggested workflow for an existing app with some hand-uploaded icons:

1. `statuscord assets emoji import --set ...` for the IDs you already have (if their names differ
   from the canonical names; emojis already named canonically are picked up by `sync` anyway).
2. `statuscord assets emoji sync` and review the plan.
3. `statuscord assets emoji sync --apply`, then `statuscord assets emoji list`.
4. Restart the server, or rely on `EmojiRegistry.reload_if_changed()` if the renderer calls it.

---

## Registry format

Location: `STATUSCORD_EMOJI_REGISTRY_PATH`, default `<STATUSCORD_DATA_DIR>/emoji.json`
(`data/emoji.json`). Written atomically (temp file + rename). See `examples/emoji.example.json`
(placeholder ids, for illustration only).

```json
{
  "version": 1,
  "application_id": "1300000000000000001",
  "emojis": {
    "desktop_online": {
      "id": "1312345678901234561",
      "animated": false,
      "sha256": "89b331ad55ecb76331d6067116a6f21d2145e1b9b8471f4c51549a34aab6263d",
      "source": "synced",
      "updated_at": "2026-12-16T12:00:00+00:00"
    },
    "mobile_online": {"id": "1312345678901234562", "animated": false, "source": "manual",
                      "updated_at": "2026-12-16T12:00:00+00:00"}
  }
}
```

* `source`: `synced` (recorded by `sync`) or `manual` (recorded by `import`).
* `sha256`: hash of the PNG that `sync` uploaded; absent when the content was not uploaded by
  Statuscord. Used to report artwork drift.
* The server treats a missing or corrupt file as an empty registry (warning logged) and invalid
  entries are skipped — rendering falls back to text, it never crashes.

## Using the registry in Components V2 messages

```python
from statuscord.assets.emoji import EmojiRegistry

registry = EmojiRegistry.from_settings(settings)      # or EmojiRegistry.load(path)

registry.markdown("desktop_online")                   # "<:desktop_online:1312…>" or ""
registry.platform_status("mobile", "idle", fallback="Mobile: idle")
registry.status("dnd", fallback="⛔")                  # status_dnd
registry.component_emoji("status_online")             # {"id": "...", "name": "status_online", "animated": False} | None
registry.reload_if_changed()                          # cheap mtime check, picks up CLI changes
```

Text Display components (`type: 10`, message flag `IS_COMPONENTS_V2 = 1 << 15`) accept custom emoji
markdown, so always pass a readable fallback:

```python
line = " ".join(
    registry.platform_status(platform, status, fallback=f"{platform}: {status}")
    for platform, status in client_status.items()
)
components = [{"type": 10, "content": line}]
```

For buttons/select options use `component_emoji()` and omit or substitute the emoji when it is
`None`:

```python
emoji = registry.component_emoji("status_online") or {"name": "🟢"}   # unicode fallback
button = {"type": 2, "style": 5, "label": "Profile", "url": profile_url, "emoji": emoji}
```

## Deletion is intentionally unsupported

The CLI has no command, flag or code path that deletes or edits a Discord emoji. Accidentally
removing emojis would break every message that already references them. To replace an emoji
(e.g. after the artwork changed), delete it yourself in the Discord Developer Portal
(*Your app → Emojis*) and run `statuscord assets emoji sync --apply` again; the missing name is then
uploaded and the registry is updated.

## Badge emoji

The collector restores the registry on startup and by default uploads missing platform/status
artwork, guild tag icons and badges used on published profiles. A visible server tag in an enabled
identity module uses `guild-tag-badges/{guild_id}/{badge}.png?size=128` and a registry key derived
from both identifiers. Its visibility is independent of profile badges. Until the collector
registers the icon, the tag remains plain text. This does not edit previously sent messages.
Only visible badges in an enabled badge module
are eligible. It checks up to 32 in the configured order, never the whole user badge directory.
It fetches only bounded PNGs under Discord's `guild-tag-badges/`, `badge-icons/` or known catalog tier images
under `assets/content/`. It never uses an imported URL. Set `STATUSCORD_EMOJI_AUTO_SYNC=false`
to restore only and require operator uploads. Rasterizing new emojis requires the `assets` extra.

To approve a Discord badge by icon hash, use the same sync path:

```sh
statuscord assets emoji sync --badge-hash 7d9ae358c8c5e118768335dbe68b4fb8
statuscord assets emoji sync --badge-hash 7d9ae358c8c5e118768335dbe68b4fb8 --apply
```

Badge mappings use the existing application registry alongside platform/status entries. Register an
already uploaded emoji by its **profile badge ID**; this updates local metadata only:

```sh
statuscord assets emoji import --badge event:example=123456789012345678
```

To synchronize a local 128×128 PNG below 256 KiB, first verify that you own the artwork or have
redistribution permission. The operator—not the public dashboard—can run:

```sh
statuscord assets emoji sync --badge event:example=./my-art.png --confirm-rights
# Inspect the dry run before repeating it with --apply.
```

For an exact artwork override use `--badge @HASH=ID` on import or `--badge @HASH=FILE` on sync.
Artwork keys (`badge_i_…`) are stable across restores and distinct from ID keys (`badge_<id>`
or `badge_x_…`). A changed hash never reuses a generic ID mapping. Missing artwork is omitted
from compact badge rows. The registry stores application artwork IDs, not user ownership.
