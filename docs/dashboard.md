# Dashboard and Card Studio

The SvelteKit application runs on the same origin as the API. From `web/`, run:

```sh
npm ci
npm run check
npm test
npm run build
```

Start `statuscord serve` from the repository root and open `/dashboard` or `/studio`. The build creates
`web/build/200.html` and `web/build/_app/`. FastAPI serves those files and applies a script policy;
use `npm run build` rather than calling Vite directly so the bootstrap is externalized. Set
`STATUSCORD_WEB_BUILD_DIR` in the server process to use another build directory. A missing build
returns a setup page with HTTP 503 on the dashboard routes, not a failure of the public API.

For hot reload, run `npm run dev` in `web/` alongside the API. The development proxy targets
`http://127.0.0.1:8080` by default (`STATUSCORD_DEV_BACKEND` overrides it). For the actual login flow,
use the configured public origin and register its `/auth/callback` with Discord. See [deployment](deployment.md).

## Publishing

1. Log in with Discord. Login imports profile data; neither login nor joining a shared guild publishes it.
2. Set **Visibility** and **Profile** first. The Discord ID, username, display name, avatar, account date
   and styling are part of a published identity. Hiding status gives an offline presence and hides
   activities and platforms. Hidden fields are filtered before public rendering, including API responses.
3. Review the notice, acknowledge it and choose **Start publishing**. The server records the consent
   version and timestamp. Presence needs a bot in a shared guild with the right intents.
4. Set an optional profile URL. Under **Embeds & API**, copy the stable ID-based integrations.
   Never put private information in KV. A generated API key is shown once; don't put it in public pages.
5. **Stop publishing** revokes public access and removes current presence from the store. It does not
   erase cached copies held by third parties. Use **Your data** to export or delete the account.

## Designing a card

Choose a theme and layout, edit its colors, fonts and dimensions, then toggle and reorder sections.
`GET /api/me` supplies the theme-specific layouts, token defaults, allowed choices, bounds and available
sections. Lengths are pixels, e.g. `320` or `320px`. Colors are `#rgb`, `#rrggbb`, `#rrggbbaa` or `transparent`.
Album-adaptive styling uses a blurred artwork backdrop when available, not an extracted color palette.

Drafts are rendered by `POST /api/me/preview` with `format: "html"` or `"svg"` and optional `card`,
`visibility` and `profile` objects. These are complete replacement sections, not partial patches.
The preview is private, not persisted, and works before publication; it cannot synthesize a live
presence the collector has not seen. **Save card** writes `PUT /api/me/card`. Export/import uses JSON
configuration only, not raw HTML, JavaScript or CSS. Hiding a card section is not a privacy setting.

Dashboard writes require the session cookie and the `X-CSRF-Token` from `GET /api/me`. Public integrations
do not need either. See [API](api.md) and [rendering](rendering.md).

## Offline checks

Build `web/` first, then run `uv run --all-extras pytest` from the root. With Playwright Chromium installed,
the browser tests route requests to an isolated test runtime and mock external imagery and WebSocket events.
They cover mobile Studio preview, save, switching to SVG and removal of a withdrawn card. The separate socket
tests exercise the actual server protocol. No live Discord login, uploads or deployment are performed.
