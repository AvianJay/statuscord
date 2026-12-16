# Profile extensions: data and verification

## What is known

* [Discord User](https://docs.discord.com/developers/resources/user) and the existing
  [Gateway model](research/discord-presence-and-profile.md) remain the sources for public identity,
  current presence, activities, art and public flags. **Statuscord does not request extra OAuth scopes.**
* Discord's [Badge Directory](https://support.discord.com/hc/en-us/articles/44393096706583) separates
  displayed slots from the rest of a collection. Discord documents [badge categories](https://support.discord.com/hc/en-us/articles/44369363856663)
  including gaming, quests and tiered achievements. This is not a documented bot badge-inventory API.
* The [existing client research](research/discord-presence-and-profile.md)
  identifies the profile and badge routes. Current [store types](https://github.com/Vendicated/Vencord/blob/main/packages/discord-types/src/stores/UserProfileStore.d.ts)
  distinguish cached camelCase fields such as `premiumGuildSince` and `profileEffectId` from HTTP-style
  fields. [Named stores](https://github.com/Vendicated/Vencord/blob/main/src/webpack/common/stores.ts)
  and [REST utility](https://github.com/Vendicated/Vencord/blob/main/src/webpack/common/utils.ts)
  are community implementation references, not Discord guarantees.

## Export boundary

`web/src/lib/dashboard/self-export.js.txt` runs only when the user chooses, on the exact Discord Web
origin. The dashboard binds the snippet to its OAuth account ID. If already exposed, named
`UserStore.getCurrentUser()` and `UserProfileStore.getUserProfile(selfId)` provide current identity and
cached data. The existing client helper can make two fixed GETs: `/users/{selfId}/profile` and
`/users/@me/badges`. The snippet rechecks identity around calls. It does not unwrap authentication,
enumerate private modules, read browser storage or install hooks. No other account can be selected.
Without those interfaces the fallback reads supported text and identified badge icons only from the
matching open profile card. It stops rather than guessing when the account cannot be matched.

The decoder projects only selected scalar fields into fresh objects. It merges available `badges`
by ID with a supported directory array or `user_badges`/`badges`/`items` envelope. Explicitly unearned
records are ignored. These extensions, tier/rarity keys, store coverage and CSS selectors are
**experimental**, tested against synthetic inputs, not a captured signed-in user's response. Missing
dates, progression, rarity, unknown forms or incomplete coverage are not inferred. Connection export
requires visibility 1 and no revocation; only service type, public label and public account ID are retained (the ID lets Steam, YouTube, Spotify and Roblox connections link to their public profile). Link export
excludes credentials, query and fragment. No raw profile, contact ID, private metadata, activity, login
field, raw API error or session object belongs in the file. Tests exercise credential canaries and
account switching. As with any visible free text, check the export yourself for sensitive information:
no pattern detector can recognize arbitrary text you've posted in a bio.

## Storage and precedence

Startup's existing `Database.create_all` adds only `profile_extras` with a cascading user FK and two
independent JSON columns. No alteration or backfill of existing users. A pre-upgrade backup is prudent.
An absent row uses the default layout and no imported data. Older clients writing regular profile or card
settings leave both columns intact. User export includes the columns; import deletion keeps the layout;
account deletion removes both. This is not a history of presence.

`ProfileService.build` merges the validated claim inside the existing model. Discord owns identity,
public flags and live state. Verified badge names, icon and verification status survive collisions:
the extra details live under `reported`, which is **always user-provided**, even on a verified badge.
Unknown cosmetic types retain only type, ID, SKU and asset identifiers, not remote image URLs, scripts,
animation data or shader code. Full web cards can show additional metadata; compact SVG/PNG omit
unsupported interactions. The same privacy-filtered `UserSnapshot` feeds all native outputs. Layout is
excluded from public JSON; the Lanyard-compatible endpoint is not expanded into a raw profile dump.
See [wire examples and limits](api.md#profile-import-and-link-layout) and [manual checks](manual-verification.md).
