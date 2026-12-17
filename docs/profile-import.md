# Profile import and self-export

## Running the exporter

In the dashboard select **Copy self-export script**. Use the matching signed-in account on
`https://discord.com`, open your profile and Badge Directory, then run the reviewed script in the
browser console. Open badge customization and profile appearance first, then return to your
own popout and wait for the frame and effect to load. No client modification is required.
The script is bound to the dashboard account ID.

The output is JSON, not code. The script prints it locally, tries the DevTools clipboard helper and
then the Clipboard API. If neither succeeds it also attempts a JSON download. The resolved result
has `json`, `copied` and a `download()` method, including when the browser blocks the download.
Paste only the JSON in the dashboard, review it and choose what to save. No result is sent to
Statuscord by the script.

Two opt-ins at the top of the script are off by default:

* `includeCatalog`: also read `/users/@me/badges` and include catalog metadata (not files).
  `downloadCatalog()` saves the projected reference records separately. When the embedded directory
  would push the profile past the 96 KiB import limit, only the local catalog download includes it.
  The standalone catalog is not a profile import. Without this option the script uses only available
  cached directory entries to enrich the account's own badges.
* `inspectAssets`: read up to 32 profile assets from `cdn.discordapp.com` without credentials,
  redirects or referrer. This excludes undisplayed badges and catalog entries. For successful bounded
  downloads, record actual size, MIME type, SHA-256 and, for decodable images, pixel dimensions.
  Missing assets or unavailable measurements do not invalidate the remaining profile.

## Client interfaces checked

Examined the public [Discord Web bundle](https://discord.com/assets/web.706b2e7e47d2d23d.js),
web build `695694`. `web/src/lib/dashboard/self-export.js.txt` locates loaded stores by their
`displayName` in the web client's chunk runtime. It does not load additional modules, install
listeners, access browser storage, read headers or extract authentication data. Existing named
client helpers are a fallback. If neither interface is available the limited DOM path requires the
matching account avatar in both the account panel and the open profile.

* `UserStore.getCurrentUser()` must match before and after reads. The only ordinary client GET is
  `/users/{selfId}/profile`. Its `user`, `user_profile`, `badges`, `connected_accounts`,
  `premium_since` and `premium_guild_since` differ from `UserProfileStore.getUserProfile(selfId)`'s
  camelCase fields. The exporter projects individual fields; no response object, diagnostic, guild list,
  contact information, private account metadata or auth material is serialized. Connected accounts
  are taken from the public profile response, excluding revoked and explicitly hidden records.
  Cache-only connections require explicit public visibility. Service-specific public links mirror
  `discord/connections.py` and are revalidated by the server.
* `user.collectibles` includes keyed entries such as nameplates. `user_profile.collectibles` is
  also used as an array of equipped records with `sku_id`, `type` and optional `expires_at`.
  Observed types 0, 1, 2 and 3 identify avatar decorations, profile effects, nameplates and frames.
  `CollectiblesCategoryStore.getProduct(skuId)` and the matching `CollectiblesPurchaseStore`
  item's metadata can resolve known equipped SKUs; neither store is used to enumerate an inventory.
  Effect `effects` contain per-layer `src`, timing, dimensions and position; `still` holds
  a static or reduced-motion image when available. `profile_frame.layers` preserves
  anchor, front/back order and responsive flag for staples, rails and borders.
  If product details are unavailable, the matching owner popout can supply visible frame
  geometry and images and a snapshot of active effect layers, not the full playback timeline.
  No CSS or script is copied. Selecting the effect or frame includes its layers without
  requiring the private `assets` inventory or either opt-in. Re-export old ID-only imports.
* The web client reads the badge-directory response's `badges` array into
  `BadgeDirectoryStore.getBadges(selfId)`. A directory row's numeric `badge_id` is not necessarily
  its displayed profile `id`. The exporter matches the known families, keeps the actual displayed ID
  and icon, and records `directory_id`. `owned`, `current_tier`, `next_tier`, `obtained_at`,
  `tier_obtained_at`, `progress[]`, `tiers[].requirements[]` and `milestone_text` are separate
  from display order. The exported `badges` contains displayed and explicitly earned entries;
  `badge_directory` records both ID lists. A complete matching, owned directory provides the
  customization order; otherwise the profile order is kept. The review step lets the owner
  reorder and omit displayed badges. Selecting badges carries the display order without
  requiring the private earned list or catalog. Only the optional `catalog` contains unearned entries.
  No threshold, artwork reference, catalog SKU or next milestone grants ownership.
* [Discord's user resource](https://docs.discord.com/developers/resources/user) and
  [image formats](https://docs.discord.com/developers/reference#image-formatting) cover identity,
  avatars, banners, primary guilds and avatar decorations. The current client constructs
  `badge-icons/{hash}.png` and `media/v1/collectibles-shop/{skuId}/{static|animated|video}`
  URLs. Frame layers can have an intervening asset ID. The documented example nameplate path
  `assets/collectibles/nameplates/nameplates/twilight/` returned PNGs for `static.png` and `img.png`
  and WebM for `asset.webm` in anonymous CDN checks. Variant references do not imply the files
  have been fetched. See also [CDN checks](research/discord-presence-and-profile.md).

The script tests use synthetic accounts and response objects. Public bundle observations are not
an end-to-end signed-in test. Missing stores, rollout-specific fields, DOM selectors and asset
variants should be rechecked in Discord Web after client updates.

## Import boundary

Version 2 groups identity and appearance, equipped assets, badges and connections. Version 1 remains
accepted. The dashboard and server reject unknown fields, mismatched user IDs and sensitive-looking
text. Review your own free text before sharing. Imported claims stay user-provided; Discord remains
the source for verified identity and public flags. A reported detail on an official badge is still a
claim. `profile_extras` stores the selected import and embed layout independently. Deleting an import
preserves the layout; deleting the account removes both. See the [API](api.md#profile-import-and-link-layout)
and [manual checks](manual-verification.md).
