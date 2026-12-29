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

## Languages

Use the language menu in the header to switch between English (`en`), Traditional Chinese
(`zh-TW`) and Japanese (`ja`). This also works before login. The dashboard and Card Studio switch in
place without saving or discarding your edits. A selection is stored in the browser's `statuscord_lang`
cookie for up to a year, not in your Discord account or public profile.

A supported `?lang=` on a URL takes priority for that page without overwriting the saved preference.
Otherwise the UI uses your selection, then the browser’s language preferences, then English. Regional
variants match by primary language; all Chinese variants select Traditional Chinese. If cookies are
blocked, use an explicit URL such as `/dashboard?lang=ja`. The public pages also have a no-script
language form. See [embedding](rendering.md#languages) for static image URLs and live refreshes.

The Svelte message catalogs are in `web/src/lib/i18n/`; backend-supplied labels are keyed by stable
built-in IDs in `backend.ts`. Jinja and server-side renderers use `src/statuscord/render/locales/`.
Keep placeholders and message keys in sync across languages. Treat catalog values as text, not HTML.
Unknown extension labels, Discord content and technical server diagnostics may retain their original
language. The UI language does not change the API schema, visibility settings or consent version.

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

## Profile import (optional)

1. Sign in, open **Dashboard → Profile import**, and expand **Export from Discord Web**. Inspect the
   script before using it. Sign in to **your own** account on discord.com. Run the script only if you understand
   it and your client allows it. Never disable browser protections, paste a token, or provide a network log.
2. The snippet checks the current account and creates version 2 JSON locally. Review the clipboard contents
   in a local editor. If copying fails, use the console output or downloaded JSON. The snippet does not
   send an export to Statuscord. Leave `includeCatalog` and `inspectAssets` off for a basic export.
3. Paste into **Profile import → Review on this device**. Version 1 files also work. Nothing is selected
   initially. Select the fields you want, such as just your bio, banner or profile effect, then choose
   **Import selected fields**. Only the selection and its account ID are submitted. An import
   replaces the previous one; it never turns on publishing. On an already published profile the selected
   fields may be public immediately. **View saved import → Delete imported data** removes the import.
4. Manual profile edits take priority over imported bio, pronouns, theme and links. Clearing an override
   exposes the underlying imported value again. To hide a field use **Visibility**. Badges include Nitro
   and boost history. Links include connected accounts and custom preview links. Bio also governs custom
   preview Markdown. Profile effect and Profile frame have independent visibility switches. Neither
   requires Nameplate or Avatar decoration. Other unknown collectibles still require both. Theme colors are
   part of public styling. The Discord identity button is not a user-provided link.

No client modification is required. This is a one-time export: run it again after changing your profile.
Available fields depend on the client build and what it has loaded. The limited visible-field fallback
requires a matching avatar in your account panel and open profile. Badge and asset catalogs stay private;
the card uses displayed badges, not every earned or cataloged badge. See the
[implementation notes](profile-import.md) for details.

## Profile builder: Discord link previews

Use **Dashboard → Profile builder** for the Discord link layout. **Card Studio** still controls website
cards, SVG and PNG. Hide or reorder modules with the handles or arrow buttons. Identity gets first claim
on space if enabled; move other important items higher. Toggle avatar separately, adjust accent, or add
Markdown and up to four HTTPS buttons with optional Unicode emoji. Visibility settings still apply.
The built-in Discord button links to the account; the remaining slots use your custom buttons first.
**Tuck accounts into a menu** moves connected accounts, and links that don't fit, behind a `•••` button at the
end of that row. It holds up to eight items; further accounts stay as buttons while the row has room. Older
Discord mobile apps can't open it in link previews, so it is off by default. `/presence` follows the same
setting.

Cards show up to six badges and a `+N` counter. Expand the row on a web card to see the full list.
Link previews start at six badges and three activities (including Spotify), not storage limits.
Turn off **Follow profile automatically** to select and order specific badges or apps from the visible
snapshot. Use **Refresh presence** after changing apps. Unavailable items are skipped. The live preview
uses the server-built payload, shows when it had to cut something, and approximates Discord typography.
An empty layout uses Open Graph. **Save link preview** persists the draft. Reset or import a layout to
preview it before saving; exported layout files contain custom text, links and selected IDs, not profile
history. Review a file before sharing it. Discord may cache a previously shared preview.

The browser test exercises local review, selective import, mobile sizing, ordering, custom text, save,
reload, reset and layout import against the compiled dashboard and an isolated API.
