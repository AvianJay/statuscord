# Discord "Component Embeds" (Components V2 link previews for websites): research report

- **Prepared:** 2026-12-16, for Statuscord.
- **Updated:** 2026-12-29 with Collapsibles and Overflow Menus (§1, §2.1, §3, §6), from the Component Embeds page at [`57079a0e`][ce-src-1223] (2026-12-23). The rest was not rechecked.
- **Docs version read:** `discord/discord-api-docs` `main` at [`b8ab462b`][repo-head] (2026-12-15). The Component Embeds page was last changed in [`2d337dbb`][ce-src] (2026-10-06). The Link Previews overview was last changed in [`288cc894`][lp-src] (2026-11-23).
- **Evidence labels used below:**
  - **[Official]**: Discord developer docs, developer changelog, or Discord Support Center.
  - **[Staff comment]**: a GitHub comment from an account whose profile lists `@discord` as its company, or from the author of the official docs PR. These come from the people who ship the feature, but they are not documentation.
  - **[Community]**: third-party observation or library behaviour. Verify before relying on it.
  - **[Local measurement]**: measured for this report; the method is described where it is used.

---

## 1. Summary

**Verdict: the feature exists. It is official, public, and documented.** Discord's official name is **"Component Embeds"**, a sub-page of the new **"Link Previews"** docs section ([CE], [LP]). It was announced in the developer changelog on **October 5, 2026** in the entry *"Component Embeds and Link Preview Docs"* ([CL], [CL-src]). The docs PR [#8606][pr8606] merged on 2026-10-06.

> "Websites can now customize how their links look when shared on Discord. Add a `discord:component-embed` JSON payload to your page and Discord renders the link preview using a Components V2 layout instead of the default preview. Component embeds are display-only, so nothing sends an interaction, and you don't need an app or a bot to use them." ([CL])

**Status:** publicly released. No allowlist or eligibility programme is documented. It is still young, though:

