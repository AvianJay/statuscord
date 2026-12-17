# Statuscord

**Your presence. Everywhere.** — an open-source, self-hostable Discord presence API and profile rendering
platform.

Statuscord publishes the Discord presence and profile of users who **explicitly opt in** — through a
Lanyard-compatible REST + WebSocket API, live iframes, SVG/PNG cards, compact badges, widgets, Open Graph
previews and native Discord **Component Embeds** (Components V2 link previews).

> Statuscord is an unofficial project and is not affiliated with, endorsed by, or sponsored by Discord Inc.

## Features

- **Presence API** — online/idle/dnd/offline, per-platform presence (desktop, mobile, web, VR; console when
  Discord reports it), Rich Presence, Spotify (artwork + progress), custom status, timestamps.
- **Lanyard compatible** — `GET /v1/users/:id`, the WebSocket protocol and the KV store work with existing
  Lanyard clients; native endpoints expose a richer normalized model.
- **Profiles** — avatar (animated), banner, accent color, avatar decorations, nameplates, server tags, verified
  badges from `public_flags`, plus imported badges, bio, pronouns, theme colors and links. The API retains provenance.
- **[Profile builder](docs/dashboard.md#profile-builder-discord-link-previews)** — reorder Discord preview
  modules and badges, choose activities and buttons, and check the live payload budget. Optional
  [self-import](docs/profile-import.md) adds user-reported details without changing publication.
- **Rendering** — one normalized snapshot feeds HTML pages, live iframes, SVG/PNG cards, badges, widgets,
  Open Graph, oEmbed and Discord Component Embeds. Themes are declarative token sets.
- **Privacy first** — explicit, recorded opt-in; joining the server never publishes anything; per-field
  visibility; revocation at the origin; account deletion; no presence history or user-supplied Discord tokens.
- **Dashboard & Card Studio** — Discord OAuth2 login, consent, visibility, customization, snippets, API keys.
- **[Languages](docs/dashboard.md#languages)** — English, Traditional Chinese (繁體中文) and Japanese (日本語)
  across public pages, dashboard, Card Studio and [embeds](docs/rendering.md#languages).

## Quick start (development)

```bash
uv sync --all-extras
cp examples/statuscord.conf .env  # configure your server secret and Discord app/bot credentials
cd web && npm ci && npm run build && cd ..
uv run --extra png playwright install chromium   # optional: browser tests and Chromium PNG cards
# (or the browser-free Takumi backend: see docs/rendering.md#png-backends)
uv run --all-extras pytest
uv run --all-extras statuscord serve            # http://localhost:8080
```

Live Discord integration still needs [manual verification](docs/manual-verification.md).
Login and presence collection need Discord credentials; the offline tests do not.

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
artwork (badges, decorations, nameplates, client icons) belong to Discord Inc.; Statuscord references them from
Discord's CDN and does not redistribute them. See [docs/assets-and-licensing.md](docs/assets-and-licensing.md).
