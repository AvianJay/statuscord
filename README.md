# Statuscord

Open-source, self-hostable Discord presence API and profile card generator.

Statuscord only publishes your Discord presence and profile if you explicitly opt in. Once enabled, it exposes
a Lanyard-compatible REST + WebSocket API alongside live iframes, SVG/PNG cards, compact badges, stream
widgets, Open Graph previews, and native Discord **Component Embeds** (Components V2 link previews).

> Unofficial project. Not affiliated with, endorsed by, or sponsored by Discord Inc.

## What it does

- **Presence API**: online/idle/dnd/offline, per-platform status (desktop, mobile, web, VR, and console when
  Discord reports it), Rich Presence, Spotify (artwork + progress), custom status, and timestamps.
- **Lanyard compatible**: `GET /v1/users/:id`, the WebSocket protocol, and the KV store work as a drop-in
  replacement for existing Lanyard clients; native endpoints expose a richer normalized model.
- **Profiles**: animated avatars, banners, accent colors, avatar decorations, nameplates, server tags, and
  verified badges from `public_flags`, plus imported badges, bio, pronouns, theme colors, and links (with
  provenance tracked in the API).
- **[Profile builder](docs/dashboard.md#profile-builder-discord-link-previews)**: reorder Discord link-preview
  modules and badges, pick activities and buttons, and watch the live payload budget. Optional
  [self-import](docs/profile-import.md) pulls extra client-visible details without auto-publishing anything.
- **Renderers**: one normalized snapshot feeds HTML pages, live iframes, SVG/PNG cards, badges, widgets,
  Open Graph, oEmbed, and Discord Component Embeds. Themes are plain declarative token sets.
- **Privacy controls**: explicit opt-in with recorded notice version; joining the server never publishes on its
  own; per-field visibility; instant revocation; account deletion; no presence history and no user tokens.
- **Dashboard & Card Studio**: Discord OAuth2 login, consent, visibility toggles, card styling, snippets, and
  API keys.
- **[Languages](docs/dashboard.md#languages)**: English, Traditional Chinese (繁體中文), and Japanese (日本語)
  across public pages, the dashboard, Card Studio, and [embeds](docs/rendering.md#languages).

## Quick start (development)

```bash
uv sync --all-extras
cp examples/statuscord.conf .env  # set your server secret and Discord app/bot credentials
cd web && npm ci && npm run build && cd ..
uv run --extra png playwright install chromium   # optional: browser tests and Chromium PNG cards
# (or use the browser-free Takumi backend: see docs/rendering.md#png-backends)
uv run --all-extras pytest
uv run --all-extras statuscord serve            # http://localhost:8080
```

Live Discord integration still needs [manual verification](docs/manual-verification.md).
Login and presence collection require Discord credentials; the offline tests don’t.

## Documentation

- [Architecture, capability matrix and roadmap](docs/architecture.md)
- [API reference](docs/api.md) · [Rendering](docs/rendering.md) · [Dashboard](docs/dashboard.md)
- [Assets & emoji CLI](docs/assets-cli.md) · [Asset licensing](docs/assets-and-licensing.md)
- [Deployment](docs/deployment.md) · [Manual verification checklist](docs/manual-verification.md)
- Research: [presence & profile](docs/research/discord-presence-and-profile.md) ·
  [Component Embeds](docs/research/discord-component-embed.md) ·
  [reference projects & licensing](docs/research/reference-projects-and-licensing.md)

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)). Platform icons are Google Material Icons/Symbols under Apache-2.0
([LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt), attribution in [NOTICE](NOTICE)). Discord names, logos and
artwork (badges, decorations, nameplates, client icons) belong to Discord Inc.; Statuscord loads them from
Discord's CDN and does not redistribute them. See [docs/assets-and-licensing.md](docs/assets-and-licensing.md).