- Both pages carry the warning **"Link previews are subject to change."** ([CE], [LP])
- On 2026-09-30, five days before the announcement, a staff member called it "not officially released" ([staff, #8632][i8632-c]).
- Behaviour fixes were deployed on 2026-10-03, 2026-10-22 and 2026-12-03 (see §3).

The mechanism closely matches the owner's description. Corrections and specifics:

| Owner's assumption | Reality (source) |
|---|---|
| Discovered via HTML metadata | Yes. Either an inline `<script id="discord:component-embed" type="application/json">` in `<head>`, or `<link rel="discord:component-embed" type="application/json" href="…">` pointing at a JSON file on the same site. `type` may also be `application/vnd.discord.component-embed+json`. ([CE]) |
| JSON endpoint | Optional. Inline JSON in the page works too. A linked JSON URL must be absolute and on the page's host, a subdomain of it, or its parent domain. The JSON may be served with any `Content-Type`, or none. ([CE]) |
| Renders Container, Section, TextDisplay, Thumbnail, link Button | Yes. Allowed types are 1 Action Row, 2 Button (link style `5` only), 9 Section, 10 Text Display, 11 Thumbnail, 12 Media Gallery, 14 Separator and 17 Container, plus since 2026-12-23 24 Collapsible, 25 Overflow Menu and 26 Menu Action Item (link style `3` only). Exactly one top-level Container is allowed, and Containers cannot be nested. ([CE]) |
| Custom emoji | Partly documented. The button `emoji` key is allowed, and Text Display "uses Discord markdown", whose syntax includes `<:name:id>`. **Whether guild emoji or application emoji render inside component embeds is not documented.** Community production use shows `<:name:id>` rendering, including app-uploaded emoji. ([CE], [REF], [Community: FxEmbed][fx-src], [Community: discord-component-embed][dce-readme]) |
| Name: "Component Embed" | Correct: "Component Embeds". In the message API the resulting embed has `type: "components"` ([MSG]). The names `application/json+discord`, `discord:components` and "website embeds" do **not** exist in the docs (§4). |

### Key numbers (component embeds)

| Item | Value | Source |
|---|---|---|
| Payload size | **3,000 bytes** for inline and linked JSON. Escapes such as `\u003c` count at their full length. | [CE] |
| Components | **≤ 40**, including the parent Container | [CE] |
| Media Gallery items | **≤ 10 across the whole embed**. Thumbnails don't count. | [CE] |
| Fetch budget | **10 s** for the whole fetch, including every image in the payload | [CE] |
| Media URL | `http`/`https`, **≤ 2,048 chars** | [CE] |
| Image formats | `.png .gif .jpg .jpeg .webp .avif` (no SVG) | [CE] |
| Video formats (gallery only) | `.mp4 .webm .mov`; preview frame with play controls, no autoplay | [CE] |
| Button | `style: 5` only. Allowed keys: `id, type, url, style, label, emoji, disabled`. Any other key invalidates the payload. | [CE] |
| Overflow Menu | **1–8** groups, **≤ 8** items in the whole menu | [CREF] |
| Menu Action Item | `style: 3` only, `label` required. Allowed keys: `id, type, url, style, label, description, emoji, disabled`. Any other key invalidates the payload. | [CE], [CREF] |
| Collapsible | **1–10** items; plain-text `label` and optional `description`, 1–100 chars each | [CREF] |
| Crawler UA | page: `Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)`; linked JSON: `Discordbot/2.0` | [CE] |
| Preview cache | ~30 min; bust with a new query string (e.g. `?v=2`) | [LP] |
| Debugger | https://discord.com/developers/embeds | [LP], [CE] |

---

## 2. Confirmed (official, cited)

### 2.1 Component Embeds: discovery, schema, limits

**Prerequisites** ([CE], section "Prerequisites"):
- The page is served as `text/html` or `application/xhtml+xml`, not as a download with `Content-Disposition: attachment`.
- The tag is in the server-rendered markup. "Discord does not execute code, so a tag injected by a client-side script is never seen."
- Discord's crawler can reach the page. Pages are fetched with UA `Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)`; linked JSON is fetched with `Discordbot/2.0`.
- "The whole fetch, including every image in the payload, must finish within 10 seconds."
- Open Graph tags are present, so a standard preview is available when a component embed can't be shown.

**General page-fetch rules**, which also apply to standard previews ([LP], "How Discord Reads Your Page"):
- One `GET` of the shared URL over HTTP or HTTPS.
- 2xx response.
- At most 5 redirects.
- At most 50 MB returned.
- The whole fetch, including measuring images and video, completes within 10 s.

**Delivery options** ([CE], "Adding the Payload"):

```html
<!-- Option 1: inline, inside <head> -->
<script id="discord:component-embed" type="application/json">{ "component": { "type": 17, "components": [ … ] } }</script>

<!-- Option 2: linked JSON on the same site (host, a subdomain of it, or its parent domain) -->
<link rel="discord:component-embed" type="application/json" href="https://example.com/embeds/article.json">
```

- `type` on either element may be `application/json` or `application/vnd.discord.component-embed+json` ([CE]). The vendor type was added on 2026-10-03 ([staff, PR #8606][pr8606-deploy]).
- "For both options, there is a 3,000-byte limit. Escape sequences like `\u003c` also count toward it at their full length." ([CE])

**Payload schema** ([CE], "Payload Structure"):

```json
{ "component": { "type": 17, "components": [ { "type": 10, "content": "…" } ] } }
```

- There is one field, `component`, which holds a [Container][cref-container]. "No other component can exist at the top level with the container." A Container cannot contain another Container ([CE], the Container footnote under "Compatible Components").

**Compatible components** ([CE], "Compatible Components"):

| Type | Component | Embed-specific rule ([CE]) |
|---|---|---|
| 1 | Action Row | |
| 2 | Button | Link style (`style: 5`) only. May contain only `id`, `type`, `url`, `style`, `label`, `emoji`, `disabled`, and needs a `label`, an `emoji`, or both. "Any other key invalidates the entire payload." |
| 9 | Section | |
| 10 | Text Display | Content uses Discord markdown (links to [Message Formatting][ref-fmt]) |
| 11 | Thumbnail | |
| 12 | Media Gallery | Items capped at 10 across the entire embed, not per component. Thumbnails don't count. |
| 14 | Separator | |
| 17 | Container | Must be the only top-level component; cannot contain another Container |
| 24 | Collapsible | Since 2026-12-23 |
| 25 | Overflow Menu | Since 2026-12-23 |
| 26 | Menu Action Item | Since 2026-12-23. Link style (`style: 3`) only. May contain only `id`, `type`, `url`, `style`, `label`, `description`, `emoji`, `disabled`. "Any other key invalidates the entire payload." |

- "A component embed can contain up to 40 components, including the parent Container component." ([CE])
- Warning: "Some component validation failures can result in no embed being shown. Use the Embed Debugger to diagnose issues with your embed." ([CE])
- **Per-component limits inherited from the Components reference** ([CREF]). The Component Embeds page links to these structures but does not restate them; treating them as applicable is an inference.
  - Section: 1–3 Text Display children plus one `accessory` (Button or Thumbnail).
  - Action Row: up to 5 buttons and Overflow Menus combined.
  - Overflow Menu: only in an Action Row or as a Section `accessory`. Groups have an optional `label` (1–80 chars). The menu and each item count toward the 40 components.
  - Menu Action Item: `label` 1–80 chars, `description` 1–100, `url` max 512.
  - Collapsible: top level or inside a Container, never nested. Items hold Action Rows, Sections, Text Displays, Media Galleries, Files or Separators, and start closed unless `expanded` is `true`. The Collapsible and the nested components count toward the 40; the items don't.
  - Button: `label` max 80 chars; link `url` max 512 chars.
  - Container: `accent_color` RGB `0x000000`–`0xFFFFFF`; `spoiler`.
  - Thumbnail and gallery item `description` (alt text): max 1,024 chars; `spoiler`.
  - Separator: `divider` (default `true`); `spacing` `1` (small) or `2` (large).
  - Component `id`: a 32-bit integer, unique within the message.

**Media** ([CE], "Media"):
- Thumbnails and gallery items take an [unfurled media item][cref-umi]. Discord fills in width, height, content type, placeholder and proxy URL after fetching the asset.
- Video in a Media Gallery shows a preview frame with play controls and does not autoplay.
- URLs must be `http`/`https` and at most 2,048 characters.
- Video formats: `.mp4`, `.webm`, `.mov`. Image formats: `.png`, `.gif`, `.jpg`, `.jpeg`, `.webp`, `.avif`.
- The general Components reference says "Thumbnails currently only support images, including animated formats like GIF and WebP. Videos are not supported" ([CREF], Thumbnail).
- Only `url` is settable on an unfurled media item ([CREF], "Unfurled Media Item"). For component embeds, staff deployed filtering on 2026-10-03 so that "only `url` is allowed" ([staff][pr8606-deploy]).
- Discord's servers fetch media, not the user's client. LAN or localhost URLs won't load ([AIP], general statement about Discord's "media unfurler"). Viewers receive media through Discord's own servers ([SUP-BOT]).

**Full official example** ([CE], "Full Example"). It uses Section with a Text Display and a link-button accessory, a Media Gallery with item `description`, Text Display, Separators with `spacing`, an Action Row of three link buttons, and a Section with a `spoiler: true` Thumbnail. Container-level `accent_color` and `spoiler` are also used.

**Fallback** ([CE], "Open Graph Fallback"): "Add these tags alongside the component-embed payload as a fallback whenever a component embed unfurl fails." The example uses `og:title`, `og:description`, `og:image`, `og:url`, `og:type`, and `twitter:card=summary_large_image`.

**How it appears in the API** ([MSG], Embed Structure / Embed Types; [CL]):
- The message's embed has `type: "components"`.
- Its new `components` field, "only present on `components` type embeds", holds the single Container.
- Community libraries already model this: discord-api-types has `EmbedType.Components = 'components'` ([dapi-types]); discord.py has an open PR ([dpy10528]).

**Display-only:** "nothing sends an interaction, and you don't need an app or a bot" ([CL]).

**Who triggers it:**
- Previews are generated when a link is posted.
- `EMBED_LINKS` (`1 << 14`): "Links sent by users with this permission will be auto-embedded" ([PERM]).
- Discordbot visits a link only "when a link is actually shared in a message. There's no continuous scanning or crawling" ([SUP-BOT]).

### 2.2 Standard link unfurling (Open Graph / Twitter Card / oEmbed): the fallback layer

All from [LP] unless noted.

- **Tag parsing:**
  - The key comes from `name`, else `property`. The value comes from `content`, else `value`. Keys are case-sensitive.
  - For title, description and site name, the first non-empty tag wins. For layout, color and date tags, the last one wins.
- **Tags read:**
  - Title and description:
    - Title: `og:title`, `twitter:title`.
    - Description: `og:description`, `twitter:description`. These are plain text unless `og:type` is `rich`, in which case they are rendered as Discord markdown.
    - `<title>` + `<meta name="description">`: used only as a pair, and only when no OG/Twitter title or description exists.
    - Provider name: `og:site_name`.
  - Images:
    - `og:image`, `og:image:url`, `og:image:secure_url`, `twitter:image`, `twitter:image:src`.
    - Dimensions: `og:image:width`/`height`, `twitter:image:width`/`height`.
    - `og:image:type`.
    - Alt text: `og:image:alt`, `twitter:image:alt`.
  - Video:
    - `og:video`, `og:video:url`, `og:video:secure_url`, `twitter:player:stream`.
    - Dimension tags.
    - Type: `og:video:type` / `twitter:player:stream:content_type`. Only `video/mp4`, `video/webm` and `video/quicktime` are accepted.
  - Layout:
    - `og:type`: only `rich`, `video`, `video.*` and `instapp:photo` matter.
    - `twitter:card`: `player`, `summary_large_image` and `photo` change the layout.
  - Other:
    - `theme-color`: accent color; `#RRGGBB` or `#RRGGBBAA` only.
    - `og:pubdate`, `pubdate`, `iso-8601-publish-date`: full RFC 3339.
    - A top-level JSON-LD `VideoObject`.
    - `<link type="application/json+oembed">`: oEmbed discovery.
- **Layouts:**
  - Default: text with a small image.
  - `twitter:card=summary_large_image`: large image below the text.
  - `photo` or a direct image URL: image only.
  - Video player: `og:type=video.other` or `twitter:card=player`, plus a video file.
  - Two or more `og:image` tags: gallery of up to 4.
  - `og:type=rich`: markdown text with a small thumbnail.
- **Images:**
  - Formats: `.png .gif .jpg .jpeg .webp .avif`. SVG is not listed.
  - Declare width and height; otherwise Discord fetches the image to measure it.
  - Relative URLs must start with `/`.
  - Dimension, type and alt tags attach only to `og:image` / `twitter:image`.
  - A direct image URL needs no metadata.
  - "To display up to 10 images, use Component Embeds."
- **Video:**
  - Formats: `.mp4 .webm .mov`.
  - `og:image` is required and becomes the preview frame.
  - Serve over https.
  - If the file can't be measured and no dimensions are declared, the video is dropped.
  - Codec guidance, [Staff comment] ([pr8606-codec]): H.264 is the safest; VP9 is the safest for `.webm`; AV1 may have issues on mobile.
- **Audio:** a direct audio-file link produces an `audio` embed with an inline player. Announced 2026-11-23 ([CL]).
- **oEmbed:**
  - JSON only, via `<link type="application/json+oembed" href="…">`. The first match is used. It runs *after* Open Graph.
  - Fields used:
    - `title`: only if there is no OG/Twitter title.
    - `thumbnail_url`: only if there is no OG image. It requires `thumbnail_width` and `thumbnail_height`.
    - `author_name`, `author_url`: "oEmbed is the only way to put an author on a preview."
    - `provider_name`, `provider_url`: override `og:site_name` and link it.
    - `type`: only if no `og:type`/`twitter:card`.
  - **Ignored:** `html`, `url`, `width`, `height`, `cache_age`. Fetch and parse errors are ignored.
- **Limits:**

  | Field | Limit | Over the limit |
  |---|---|---|
  | Title | 70 bytes, 3 lines | trimmed |
  | Description | 350 bytes, 20 lines | trimmed |
  | `og:site_name` | 256 chars | no preview at all |
  | Image alt | 4,096 chars | no preview at all |
  | Any URL | 2,048 chars | no preview at all |
  | Images per link | 4 | extras not shown |
  | Links per message | 5 | later links get no preview |

  HTML in the description appears literally.
- **Caching:**
  - "Discord caches previews for about 30 minutes." Editing tags and resharing the same URL shows the old card until then.
  - Use a new query string such as `?v=2`, or the Embed Debugger.
  - The debugger "shows how Discord reads a URL, including which tags it picked up and which layout it chose".
- **Crawler identity** ([SUP-BOT], last updated 2026-12-15):
  - UA `Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)`.
  - "You can check for the word "Discordbot" anywhere in that text. Other parts of it might change over time."
  - The UA can be faked. Verify the source IP against the official list at [IPR-json] (also `.txt`, [IPR-txt]) and recheck periodically.
  - Website owners may want to know about the bot "to show slightly different information, or to make sure your firewall doesn't accidentally block it".
- **Media caching and privacy** ([SUP-BOT]): linked images and video "may also be saved for a while", and viewers receive them through Discord's servers, which keeps viewer IPs private.
- **Viewer-side controls** ([SUP-AE]):
  - Users can disable auto-embed under *User Settings → Text & Images*.
  - Wrapping a link in `< >` suppresses its embed.
- **Custom emoji or markdown in OG descriptions:**
  - Markdown renders only for `og:type=rich` ([LP]).
  - Custom emoji in rich descriptions are **not documented** (see §6).

### 2.3 Components V2 for app messages (bots, interaction responses, webhooks)

**Flag:** `IS_COMPONENTS_V2 = 1 << 15` = **32768** ([MSG], Message Flags).
- "Once a message has been sent with this flag, it can't be removed from that message." ([MSG], [CREF])
- Introduced on 2025-04-22. On 2025-04-29 the limit was raised to **40 total components**, with **no top-level limit** (previously 10) and **no per-Container limit** (previously 10) ([CL]). Legacy messages still allow up to 5 action rows ([CREF]).

**Restrictions with the flag:**
- Create Message: "the message can only contain `components`. Providing `content`, `embeds`, `sticker_ids`, `poll`, or `shared_client_theme` will fail with a 400 BAD REQUEST" ([MSG], Create Message).
- "Attachments won't show by default — they must be exposed through components" ([CREF]).
- Text Display: "The character count of all text display components in a message or modal may total up to 4000 characters" ([CREF]).
- Mentions inside Text Display ping according to `allowed_mentions` ([CREF]).

**Component types** ([CREF], Component Types):

| Type | Name | Usage |
|---|---|---|
| 1 | Action Row | Message |
| 2 | Button | Message |
| 3 | String Select | Message, Modal |
| 4 | Text Input | Modal |
| 5 | User Select | Message, Modal |
| 6 | Role Select | Message, Modal |
| 7 | Mentionable Select | Message, Modal |
| 8 | Channel Select | Message, Modal |
| 9 | Section | Message |
| 10 | Text Display | Message, Modal |
| 11 | Thumbnail | Message |
| 12 | Media Gallery | Message |
| 13 | File | Message |
| 14 | Separator | Message |
| 17 | Container | Message |
| 18 | Label | Modal |
| 19 | File Upload | Modal |
| 21 | Radio Group | Modal |
| 22 | Checkbox Group | Modal |
| 23 | Checkbox | Modal |

**Per-component rules** ([CREF]):
- **Action Row:** up to 5 buttons, or exactly one select.
- **Button:**
  - Styles: 1 Primary, 2 Secondary, 3 Success, 4 Danger, **5 Link**, 6 Premium.
  - `label` max 80. `custom_id` 1–100. Link `url` max 512.
  - `emoji` is a partial emoji (`name`, `id`, `animated`).
  - Link buttons **must** have `url`, cannot have `custom_id`, and send no interaction.
  - Buttons live in an Action Row or as a Section `accessory`.
- **Section:** 1–3 children, which may currently only be Text Display. The `accessory` is a Button or Thumbnail. Discord says both lists may grow, so don't hard-code them.
- **Text Display:** markdown, "including mentions (users, roles, etc) and emojis".
- **Thumbnail:**
  - Usable only as a Section accessory.
  - Images only, including animated GIF/WebP; no video.
  - `description` max 1,024; `spoiler`.
- **Media Gallery:** 1–10 items; item `description` max 1,024; `spoiler`.
- **File:** supports **only** `attachment://<filename>`. `name` and `size` are response-only.
- **Separator:** `divider` (default `true`); `spacing` 1 or 2 (default 1).
- **Container:**
  - Children may be Action Row, Text Display, Section, Media Gallery, Separator, or File (no Container).
  - `accent_color` `0x000000`–`0xFFFFFF`; `spoiler`.
- **Unfurled media item:**
  - `url` "Supports arbitrary urls and `attachment://<filename>` references". Only `url` is settable.
  - Discord fills `proxy_url`, `width`, `height`, `placeholder`, `content_type`, `flags` (`IS_ANIMATED`), `content_scan_metadata`, and `attachment_id`.
- **`id`:** optional 32-bit integer, unique within the message, generated if omitted. `0` is treated as empty.

**Where V2 messages can be sent:**
- **Bot messages:** Create Message with `flags` including `IS_COMPONENTS_V2` ([MSG]).
  - Max request size 25 MiB ([MSG]).
  - Per-file upload limit is 20 MiB by default ([REF], Uploading Files).
- **Interaction responses:**
  - Allowed callback flags are `SUPPRESS_EMBEDS`, `EPHEMERAL`, `IS_COMPONENTS_V2`, `IS_VOICE_MESSAGE` and `SUPPRESS_NOTIFICATIONS`.
  - With `DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE`, only `EPHEMERAL` is valid. "If you'd like to create a component based message with `IS_COMPONENTS_V2` you must do that with the edit original response endpoint" ([INT], Messages).
- **Webhooks (Execute Webhook, [WH]):**
  - Allowed flags: `SUPPRESS_EMBEDS`, `SUPPRESS_NOTIFICATIONS`, `IS_COMPONENTS_V2`.
  - "Application-owned webhooks can always send components. Non-application-owned webhooks cannot send interactive components, and the `components` field will be ignored unless they set the `with_components` query param."
  - `with_components` "allows application-owned webhooks to use all components and non-owned webhooks to use non-interactive components" (defaults to `false`). It also exists on Edit Webhook Message.
  - Using Message Components repeats that components sent via webhook need `?with_components=true` or are ignored ([UMC]).
  - Link buttons via non-app-owned webhooks: "This is now possible with `?with_components=true`!" ([staff, Discussion #6990][disc6990], 2025-02-07).
  - Documented caveat: with `IS_COMPONENTS_V2`, "Providing `content`, `embeds`, `files[n]` or `poll` will fail with a 400 BAD REQUEST" ([WH]). This seems to conflict with File components needing uploads; see §6.
- **Editing:**
  - `IS_COMPONENTS_V2` can be *set* on edit but never unset.
  - When setting it, reset `content`/`poll` to `null` and `embeds`/`sticker_ids` to `[]`, or the edit fails with 400 ([MSG], Edit Message; webhook equivalent in [WH]).

**Media references:**
- External `https://…` URLs or `attachment://filename` in Thumbnail and Media Gallery.
- `attachment://` only in File ([CREF]).
- Uploads use `multipart/form-data` with `files[n]` ([REF], Uploading Files).

**Emoji in Text Display:**
- Official: Text Display supports emojis ([CREF]). Syntax is `<:NAME:ID>` / `<a:NAME:ID>` ([REF], Message Formatting).
- [Staff comment]: "App emojis in text displays render fine and are used by many bots" ([i8655-c]).
- [Staff comment]: emoji inside **masked-link text** is intentionally not rendered and breaks the link. "components are just following the behavior that message content already had" ([i7673-c]).

**Rate limits** ([RL]):
- 50 requests/s global per bot. Interaction endpoints are not bound to it.
- The invalid-request limit is **10,000 per 10 minutes** (401/403/429). Stop using webhooks that return 404.

### 2.4 Application Emojis

| Item | Value | Source |
|---|---|---|
| List | `GET /applications/{application.id}/emojis`. Returns `{"items": [emoji…]}`, including `user`. | [EMO] |
| Get | `GET /applications/{application.id}/emojis/{emoji.id}` | [EMO] |
| Create | `POST /applications/{application.id}/emojis`. JSON `name`, `image` (image data, "the 128x128 emoji image"). | [EMO] |
| Modify | `PATCH /applications/{application.id}/emojis/{emoji.id}`. JSON `name` only. | [EMO] |
| Delete | `DELETE /applications/{application.id}/emojis/{emoji.id}`. Returns `204 No Content`. | [EMO] |
| Max per app | **2,000** emojis "that can only be used by that app" | [EMO], [CL] (2024-07-18) |
| Auth | bot token, or the app's settings in the Developer Portal | [EMO] |
| File size | **256 KiB** for static and animated. Larger fails with 400 (no JSON code). | [EMO] |
| Upload formats | JPEG, PNG, GIF, WebP, AVIF | [EMO], [REF] |
| Serving | CDN `emojis/{emoji_id}.{png,jpg,webp,avif,gif}`. Animated WebP/AVIF: `?animated=true`. `?size=` is any power of two from 16 to 4096. AVIF output added 2026-12-04. | [REF], [CL] |
| Permission | "The `USE_EXTERNAL_EMOJIS` permission is not required to use app emojis." | [EMO] |
| Where usable | Official: "use them as custom emojis anywhere on Discord"; "Support for user-installable apps". No per-surface list is published. | [CL] |
| Button emoji | partial emoji `name`, `id`, `animated` | [CREF] |
| Text Display markdown | supported (emoji in Text Display; app emoji confirmed rendering by staff) | [CREF], [i8655-c] |
| Webhooks | [Community] Only webhooks owned by the same app render app emoji; a channel-settings webhook shows `:dot:` text. Proposed as docs PR [#8705][pr8705] (open, unmerged). | [pr8705] |
| Name rules | Discord's developer docs don't state them. Support Center (server emoji): "at least 2 characters long and can only contain alphanumeric characters and underscores". discord.py: "between 2 and 32 characters long". | [SUP-EMO], [dpy-api] |
| Rate limits | No app-emoji-specific limit is documented. The docs say emoji routes "do not follow the normal rate limit conventions… limited on a per-guild basis" (written for guild routes). | [EMO], [RL] |

---

## 3. Experimental, limited, or recently changed

1. **Release timeline.**
   - Docs PR opened 2026-09-16 ([pr8606]).
   - Staff on 2026-09-30: "this feature is not officially released" ([i8632-c]).
   - Improvements deployed 2026-10-03 ([pr8606-deploy]).
   - Changelog entry dated 2026-10-05; PR merged 2026-10-06 ([CL], [pr8606]).
   - The "subject to change" warning remains ([CE], [LP]).
2. **Changes deployed on 2026-10-03** ([staff comment][pr8606-deploy]):
   - Fixed images not displaying.
   - Added `id` to the allowed button fields.
   - Unfurled media items now accept only `url`.
   - Fixed the 40-component check.
   - Added the `application/vnd.discord.component-embed+json` type.
   - The debugger now gives clear errors instead of "Internal error".
3. **Validation failures behave differently.**
   - [Staff]: "using more than 40 components will cause it to fall back to open graph. but other validation errors like invalid ids will not" ([pr8606-40]).
   - [Staff]: "most payloads that fail general component validation (rather than embed-specific validation) will result in no embed for now. we may change this eventually" ([pr8606-gen]).
   - [Staff]: "Invalid ids will still break unfurling though. You are free to not send the id field." ([pr8606-ids])
   - [Community test]: an inline payload of 2,901 bytes rendered, while 3,101 bytes fell back to Open Graph. 41 components showed nothing, but that was before the 2026-10-03 fix ([pr8606-dhruv]).
4. **Bugs fixed since launch.** Mobile clients often get fixes later, per staff in [i8756-c] and [i8072-c2].
   - Media Gallery media in component embeds was falsely shown as sensitive (fixed 2026-09-30, [i8632-c]).
   - Sites could inject `content_scan_metadata` (fixed 2026-10-03, [i8633-c]).
   - Component-embed media hosted on `cdn.discordapp.com` (e.g. a custom-emoji image used as a Thumbnail) returned 404 (fixed 2026-10-22, [i8681-c]).
   - An animated WebP `og:image` animated only when the URL ended in `.webp` (fixed 2026-12-03 for desktop/web; "mobile will take some time", [i8756-c]).
   - Overflow Menus in link previews didn't open on mobile. Fixed in iOS 359.1 and Android 359.24 ([staff, 2026-12-23][i8800-c]); menus in bot messages were never affected ([i8800]). Older apps still show a button that does nothing, so Statuscord's menu is opt-in.
5. **Open issues to watch.**
   - The Embed Debugger mis-renders `#` headings, omits alt text, and is reported to serve a cached snapshot ([i8693], open). Staff separately stated "The embed debugger bypasses the cache" ([pr8606-dbg]). These conflict.
   - Intermittent missing images in webhook embeds and components ([i8555], open). Staff: Discord "deliberately cache[s] failures (for a shorter amount of time…)" ([i8555-c1]), and recommends not delaying responses to the media proxy ([i8555-c2]).
   - An undocumented processed-size limit (HTTP 413, formerly 500) applies to large CV2/embed payloads on webhooks, and slightly differently on Create Message ([i8554], open).
6. **Community-observed behaviours** (not in the docs):
   - Custom emoji in component-embed Text Display and on link buttons: FxEmbed ships `<:Name:id>` inside component-embed text in production. Its code comment says "Discord only needs the ID to match, so any valid name works" ([fx-src]). The discord-component-embed README says "Emojis you upload to your app in the Discord Developer Portal work." ([dce-readme]).
   - `<t:…>` timestamps in component embeds (FxEmbed, [fx-src]).
   - Link-button URL schemes `http`, `https`, `discord` (validator rule in [dce-readme]).
   - Each escaped `<` costs 6 bytes. Escaping only `</` and `<!--` saves bytes ([dce-changelog]).
   - The debugger accepts `?url=` (URL in [i8693]) and calls an internal `/unfurler` endpoint ([i8736-c]). Undocumented; don't depend on it.
7. **Collapsibles and Overflow Menus** reached messages on 2026-12-17 and component embeds on 2026-12-23 ([CL], [pr8799]). Neither the changelog nor the reference describes what clients without support show.
8. **WAF and bot interstitials break unfurls.** [Staff]: a site returning a verification page ("One moment, please…") to the unfurler gets no embed; "allowlist Discordbot user agent or disable bot verification" ([i8736-c]).

---

## 4. Unsupported or not found

**Not supported, per the docs:**
- Interactive components. Component embeds are "display-only, so nothing sends an interaction" ([CL]). Non-link buttons, selects (3, 5–8), text input, File (13) and modal components (18+) are not in the compatible list ([CE]).
- More than one top-level component, nested Containers, or keys outside the button whitelist (the latter invalidates the payload) ([CE]).
- `attachment://` media in component embeds. Media must be `http`/`https` ([CE]).
- SVG images. They are not in any supported format list ([CE], [LP]).
- JavaScript-injected tags, since Discord does not execute code ([CE], [LP]).
- oEmbed `html`, `url`, `width`, `height`, `cache_age`, and non-JSON oEmbed ([LP]).
- Thumbnails with video ([CREF]).

**Not found anywhere in the docs** (all 189 `developers/**/*.mdx` files at `b8ab462b` were searched):
- Media type `application/json+discord`.
- Attribute value `discord:components` (plural). The real value is `discord:component-embed`.
- A feature called "rich preview" or "website embeds".
- An allowlist or eligibility programme.
- An HTTP-header-based cache control for previews.
- Live refresh of previews already posted in messages.

**Searches performed:**
- The discord-api-docs repo tree; the commit history of both link-preview pages; PR [#8606][pr8606] (description, conversation and inline review comments).
- Issue and PR search: "component embed(s)", `component-embed`, "link preview", `discord:component-embed`, "unfurl components", emoji and application-emoji queries, "embed debugger", `with_components`.
- The changelog for 2025–2026, including the CV2 launch and limits, Application Emoji, Component Embeds, Audio Link Previews, and AVIF.
- Discord Support Center articles via the Help Center API.
- Web search for official blog posts. None were found; the changelog is the announcement.
- Community sources: FxEmbed, discord-component-embed/seedcord, discord-api-types, discord.py, and a dev.to article.

---

## 5. Recommended implementation for Statuscord

The stack is FastAPI + Jinja2 + discord.py ≥ 2.6, with optional Playwright and resvg. Statuscord should treat link previews as three layers sharing one payload builder.

### 5.1 Layer A: always-on Open Graph baseline (every `/@name` page)

Server-render this in the profile page `<head>`; never inject it client-side ([LP]):

```html
<meta charset="utf-8">
<meta property="og:site_name" content="Statuscord">
<meta property="og:title" content="Example Name (@example)">
<meta property="og:description" content="Online · Listening to Spotify">   <!-- ≤350 bytes; plain text -->
<meta property="og:url" content="https://statuscord.com/@example">
<meta property="og:image" content="https://statuscord.com/@example/card.png">  <!-- PNG/WebP, never SVG -->
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Statuscord profile card for Example Name">
<meta name="theme-color" content="#5865F2">          <!-- #RRGGBB or #RRGGBBAA only -->
<meta name="twitter:card" content="summary_large_image">
<link type="application/json+oembed" href="https://statuscord.com/oembed?url=https%3A%2F%2Fstatuscord.com%2F%40example">
```

- The 1200×630 size follows the official example; Discord does not require it ([LP]). Always declare the dimensions so Discord need not measure the image ([LP]).
- Use the existing optional Playwright "PNG cards / Open Graph images" extra to render `card.png`.
- Rasterise SVG badges to PNG or WebP: SVG is unsupported ([LP]) and is not an accepted emoji upload format ([EMO]).
- Use oEmbed for the author line. Return `author_name` (display name), `author_url` (profile URL), `provider_name` "Statuscord" and `provider_url`. If you include `thumbnail_url`, include `thumbnail_width` and `thumbnail_height` too ([LP]).
  - The oEmbed spec at https://oembed.com/ also specifies `rel="alternate"` for discovery. Discord's docs example omits it, so test either form in the debugger.
- Keep `og:title` short (title is trimmed at 70 bytes). Keep URLs under 2,048 chars ([LP]).

### 5.2 Layer B: component embed on the same page

**Choose inline (Option 1) by default.** It avoids a second fetch inside the 10-second budget, and the payload ships with the page ([CE]).

- Use `type="application/vnd.discord.component-embed+json"`. It is documented and unambiguous ([CE]).
- Offer Option 2, linked JSON, only if a separately cacheable `https://statuscord.com/@name/embed.json` is useful.
  - The JSON must be on the same host, a subdomain, or the parent domain ([CE]).
  - It is fetched with UA `Discordbot/2.0`, not the Mozilla-prefixed string ([CE]), so WAF rules must match the substring `Discordbot` ([SUP-BOT]).

**Payload shape.** The example below uses only documented fields, with no `id`s:

```json
{"component":{"type":17,"accent_color":5793266,"components":[
 {"type":9,"components":[
   {"type":10,"content":"## [Example Name](https://statuscord.com/@example)\n-# @example · 🟢 Online"},
   {"type":10,"content":"💭 building cool things"}],
  "accessory":{"type":11,"media":{"url":"https://cdn.discordapp.com/avatars/USER_ID/AVATAR_HASH.webp?size=256"},"description":"Avatar of Example Name"}},
 {"type":14,"spacing":1},
 {"type":9,"components":[
   {"type":10,"content":"<:spotify:APP_EMOJI_ID> **Listening to Spotify**\nSong — Artist\n-# since <t:1797000000:R>"}],
  "accessory":{"type":11,"media":{"url":"https://i.scdn.co/image/ALBUM_ART_ID"}}},
 {"type":14,"divider":false},
 {"type":1,"components":[
   {"type":2,"style":5,"label":"View profile","url":"https://statuscord.com/@example"},
   {"type":2,"style":5,"label":"Open in Discord","url":"https://discord.com/users/USER_ID"}]},
 {"type":10,"content":"-# Statuscord · snapshot <t:1797000000:R>"}]}}
```

- [Local measurement] I measured a payload of this shape with realistic values: 18-digit IDs, an animated-avatar hash, and two extra app-emoji badges in the header line. It has 14 components including the Container.
  - Serialised compact as raw UTF-8 with only `</` and `<!--` escaped: **1,109 bytes**.
  - Serialised the way Jinja2 3.1.6 `|tojson` does it: **1,257 bytes**. That is `json.dumps(sort_keys=True)` with default separators, `ensure_ascii`, and every `<`, `>`, `&`, `'` turned into a 6-byte `\uXXXX` escape ([jinja-utils], [jinja-defaults]).
  - Both fit the 3,000-byte budget. Long statuses, CJK text, many emoji and long CDN URLs erode it quickly.

**Builder rules.** Implement these as a Python validator with unit tests:
1. Root is `{"component": {"type": 17, …}}`. There are no other top-level keys and no nested Containers ([CE]).
2. Allowed types are only {1, 2, 9, 10, 11, 12, 14, 17}. Buttons: `style == 5`, keys ⊆ {`id`, `type`, `url`, `style`, `label`, `emoji`, `disabled`}, and a `label` or `emoji` must be present ([CE]). Label ≤ 80 chars and button URL ≤ 512 chars ([CREF]).
3. At most 40 components, counting the Container ([CE]). Nested children and Section accessories count too: a community test found that 1 Container + 13 Sections × (1 Text Display + 1 Thumbnail) = 40 renders ([pr8606-dhruv]). At most 10 Media Gallery items in total ([CE]). Sections have 1–3 Text Displays ([CREF]). Action Rows have at most 5 buttons ([CREF]).
4. Media URLs are `http(s)` and ≤ 2,048 chars, in an allowed format; only `{"url": …}` inside `media` ([CE], [pr8606-deploy]).
5. **Omit `id` entirely.** Invalid or duplicate IDs make the embed disappear with no Open Graph fallback ([pr8606-ids], [pr8606-gen]).
6. **Byte budget:**
   - Serialise with `json.dumps(obj, ensure_ascii=False, separators=(",", ":"))`.
   - Then escape only `</` → `<\/` and `<!--` → `\u003c!--`, which keeps user text from closing the `<script>` element.
   - Check `len(s.encode("utf-8")) <= 3000` on the exact bytes written into the page ([CE]).
   - Do **not** use Jinja's `|tojson` for this block. It inflates `<`, `>`, `&` and `'` to 6 bytes each, and non-ASCII text to `\uXXXX` ([jinja-utils]). Emit the pre-serialised string with `|safe` after your own escaping.
   - If over budget, degrade in this order: shorten or omit the custom status, drop alt text, drop the activity Section, drop app emoji. Finally omit the component embed and rely on Layer A.
7. **User-controlled text** (display names, statuses, activity strings) renders as Discord markdown ([CE], [REF]).
   - Escape markdown characters and `<`, which neutralises `<@…>` mentions, `<t:…>` and masked links. (Whether mentions inside component embeds ping is undocumented; see §6.)
   - Never put emoji inside masked-link text; it breaks the link ([i7673-c]).

**Crawler access and reliability:**
- Exempt requests whose UA contains `Discordbot` from bot challenges and from Statuscord's own rate limiter (`src/statuscord/security/ratelimit.py`). Optionally verify the source IP against [IPR-json] ([SUP-BOT], [i8736-c]).
- Return 2xx `text/html` quickly, with no more than 5 redirects ([LP], [CE]).
- Keep every referenced image fast and stable. The entire fetch, including every payload image, has 10 s ([CE]). Failed media fetches are cached by Discord for a while ([i8555-c1]). Don't artificially delay media responses ([i8555-c2]).
- Discord CDN media (avatars, emoji images) works as Thumbnail media since the 2026-10-22 fix ([i8681-c]).

**Freshness.** Discord caches previews for about 30 minutes ([LP]), and nothing documents re-unfurling of messages already posted.
- Treat every preview as a **snapshot**. Label it ("snapshot `<t:…:R>`").
- Offer a "copy share link" that appends a short version token (`?v=<bucket>`). A new query string is the documented cache-bust ([LP]). Note that this also fragments caching and increases crawler hits.

**Privacy.** The payload is publicly readable by anyone who fetches the page, not only Discord. Build it only from fields that the profile's visibility settings make public. For hidden or private profiles, emit only a generic Layer A card and no component embed.

### 5.3 Emoji strategy (component embed first, then bot messages)

1. **Tier 0: Unicode emoji.** Always safe. Status dots and generic icons render as Twemoji on desktop and Android and as Apple emoji on iOS ([REF]).
2. **Tier 1: Statuscord application emoji** (badges, platform icons).
   - Upload once via `POST /applications/{id}/emojis`. Limits: ≤ 2,000 per app, ≤ 256 KiB, 128×128 image, JPEG/PNG/GIF/WebP/AVIF ([EMO]). Names: alphanumeric and underscore, ≥ 2 chars ([SUP-EMO]), ≤ 32 per discord.py ([dpy-api]).
   - Keep a manifest of `badge_key → {id, name, animated}`.
   - Use `<:name:id>` / `<a:name:id>` in Text Display, and `{"id","name","animated"}` on link buttons ([CREF], [REF]).
   - **Component embeds:** this rendering is community-observed only ([fx-src], [dce-readme]). Put it behind a feature flag and verify it on desktop, web, iOS and Android. *Update 2026-12-16: the Statuscord owner verified that application-owned emojis render on link-preview buttons.*
   - **Bot messages:** officially supported, with no `USE_EXTERNAL_EMOJIS` needed ([EMO]).
3. **Tier 2: a user's own custom-status emoji** (an arbitrary guild emoji). Do not rely on `<:name:id>`; rendering of non-app guild emoji in component embeds is undocumented. Options:
   - (a) Show `:name:` as plain text.
   - (b) Show the emoji image as a Thumbnail (`https://cdn.discordapp.com/emojis/{id}.webp?size=128`; the CDN path and power-of-two `size` rule are in [REF]; working since [i8681-c]). Each Section has only one accessory slot ([CREF]).
   - (c) Bake the emoji into the Layer A PNG card.
4. **Webhooks:**
   - Use **app-owned** webhooks, created by the bot, if they will carry app emoji ([pr8705], community).
   - Non-app-owned webhooks need `?with_components=true` and can only send non-interactive components ([WH], [disc6990]).

### 5.4 Layer C: bot-posted Components V2 message builder (optional; for live cards)

Reuse the same Container builder. A component-embed root (`{"component": container}`) and a bot message (`{"flags": 32768, "components": [container, …]}`) share the same Container JSON ([CE], [CREF]).

Bot messages differ from component embeds:
- The text budget is 4,000 chars and there is no 3,000-byte JSON cap ([CREF]). An undocumented processed-size limit still exists ([i8554]).
- Components may sit outside the Container.
- Interactive buttons work, e.g. a "Refresh" button with `custom_id` ([CREF]).
- The bot can **edit** the message to keep presence current, bounded by the rate limits in [RL]. Component embeds cannot do this.

discord.py ≥ 2.6:
- Use `ui.LayoutView`, `ui.Container(*children, accent_colour=…)`, `ui.Section(*children, accessory=ui.Thumbnail(url))`, `ui.TextDisplay(content)`, `ui.Separator(visible=…, spacing=…)`, and `ui.ActionRow(ui.Button(style=discord.ButtonStyle.link, url=…, label=…))`. Send with `view=` ([dpy-ui]).
- discord.py's `MessageFlags.components_v2` "Does not allow sending any `content`, `embed`, `embeds`, `stickers`, or `poll`" ([dpy-api]). In tests, assert that the sent message has flag `32768`.
- Documentation discrepancies to watch:
  - discord.py documents Thumbnail `description` as "Up to 256 characters" ([dpy-ui]); Discord documents a 1,024 max ([CREF]).
  - discord.py's `create_application_emoji` says "Only JPG, PNG and GIF images are supported" ([dpy-api]); Discord accepts WebP and AVIF too ([EMO]).
  - Validate against the stricter value in each case.

For interactions:
- Respond directly with CV2.
- If you must defer, the deferred response can only carry `EPHEMERAL`. Set CV2 via Edit Original Interaction Response ([INT]).

### 5.5 Testing checklist

- Embed Debugger: https://discord.com/developers/embeds ([LP]). Also test in real clients: the debugger has open rendering and caching issues ([i8693]).
- Test a fresh `?v=` URL per iteration, because of the ~30-minute cache ([LP]).
- Test desktop, web, iOS and Android; mobile ships fixes later ([i8756-c]).
- Property tests: random Unicode (CJK, emoji, `</script>`, `<!--`) never yields more than 3,000 bytes, unescaped `</`, more than 40 components, or more than 10 gallery items.

---

## 6. Open questions requiring manual verification

1. **Emoji in component embeds** (undocumented):
   - Do Statuscord's **application emoji** reliably render in component-embed Text Display and button `emoji` for every viewer, across desktop, web, iOS and Android?
   - Do **guild emoji** from servers unrelated to the app (or to the sharer) render?
   - Is there any ownership validation, now or planned? Evidence so far is community-only ([fx-src], [dce-readme]).
2. Do user or role **mentions** (`<@id>`, `<@&id>`) in component-embed Text Display render, and do they **ping**? (Undocumented; escape them meanwhile.)
3. Do `<t:…:R>` timestamps render in component embeds on all clients? This is community-observed ([fx-src]).
4. Does Discord **ever re-unfurl** already-posted messages? Does it honour any HTTP cache headers? (Only the "~30 min" cache and query-string busting are documented, [LP].)
5. Exact behaviour above 3,000 bytes: the community observed an Open Graph fallback ([pr8606-dhruv]). Is it the same for linked JSON?
6. Does the **Embed Debugger** require a Developer Portal login, and does it bypass the cache? Staff say it does ([pr8606-dbg]); an open issue says it doesn't ([i8693]).
7. Do component embeds render the same in DMs, group DMs, threads and forwarded messages, and in push notifications? Related CV2 issue: [#8662](https://github.com/discord/discord-api-docs/issues/8662).
8. Which **link-button URL schemes** are accepted in component embeds? The community reports http, https and discord ([dce-readme]).
9. Webhook CV2 plus file uploads: the [WH] footnote says `files[n]` with `IS_COMPONENTS_V2` → 400. That conflicts with File components needing `attachment://` uploads. Test before using File via webhooks.
10. Application emoji **name max length** and **rate limits** are not in Discord's developer docs ([EMO]). Discord's GitHub issues also have an open report of intermittent "invalid emoji" errors for app emoji in components ([#7128](https://github.com/discord/discord-api-docs/issues/7128)).
11. Are there per-domain abuse protections (blocked domains, throttling) for component embeds? This was asked in [pr8606] and not answered.
12. Do application emoji render in Menu Action Items, as they do on link buttons? (Undocumented; not tested yet.)

---

## 7. Sources

Official docs, rendered (docs.discord.com; `discord.com/developers/docs/*` 301-redirects there):

[CE]: https://docs.discord.com/developers/link-previews/component-embeds
[LP]: https://docs.discord.com/developers/link-previews/overview
[CL]: https://docs.discord.com/developers/change-log
[MSG]: https://docs.discord.com/developers/resources/message
[CREF]: https://docs.discord.com/developers/components/reference
[cref-container]: https://docs.discord.com/developers/components/reference#container-container-structure
[cref-umi]: https://docs.discord.com/developers/components/reference#unfurled-media-item
[UMC]: https://docs.discord.com/developers/components/using-message-components
[WH]: https://docs.discord.com/developers/resources/webhook
[INT]: https://docs.discord.com/developers/interactions/receiving-and-responding
[EMO]: https://docs.discord.com/developers/resources/emoji
[REF]: https://docs.discord.com/developers/reference
[ref-fmt]: https://docs.discord.com/developers/reference#message-formatting
[PERM]: https://docs.discord.com/developers/topics/permissions
[RL]: https://docs.discord.com/developers/topics/rate-limits
[AIP]: https://docs.discord.com/developers/resources/application-identity-profile
[EDBG]: https://discord.com/developers/embeds

| Key | Source | URL |
|---|---|---|
| CE | Component Embeds | https://docs.discord.com/developers/link-previews/component-embeds |
| LP | Link Previews (overview) | https://docs.discord.com/developers/link-previews/overview |
| CL | Developer changelog: 2026-10-05 "Component Embeds and Link Preview Docs"; 2026-11-23 "Audio Link Previews"; 2026-12-04 "AVIF Image Output on the CDN"; 2025-04-22/29 Components V2; 2024-07-18 "Application Emoji" | https://docs.discord.com/developers/change-log |
| MSG | Message resource (flags, Create/Edit Message, Embed structure/types) | https://docs.discord.com/developers/resources/message |
| CREF | Component reference | https://docs.discord.com/developers/components/reference |
| UMC | Using Message Components | https://docs.discord.com/developers/components/using-message-components |
| WH | Webhook resource (Execute/Edit Webhook, `with_components`) | https://docs.discord.com/developers/resources/webhook |
| INT | Interactions: Receiving and Responding | https://docs.discord.com/developers/interactions/receiving-and-responding |
| EMO | Emoji resource (incl. Application Emoji endpoints) | https://docs.discord.com/developers/resources/emoji |
| REF | API Reference (Message Formatting, Image Formatting/CDN, Uploading Files) | https://docs.discord.com/developers/reference |
| PERM | Permissions (`EMBED_LINKS`, `USE_EXTERNAL_EMOJIS`) | https://docs.discord.com/developers/topics/permissions |
| RL | Rate Limits | https://docs.discord.com/developers/topics/rate-limits |
| AIP | Application Identity Profile (media unfurler note) | https://docs.discord.com/developers/resources/application-identity-profile |
| EDBG | Embed Debugger | https://discord.com/developers/embeds |

Official docs source (GitHub, pinned):

[repo-head]: https://github.com/discord/discord-api-docs/tree/b8ab462b1d445a80e7a6235f0ad1a783dc276d25/developers
[ce-src]: https://github.com/discord/discord-api-docs/blob/2d337dbb169a33be2a8990eec045e35997226037/developers/link-previews/component-embeds.mdx?plain=1
[ce-src-1223]: https://github.com/discord/discord-api-docs/blob/57079a0eac6428a7374f630f2b588c744b38e90f/developers/link-previews/component-embeds.mdx?plain=1
[lp-src]: https://github.com/discord/discord-api-docs/blob/288cc894e2488b0af25242bfd92fe6fa9c2e855d/developers/link-previews/overview.mdx?plain=1
[CL-src]: https://github.com/discord/discord-api-docs/blob/b8ab462b1d445a80e7a6235f0ad1a783dc276d25/developers/change-log.mdx?plain=1#L325-L342

| Key | Source | URL |
|---|---|---|
| repo-head | discord-api-docs `developers/` at `b8ab462b` (2026-12-15) | https://github.com/discord/discord-api-docs/tree/b8ab462b1d445a80e7a6235f0ad1a783dc276d25/developers |
| ce-src | `component-embeds.mdx` at `2d337dbb` | https://github.com/discord/discord-api-docs/blob/2d337dbb169a33be2a8990eec045e35997226037/developers/link-previews/component-embeds.mdx?plain=1 |
| lp-src | `overview.mdx` at `288cc894` | https://github.com/discord/discord-api-docs/blob/288cc894e2488b0af25242bfd92fe6fa9c2e855d/developers/link-previews/overview.mdx?plain=1 |
| CL-src | Changelog source, Component Embeds entry (lines 325–342) | https://github.com/discord/discord-api-docs/blob/b8ab462b1d445a80e7a6235f0ad1a783dc276d25/developers/change-log.mdx?plain=1#L325-L342 |

Discord Support Center:

[SUP-BOT]: https://support.discord.com/hc/en-us/articles/42500550752919-About-Discord-Link-Previews-and-the-Discordbot
[SUP-EMO]: https://support.discord.com/hc/en-us/articles/360036479811-How-to-Add-Custom-Emojis-on-Discord
[SUP-AE]: https://support.discord.com/hc/en-us/articles/206342858--How-do-I-disable-auto-embed
[IPR-json]: https://cdn.discordapp.com/ipranges/discord.json
[IPR-txt]: https://cdn.discordapp.com/ipranges/discord.txt

| Key | Source | URL |
|---|---|---|
| SUP-BOT | About Discord Link Previews and the Discordbot (updated 2026-12-15) | https://support.discord.com/hc/en-us/articles/42500550752919-About-Discord-Link-Previews-and-the-Discordbot |
| SUP-EMO | How to Add Custom Emojis on Discord (edited 2026-10-30) | https://support.discord.com/hc/en-us/articles/360036479811-How-to-Add-Custom-Emojis-on-Discord |
| SUP-AE | How do I disable auto-embed? | https://support.discord.com/hc/en-us/articles/206342858--How-do-I-disable-auto-embed |
| IPR-json / IPR-txt | Official Discord egress IP ranges (linked from SUP-BOT) | https://cdn.discordapp.com/ipranges/discord.json and https://cdn.discordapp.com/ipranges/discord.txt |

GitHub: discord-api-docs PR, issues and discussions:

[pr8606]: https://github.com/discord/discord-api-docs/pull/8606
[pr8606-deploy]: https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5964654354
[pr8606-40]: https://github.com/discord/discord-api-docs/pull/8606#discussion_r4170343818
[pr8606-gen]: https://github.com/discord/discord-api-docs/pull/8606#discussion_r4170616163
[pr8606-ids]: https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5884244993
[pr8606-dhruv]: https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5771183498
[pr8606-dbg]: https://github.com/discord/discord-api-docs/pull/8606#discussion_r4200508705
[pr8606-codec]: https://github.com/discord/discord-api-docs/pull/8606#discussion_r4158677698
[i8632-c]: https://github.com/discord/discord-api-docs/issues/8632#issuecomment-5920003040
[i8633-c]: https://github.com/discord/discord-api-docs/issues/8633#issuecomment-5964598142
[i8681-c]: https://github.com/discord/discord-api-docs/issues/8681#issuecomment-6351613152
[i8693]: https://github.com/discord/discord-api-docs/issues/8693
[i8736-c]: https://github.com/discord/discord-api-docs/issues/8736#issuecomment-7109127350
[i8756-c]: https://github.com/discord/discord-api-docs/issues/8756#issuecomment-7388290782
[pr8799]: https://github.com/discord/discord-api-docs/pull/8799
[i8800]: https://github.com/discord/discord-api-docs/issues/8800
[i8800-c]: https://github.com/discord/discord-api-docs/issues/8800#issuecomment-7973408703
[i8555]: https://github.com/discord/discord-api-docs/issues/8555
[i8555-c1]: https://github.com/discord/discord-api-docs/issues/8555#issuecomment-5358320260
[i8555-c2]: https://github.com/discord/discord-api-docs/issues/8555#issuecomment-5589313944
[i8554]: https://github.com/discord/discord-api-docs/issues/8554
[i8655-c]: https://github.com/discord/discord-api-docs/issues/8655#issuecomment-6047445914
[i7673-c]: https://github.com/discord/discord-api-docs/issues/7673#issuecomment-3059027536
[i8072-c2]: https://github.com/discord/discord-api-docs/issues/8072#issuecomment-3794290233
[pr8705]: https://github.com/discord/discord-api-docs/pull/8705
[disc6990]: https://github.com/discord/discord-api-docs/discussions/6990

| Key | What it supports | URL |
|---|---|---|
| pr8606 | Docs PR "Document link previews" (merged 2026-10-06) | https://github.com/discord/discord-api-docs/pull/8606 |
| pr8606-deploy | [Staff] 2026-10-03 list of deployed component-embed changes | https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5964654354 |
| pr8606-40 | [Staff] >40 components → Open Graph fallback; invalid ids → no fallback | https://github.com/discord/discord-api-docs/pull/8606#discussion_r4170343818 |
| pr8606-gen | [Staff] general component-validation failures → no embed "for now" | https://github.com/discord/discord-api-docs/pull/8606#discussion_r4170616163 |
| pr8606-ids | [Staff] "Invalid ids will still break unfurling… You are free to not send the id field." | https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5884244993 |
| pr8606-dhruv | [Community] limit tests (10 gallery items total, 3,000 bytes inline, escapes, 40 components) | https://github.com/discord/discord-api-docs/pull/8606#issuecomment-5771183498 |
| pr8606-dbg | [Staff] "The embed debugger bypasses the cache" | https://github.com/discord/discord-api-docs/pull/8606#discussion_r4200508705 |
| pr8606-codec | [Staff] video codec guidance | https://github.com/discord/discord-api-docs/pull/8606#discussion_r4158677698 |
| i8632-c | [Staff] gallery sensitive-flag fix; "this feature is not officially released" (2026-09-30) | https://github.com/discord/discord-api-docs/issues/8632#issuecomment-5920003040 |
| i8633-c | [Staff] `content_scan_metadata` injection fixed | https://github.com/discord/discord-api-docs/issues/8633#issuecomment-5964598142 |
| i8681-c | [Staff] fix for component-embed media on cdn.discordapp.com (2026-10-22) | https://github.com/discord/discord-api-docs/issues/8681#issuecomment-6351613152 |
| i8693 | Embed Debugger heading/alt-text/caching issue (open) | https://github.com/discord/discord-api-docs/issues/8693 |
| i8736-c | [Staff] bot-verification page breaks unfurls; allow Discordbot | https://github.com/discord/discord-api-docs/issues/8736#issuecomment-7109127350 |
| i8756-c | [Staff] animated WebP `og:image` fix; mobile later | https://github.com/discord/discord-api-docs/issues/8756#issuecomment-7388290782 |
| i8555, i8555-c1, i8555-c2 | Intermittent missing images (open); [Staff] failure caching; don't delay media-proxy responses | https://github.com/discord/discord-api-docs/issues/8555 · https://github.com/discord/discord-api-docs/issues/8555#issuecomment-5358320260 · https://github.com/discord/discord-api-docs/issues/8555#issuecomment-5589313944 |
| i8554 | Undocumented processed-size limit (413) for CV2/embeds (open) | https://github.com/discord/discord-api-docs/issues/8554 |
| i8655-c | [Staff] "App emojis in text displays render fine" | https://github.com/discord/discord-api-docs/issues/8655#issuecomment-6047445914 |
| i7673-c | [Staff] emoji in masked links intentionally unsupported | https://github.com/discord/discord-api-docs/issues/7673#issuecomment-3059027536 |
| i8072-c2 | [Staff] mobile clients receive fixes 1–2 weeks later | https://github.com/discord/discord-api-docs/issues/8072#issuecomment-3794290233 |
| pr8705 | [Community, open PR] "Only webhooks owned by the same app can use these emojis." | https://github.com/discord/discord-api-docs/pull/8705 |
| disc6990 | [Staff] link buttons via non-app-owned webhooks with `?with_components=true` | https://github.com/discord/discord-api-docs/discussions/6990 |

Community and library sources:

[fx-src]: https://github.com/FxEmbed/FxEmbed/blob/30aca9d8286896c481c4c189def07ea8c76bb8a6/src/embed/components.ts#L313-L342
[fx-pr]: https://github.com/FxEmbed/FxEmbed/pull/2526
[dce-readme]: https://github.com/seedcord/seedcord/blob/59dd26aa7f9d11a59140715d3377a07f12ae1a5f/packages/discord-component-embed/README.md
[dce-changelog]: https://github.com/seedcord/seedcord/blob/main/packages/discord-component-embed/CHANGELOG.md
[dapi-types]: https://github.com/discordjs/discord-api-types/blob/9ba41915e1498c2a9cce98587ed522cb519927bc/payloads/v10/message.ts
[dpy10528]: https://github.com/Rapptz/discord.py/pull/10528
[dpy-ui]: https://discordpy.readthedocs.io/en/latest/interactions/api.html
[dpy-api]: https://discordpy.readthedocs.io/en/latest/api.html
[jinja-utils]: https://github.com/pallets/jinja/blob/3.1.6/src/jinja2/utils.py
[jinja-defaults]: https://github.com/pallets/jinja/blob/3.1.6/src/jinja2/defaults.py

| Key | What it supports | URL |
|---|---|---|
| fx-src | [Community] FxEmbed component builder: `<:Name:id>` emoji and `<t:…>` in component embeds | https://github.com/FxEmbed/FxEmbed/blob/30aca9d8286896c481c4c189def07ea8c76bb8a6/src/embed/components.ts#L313-L342 |
| fx-pr | [Community] FxEmbed PR #2526 (component embeds; experiment initially off due to a Discord media bug) | https://github.com/FxEmbed/FxEmbed/pull/2526 |
| dce-readme | [Community] discord-component-embed README (custom emoji, validation rules) | https://github.com/seedcord/seedcord/blob/59dd26aa7f9d11a59140715d3377a07f12ae1a5f/packages/discord-component-embed/README.md |
| dce-changelog | [Community] escaping only `</` and `<!--` to save bytes | https://github.com/seedcord/seedcord/blob/main/packages/discord-component-embed/CHANGELOG.md |
| dapi-types | discord-api-types `EmbedType.Components = 'components'` | https://github.com/discordjs/discord-api-types/blob/9ba41915e1498c2a9cce98587ed522cb519927bc/payloads/v10/message.ts |
| dpy10528 | discord.py PR "Add support for components in embeds" (open) | https://github.com/Rapptz/discord.py/pull/10528 |
| dpy-ui | discord.py UI docs (LayoutView, Container, Section, Thumbnail, ActionRow, Separator, Button) | https://discordpy.readthedocs.io/en/latest/interactions/api.html |
| dpy-api | discord.py API docs (application emoji methods, `MessageFlags.components_v2`) | https://discordpy.readthedocs.io/en/latest/api.html |
| jinja-utils | Jinja2 3.1.6 `htmlsafe_json_dumps` (the `tojson` filter) escapes `<`, `>`, `&`, `'` | https://github.com/pallets/jinja/blob/3.1.6/src/jinja2/utils.py |
| jinja-defaults | Jinja2 3.1.6 default `json.dumps_kwargs = {"sort_keys": True}` | https://github.com/pallets/jinja/blob/3.1.6/src/jinja2/defaults.py |

Searched but not cited as evidence: [Community] Thomas Bnt, "Integrating SEO Components into Discord", https://dev.to/thomasbnt/integrating-seo-components-into-discord-2d8g. It repeats the docs and adds nothing on emoji.
