"""``statuscord assets emoji`` — list / sync / restore / import Application Emojis.

Safety rules (intentional, see docs/assets-cli.md):

* ``sync`` is a dry run unless ``--apply`` is given.
* Only ``GET`` (list) and ``POST`` (create) are ever sent to Discord. There is no code path that
  deletes or modifies an existing emoji; conflicts are reported for the owner to resolve by hand.
* An emoji is uploaded only if no application emoji with that name exists (never duplicates).
* Uploads are sequential; ``DiscordRest`` retries 429 responses. On the first failure the sync stops
  and everything that succeeded so far is already saved in the registry.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import httpx

from ..assets.emoji import (
    EmojiEntry,
    EmojiRegistry,
    EmojiRegistryError,
    EmojiSpec,
    badge_emoji_name,
    canonical_emoji_names,
    canonical_emoji_specs,
    is_recognized_emoji_name,
    is_snowflake,
    is_valid_emoji_name,
    known_emoji_names,
)
from ..config import Settings
from ..discord.rest import DiscordHTTPError, DiscordRest
from ..security.fetch import FetchError, SafeImageFetcher
from .common import (
    CliError,
    check_registry_application,
    discord_credentials,
    ensure_writable_registry,
    err,
    human_bytes,
    load_registry_strict,
    make_rest,
    out,
    registry_path,
)
from .raster import (
    EMOJI_SIZE,
    MAX_EMOJI_BYTES,
    RenderedEmoji,
    png_data_uri,
    png_dimensions,
    rasterize,
    render_emoji_png,
)


@dataclass(frozen=True, slots=True)
class AppEmoji:
    id: str
    name: str
    animated: bool = False


def parse_app_emojis(items: list[dict[str, Any]]) -> list[AppEmoji]:
    result: list[AppEmoji] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        emoji_id, name = item.get("id"), item.get("name")
        if is_snowflake(emoji_id) and isinstance(name, str):
            result.append(AppEmoji(id=str(emoji_id), name=name, animated=bool(item.get("animated", False))))
    return result


async def fetch_app_emojis(rest: DiscordRest) -> list[AppEmoji]:
    items = await rest.list_application_emojis()
    parsed = parse_app_emojis(items)
    if len(parsed) != len(items):
        raise CliError("incomplete application emoji inventory")
    return parsed


def _index(app_emojis: list[AppEmoji]) -> tuple[dict[str, list[AppEmoji]], dict[str, AppEmoji]]:
    by_name: dict[str, list[AppEmoji]] = {}
    for emoji in app_emojis:
        by_name.setdefault(emoji.name, []).append(emoji)
    return by_name, {e.id: e for e in app_emojis}


def _api_error(exc: Exception) -> CliError:
    if isinstance(exc, DiscordHTTPError):
        hint = " (check the bot token)" if exc.status == 401 else ""
        return CliError(f"Discord API error: {exc}{hint}")
    return CliError(f"cannot reach the Discord API: {exc.__class__.__name__}: {exc}")


# =========================================================================== list
State = Literal["ok", "unregistered", "id-mismatch", "renamed", "external", "stale", "missing"]


@dataclass(slots=True)
class CompareRow:
    name: str
    state: State
    app_id: str | None = None
    registry_id: str | None = None
    note: str = ""


@dataclass(slots=True)
class Comparison:
    rows: list[CompareRow]
    unknown_app: list[AppEmoji]
    unknown_registry: list[EmojiEntry]

    def counts(self) -> Counter[str]:
        return Counter(row.state for row in self.rows)


def _missing_brand_note(name: str) -> str:
    from ..assets.brands import DISCORD_EMOJI_NAME, default_manifest

    if name == DISCORD_EMOJI_NAME:
        return "upload Discord's logo by hand, then run restore --apply"
    brand = next((b for b in default_manifest().brands if b.emoji_name == name), None)
    if brand is not None and not brand.available:
        return "no licensed source; upload by hand, then run restore --apply"
    return "run `assets brands fetch`, then sync --brands"


def compare(app_emojis: list[AppEmoji], registry: EmojiRegistry, expected: list[str]) -> Comparison:
    """Compare application emojis, registry entries and the canonical expected set."""
    by_name, by_id = _index(app_emojis)
    rows: list[CompareRow] = []
    for name in expected:
        on_app = by_name.get(name, [])
        app = on_app[0] if on_app else None
        entry = registry.get(name)
        row = CompareRow(
            name=name,
            state="missing",
            app_id=app.id if app else None,
            registry_id=entry.id if entry else None,
        )
        if app is not None:
            if entry is None:
                row.state, row.note = "unregistered", "not in the registry (run restore --apply)"
            elif entry.id == app.id:
                row.state = "ok"
            else:
                row.state, row.note = "id-mismatch", f"registry ({entry.source}) has a different id"
            if len(on_app) > 1:
                shared = f"{len(on_app)} application emojis share this name"
                row.note = f"{row.note}; {shared}" if row.note else shared
        elif entry is not None:
            if entry.id in by_id:
                row.state = "renamed"
                row.note = f"registry id is the application emoji named {by_id[entry.id].name!r}"
            elif entry.source == "manual":
                row.state, row.note = "external", "manual id is not an application emoji (guild emoji?)"
            else:
                row.state, row.note = "stale", "registry id no longer exists on the application"
        elif name.startswith("brand_"):
            row.note = _missing_brand_note(name)
        rows.append(row)

    expected_set = set(expected)
    registry_ids = {e.id for e in registry.entries()}
    unknown_app = [e for e in app_emojis if e.name not in expected_set and e.id not in registry_ids]
    unknown_registry = [e for e in registry.entries() if e.name not in expected_set]
    return Comparison(rows=rows, unknown_app=unknown_app, unknown_registry=unknown_registry)


def cmd_list(
    args: argparse.Namespace, settings: Settings, transport: httpx.AsyncBaseTransport | None = None, **_: Any
) -> int:
    path = registry_path(settings, args.registry)
    registry = EmojiRegistry.load(path)
    rest = make_rest(settings, transport)

    async def run() -> list[AppEmoji]:
        try:
            return await fetch_app_emojis(rest)
        finally:
            await rest.close()

    try:
        app_emojis = asyncio.run(run())
    except (DiscordHTTPError, httpx.HTTPError) as exc:
        raise _api_error(exc) from exc

    app_id = rest.application_id
    if registry.application_id and registry.application_id != app_id:
        err(f"warning: registry {path} belongs to application {registry.application_id}, not {app_id}")
    badges = sorted(
        n
        for n in set(registry.names()).union(e.name for e in app_emojis)
        if n.startswith("badge_") and is_valid_emoji_name(n)
    )
    result = compare(app_emojis, registry, [*known_emoji_names(), *badges])

    out(
        f"Application {app_id}: {len(app_emojis)} emoji(s) on Discord; "
        f"registry {path}: {len(registry)} entr{'y' if len(registry) == 1 else 'ies'}; "
        f"{len(result.rows)} expected"
    )
    out("")
    out(f"{'NAME':<20} {'STATE':<13} {'APP ID':<21} {'REGISTRY ID':<21} NOTE")
    for row in result.rows:
        out(
            f"{row.name:<20} {row.state:<13} {row.app_id or '-':<21} {row.registry_id or '-':<21} "
            f"{row.note}".rstrip()
        )
    if result.unknown_app:
        out("")
        out("Unknown application emojis (not in the canonical set; left untouched):")
        for emoji in result.unknown_app:
            out(f"  {emoji.name:<32} {emoji.id}{'  (animated)' if emoji.animated else ''}")
    if result.unknown_registry:
        out("")
        out("Registry entries outside the canonical set:")
        for entry in result.unknown_registry:
            out(f"  {entry.name:<32} {entry.id}  ({entry.source})")
    counts = result.counts()
    out("")
    states = ("ok", "missing", "unregistered", "id-mismatch", "renamed", "external", "stale")
    summary = ", ".join(f"{counts[s]} {s}" for s in states if counts[s])
    out(f"Summary: {summary}; {len(result.unknown_app)} unknown on Discord")
    return 0


# =========================================================================== sync
Action = Literal["ok", "record", "update", "keep", "upload"]


@dataclass(slots=True)
class PlanItem:
    name: str
    action: Action
    rendered: RenderedEmoji
    app: AppEmoji | None = None
    entry: EmojiEntry | None = None
    notes: list[str] = field(default_factory=list)


def _adopt(name: str, on_app: list[AppEmoji], entry: EmojiEntry | None) -> tuple[Action, list[str]]:
    """Registry action for a name that already exists on the application (never an upload)."""
    app = on_app[0]
    notes: list[str] = []
    if len(on_app) > 1:
        notes.append(f"{len(on_app)} application emojis are named {name!r}; using id {app.id}")
    action: Action
    if entry is None:
        action = "record"
    elif entry.id == app.id:
        action = "ok"
    elif entry.source == "manual":
        action = "keep"
        notes.append(
            f"manual registry id {entry.id} differs from the application emoji {app.id}; "
            "keeping the manual id (re-import to change it)"
        )
    else:
        action = "update"
        notes.append(f"registry id {entry.id} is outdated; the application emoji {app.id} wins")
    if app.animated:
        notes.append("existing emoji is animated (expected a static image); left untouched")
    return action, notes


def plan_sync(
    rendered: list[RenderedEmoji], app_emojis: list[AppEmoji], registry: EmojiRegistry
) -> list[PlanItem]:
    """Decide per emoji what to do. Pure function: no I/O."""
    by_name, by_id = _index(app_emojis)
    plan: list[PlanItem] = []
    for item in rendered:
        name = item.spec.name
        on_app = by_name.get(name, [])
        app = on_app[0] if on_app else None
        entry = registry.get(name)
        p = PlanItem(name=name, action="upload", rendered=item, app=app, entry=entry)
        if app is not None:
            # Already on Discord: never upload again, only record its id.
            p.action, p.notes = _adopt(name, on_app, entry)
            if p.action == "ok" and entry and entry.sha256 and entry.sha256 != item.sha256:
                p.notes.append(
                    "uploaded artwork differs from the current render; the Discord emoji "
                    "was left untouched (delete it in the Developer Portal and re-run "
                    "sync to replace it)"
                )
            if entry is None or entry.id != app.id:
                p.notes.append("existing emoji was not uploaded by this sync; its content is not verified")
        elif entry is not None and entry.id in by_id:
            p.action = "keep"
            p.notes.append(f"registry id belongs to the application emoji named {by_id[entry.id].name!r}")
        elif entry is not None and entry.source == "manual":
            p.action = "keep"
            p.notes.append("manual entry (id is not an application emoji); not uploading")
        elif entry is not None:
            p.notes.append(
                f"registry id {entry.id} no longer exists on the application; uploading a new emoji"
            )
        plan.append(p)
    return plan


def _describe(p: PlanItem) -> str:
    if p.action == "upload":
        size = len(p.rendered.png)
        return f"PNG {EMOJI_SIZE}x{EMOJI_SIZE}, {human_bytes(size)}, sha256 {p.rendered.sha256[:12]}"
    if p.action == "record" and p.app:
        return f"already on Discord as {p.app.id}; will be recorded in the registry"
    if p.action == "update" and p.app and p.entry:
        return f"registry {p.entry.id} -> {p.app.id}"
    if p.entry:
        return f"id {p.entry.id} ({p.entry.source})"
    return ""


def _parse_names(value: str | None) -> list[str]:
    expected = canonical_emoji_names()
    if not value:
        return expected
    names = [n.strip() for n in value.split(",") if n.strip()]
    unknown = [n for n in names if n not in expected]
    if unknown:
        raise CliError(f"unknown emoji name(s): {', '.join(unknown)}. Valid names: {', '.join(expected)}")
    return [n for n in expected if n in names]


def badge_url(icon: str) -> str:
    """Construct a fixed CDN path. Never accept an imported URL or an arbitrary content asset."""
    if re.fullmatch(r"(?:a_)?[0-9a-f]{32}", icon):
        return f"https://cdn.discordapp.com/badge-icons/{icon}.png"
    from ..assets.badges import BadgeCatalog

    if re.fullmatch(r"[0-9a-f]{64}", icon) and any(
        d.icon_hash == icon for d in BadgeCatalog.default().declarable.values()
    ):
        return f"https://cdn.discordapp.com/assets/content/{icon}.png"
    raise CliError("expected a Discord badge icon hash or known tier artwork hash")


async def render_badge(fetcher: SafeImageFetcher, icon: str) -> RenderedEmoji:
    return await render_icon(fetcher, badge_emoji_name("", icon), badge_url(icon))


async def render_icon(fetcher: SafeImageFetcher, name: str, cdn_url: str) -> RenderedEmoji:
    """Rasterize a badge or guild tag from a locally constructed Discord CDN path."""
    image = await fetcher.fetch(cdn_url)
    width, height = png_dimensions(image.content)
    if not (0 < width <= 1024 and 0 < height <= 1024):
        raise ValueError("invalid badge dimensions")
    # Only a validated PNG data URI is embedded, never user-supplied markup or a remote href.
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="128" height="128"><image width="128" height="128" xlink:href="{image.data_uri()}"/></svg>'
    )
    png = rasterize(svg, EMOJI_SIZE)
    if png_dimensions(png) != (EMOJI_SIZE, EMOJI_SIZE) or len(png) >= MAX_EMOJI_BYTES:
        raise ValueError("invalid badge PNG")
    return RenderedEmoji(EmojiSpec(name, "badge", ""), png)


def cmd_sync(
    args: argparse.Namespace, settings: Settings, transport: httpx.AsyncBaseTransport | None = None, **_: Any
) -> int:
    brands = getattr(args, "brands", False)
    hashes = list(dict.fromkeys(h.lower() for h in args.badge_hash or []))
    for icon in hashes:
        badge_url(icon)
    if hashes and (args.badge or args.names or brands):
        raise CliError("use --badge-hash separately")
    if brands and (args.names or args.badge):
        raise CliError("use --brands separately from --names and --badge")
    names = [] if args.badge or brands or hashes else _parse_names(args.names)
    if args.badge and not args.confirm_rights:
        raise CliError("badge artwork must be yours or licensed for redistribution: use --confirm-rights")
    if args.badge and args.names:
        raise CliError("use --badge separately from --names")
    _, app_id = discord_credentials(settings)
    path = registry_path(settings, args.registry)
    registry = load_registry_strict(path)
    check_registry_application(registry, app_id)
    if args.apply:
        ensure_writable_registry(registry)

    # Render first (offline): fails early if resvg is missing or an image would be rejected.
    specs = {spec.name: spec for spec in canonical_emoji_specs()}
    rendered = [render_emoji_png(specs[name]) for name in names]
    if brands:
        from .brands_cmd import brand_specs_or_fail

        rendered = [render_emoji_png(spec) for spec in brand_specs_or_fail(settings, args.brand_dir)]
    for arg in args.badge or []:
        ident, _, file_path = arg.partition("=")
        if not ident or not file_path or not Path(file_path).is_file():
            raise CliError("--badge expects ID=local.png")
        name = _badge_key(ident)
        if any(item.spec.name == name for item in rendered):
            raise CliError("duplicate badge")
        try:
            with Path(file_path).open("rb") as file:
                png = file.read(MAX_EMOJI_BYTES)
            if len(png) >= MAX_EMOJI_BYTES or png_dimensions(png) != (EMOJI_SIZE, EMOJI_SIZE):
                raise ValueError
        except (OSError, ValueError) as exc:
            raise CliError("expected a 128x128 PNG below 256 KiB") from exc
        rendered.append(RenderedEmoji(EmojiSpec(name, "badge", ""), png))

    rest = make_rest(settings, transport)
    try:
        return asyncio.run(_sync(rest, registry, rendered, apply=args.apply, hashes=hashes))
    except (DiscordHTTPError, httpx.HTTPError) as exc:
        raise _api_error(exc) from exc


async def _sync(
    rest: DiscordRest,
    registry: EmojiRegistry,
    rendered: list[RenderedEmoji],
    *,
    apply: bool,
    hashes: list[str],
) -> int:
    try:
        app_emojis = await fetch_app_emojis(rest)
        if hashes:
            fetcher = SafeImageFetcher(frozenset({"cdn.discordapp.com"}), max_bytes=MAX_EMOJI_BYTES)
            try:
                for icon in hashes:
                    rendered.append(await render_badge(fetcher, icon))
            except (FetchError, ValueError, httpx.HTTPError) as exc:
                raise CliError(f"could not load Discord badge {icon}") from exc
            finally:
                await fetcher.close()
        plan = plan_sync(rendered, app_emojis, registry)
        _print_plan(rest.application_id or "", registry, app_emojis, plan)
        if not apply:
            out("")
            out(
                "Dry run: nothing was uploaded and the registry was not changed. "
                "Re-run with --apply to execute."
            )
            return 0
        return await _apply(rest, registry, plan)
    finally:
        await rest.close()


def _print_plan(
    app_id: str, registry: EmojiRegistry, app_emojis: list[AppEmoji], plan: list[PlanItem]
) -> None:
    out(
        f"Emoji sync plan for application {app_id} ({len(app_emojis)} emoji(s) on Discord; "
        f"registry {registry.path})"
    )
    for p in plan:
        out(f"  {p.action:<7} {p.name:<20} {_describe(p)}")
    notes = [(p.name, note) for p in plan for note in p.notes]
    if notes:
        out("")
        out("Notes:")
        for name, note in notes:
            out(f"  ! {name}: {note}")
    counts = Counter(p.action for p in plan)
    out("")
    actions = ("upload", "record", "update", "keep", "ok")
    out("Plan: " + ", ".join(f"{counts[a]} {a}" for a in actions if counts[a]))


async def upload_emoji(rest: DiscordRest, registry: EmojiRegistry, rendered: RenderedEmoji) -> str:
    """One planned upload; persist immediately so a retry can resume after any failure."""
    name = rendered.spec.name
    created = await rest.create_application_emoji(name, png_data_uri(rendered.png))
    new_id = created.get("id") if isinstance(created, dict) else None
    if not is_snowflake(new_id):
        raise CliError("unexpected response from Discord (no emoji id)")
    registry.reload_if_changed()
    check_registry_application(registry, rest.application_id)
    ensure_writable_registry(registry)
    registry.application_id = rest.application_id
    registry.set(
        name,
        str(new_id),
        animated=bool(created.get("animated", False)),
        source="synced",
        sha256=rendered.sha256,
    )
    registry.save()
    return str(new_id)


async def _apply(rest: DiscordRest, registry: EmojiRegistry, plan: list[PlanItem]) -> int:
    if registry.application_id is None:
        registry.application_id = rest.application_id

    # 1) Registry-only changes for emojis that already exist on Discord.
    recorded = 0
    for p in plan:
        if p.action in ("record", "update") and p.app is not None:
            registry.set(p.name, p.app.id, animated=p.app.animated, source="synced")
            recorded += 1
    if recorded:
        registry.save()

    # 2) Sequential uploads of missing emojis; save after each success so nothing is lost.
    uploads = [p for p in plan if p.action == "upload"]
    uploaded = 0
    failure: str | None = None
    out("")
    for p in uploads:
        try:
            new_id = await upload_emoji(rest, registry, p.rendered)
        except (CliError, DiscordHTTPError, httpx.HTTPError) as exc:
            failure = f"upload of {p.name} failed: {exc}"
            break
        uploaded += 1
        out(f"  uploaded {p.name:<20} -> {new_id}")

    registry.save()  # also persists application_id when nothing else changed
    out("")
    out(f"Registry saved: {registry.path} ({len(registry)} entries)")
    out(f"Done: {uploaded} uploaded, {recorded} recorded, {len(uploads) - uploaded} not uploaded.")
    if failure:
        err(f"error: {failure}")
        err("Stopped after the first failure; everything that succeeded is saved. Re-run sync to continue.")
        return 1
    return 0


# =========================================================================== restore
@dataclass(slots=True)
class RestoreItem:
    name: str
    action: Action
    app: AppEmoji
    entry: EmojiEntry | None = None
    notes: list[str] = field(default_factory=list)


def plan_restore(
    app_emojis: list[AppEmoji], registry: EmojiRegistry
) -> tuple[list[RestoreItem], list[AppEmoji]]:
    """Match application emojis to Statuscord names. Returns ``(items, ignored)``. Pure: no I/O.

    Used to rebuild the registry on a fresh deployment without rendering or uploading anything.
    """
    by_name, _ = _index(app_emojis)
    known = known_emoji_names()
    known_set = frozenset(known)
    badges = sorted(n for n in by_name if n not in known_set and is_recognized_emoji_name(n, known_set))
    items: list[RestoreItem] = []
    for name in [*known, *badges]:
        on_app = by_name.get(name)
        if not on_app:
            continue
        entry = registry.get(name)
        action, notes = _adopt(name, on_app, entry)
        items.append(RestoreItem(name=name, action=action, app=on_app[0], entry=entry, notes=notes))
    ignored = [e for e in app_emojis if not is_recognized_emoji_name(e.name, known_set)]
    return items, ignored


def apply_restore(
    registry: EmojiRegistry, app_id: str, app_emojis: list[AppEmoji], items: list[RestoreItem]
) -> None:
    check_registry_application(registry, app_id)
    ensure_writable_registry(registry)
    dirty = registry.application_id is None
    registry.application_id = app_id
    dirty |= registry.discard_synced({e.id for e in app_emojis})
    for item in items:
        if item.action in ("record", "update"):
            registry.set(item.name, item.app.id, animated=item.app.animated, source="synced")
            dirty = True
    if dirty:
        registry.save()


def cmd_restore(
    args: argparse.Namespace, settings: Settings, transport: httpx.AsyncBaseTransport | None = None, **_: Any
) -> int:
    _, app_id = discord_credentials(settings)
    path = registry_path(settings, args.registry)
    registry = load_registry_strict(path)
    check_registry_application(registry, app_id)
    if args.apply:
        ensure_writable_registry(registry)
    rest = make_rest(settings, transport)

    async def run() -> list[AppEmoji]:
        try:
            return await fetch_app_emojis(rest)
        finally:
            await rest.close()

    try:
        app_emojis = asyncio.run(run())
    except (DiscordHTTPError, httpx.HTTPError) as exc:
        raise _api_error(exc) from exc

    items, ignored = plan_restore(app_emojis, registry)
    live_ids = {e.id for e in app_emojis}
    stale = [e.name for e in registry if e.source == "synced" and e.id not in live_ids]
    out(
        f"Emoji registry restore for application {rest.application_id} ({len(app_emojis)} emoji(s) on "
        f"Discord; registry {registry.path})"
    )
    for item in items:
        out(f"  {item.action:<7} {item.name:<20} {item.app.id}")
    if stale:
        out("  Drop deleted synced IDs from the registry: " + ", ".join(stale))
    notes = [(item.name, note) for item in items for note in item.notes]
    if notes:
        out("")
        out("Notes:")
        for name, note in notes:
            out(f"  ! {name}: {note}")
    if ignored:
        out("")
        out("Ignored application emojis (names Statuscord does not use):")
        for emoji in ignored:
            out(f"  {emoji.name:<32} {emoji.id}")
    counts = Counter(item.action for item in items)
    out("")
    summary = ", ".join(f"{counts[a]} {a}" for a in ("record", "update", "keep", "ok") if counts[a])
    out("Plan: " + (summary or "nothing"))
    if not args.apply:
        out("")
        out("Dry run: the registry was not changed. Re-run with --apply to write it. Nothing is uploaded.")
        return 0

    changed = [item for item in items if item.action in ("record", "update")]
    apply_restore(registry, app_id, app_emojis, items)
    out("")
    out(f"Registry saved: {registry.path} ({len(registry)} entries; {len(changed)} recorded or updated)")
    return 0


# =========================================================================== import
_TRUE = {"a", "animated", "true", "1", "yes"}
_FALSE = {"", "static", "false", "0", "no"}


def _parse_flag(value: str, where: str) -> bool:
    flag = value.strip().lower()
    if flag in _TRUE:
        return True
    if flag in _FALSE:
        return False
    raise CliError(f"{where}: invalid animated flag {value!r} (use 'animated' or 'static')")


def parse_set_option(value: str) -> tuple[str, str, bool]:
    """``name=id[:animated]`` -> (name, id, animated)."""
    name, sep, rest = value.partition("=")
    if not sep:
        raise CliError(f"--set {value!r}: expected name=id[:animated]")
    emoji_id, _, flag = rest.partition(":")
    return name.strip(), emoji_id.strip(), _parse_flag(flag, f"--set {value!r}")


def parse_import_file(path: Path) -> list[tuple[str, Any, bool]]:
    """Accept a registry file, a ``{name: id | {id, animated}}`` mapping, or Discord emoji objects."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CliError(f"{path}: file not found") from exc
    except (OSError, ValueError) as exc:
        raise CliError(f"{path}: not valid JSON ({exc})") from exc

    if isinstance(data, dict) and isinstance(data.get("items"), list):
        data = data["items"]
    if isinstance(data, list):  # Discord emoji objects (e.g. saved API output)
        items: list[tuple[str, Any, bool]] = []
        for i, obj in enumerate(data):
            if not isinstance(obj, dict):
                raise CliError(f"{path}: item {i} must be an object with 'name' and 'id'")
            items.append((str(obj.get("name", "")), obj.get("id"), bool(obj.get("animated", False))))
        return items
    if not isinstance(data, dict):
        raise CliError(f"{path}: expected a JSON object or list")
    mapping = data["emojis"] if isinstance(data.get("emojis"), dict) else data
    items = []
    for name, value in mapping.items():
        if isinstance(value, dict):
            items.append((name, value.get("id"), bool(value.get("animated", False))))
        else:
            items.append((name, value, False))
    return items


def _badge_key(ident: str) -> str:
    if ident.startswith("@"):
        icon = ident[1:].lower()
        badge_url(icon)
        return badge_emoji_name("", icon)
    return badge_emoji_name(ident)


def cmd_import(args: argparse.Namespace, settings: Settings, **_: Any) -> int:
    if args.badge:
        items = [(_badge_key(k), value, anim) for k, value, anim in map(parse_set_option, args.badge)]
    elif args.file:
        items = parse_import_file(Path(args.file))
    else:
        items = [parse_set_option(v) for v in args.set]
    if not items:
        raise CliError("nothing to import")

    problems: list[str] = []
    seen: set[str] = set()
    for name, emoji_id, _animated in items:
        if not is_valid_emoji_name(name):
            problems.append(f"invalid emoji name {name!r} (2-32 characters: letters, digits, underscore)")
        elif name in seen:
            problems.append(f"duplicate name {name!r}")
        seen.add(name)
        if not is_snowflake(emoji_id):
            problems.append(f"{name or '?'}: invalid emoji id {emoji_id!r} (expected a Discord snowflake)")
    if problems:
        for problem in problems:
            err(f"error: {problem}")
        err("Nothing was imported.")
        return 1

    path = registry_path(settings, args.registry)
    registry = load_registry_strict(path)
    ensure_writable_registry(registry)
    app_id = settings.discord_application_id if is_snowflake(settings.discord_application_id) else None
    check_registry_application(registry, app_id)
    if registry.application_id is None and app_id:
        registry.application_id = app_id

    known = frozenset(known_emoji_names())
    for name, emoji_id, animated in items:
        previous = registry.get(name)
        try:
            entry = registry.set(name, str(emoji_id), animated=animated, source="manual")
        except EmojiRegistryError as exc:  # pragma: no cover - validated above
            raise CliError(str(exc)) from exc
        detail = f" (replaced {previous.id})" if previous and previous.id != entry.id else ""
        note = "" if is_recognized_emoji_name(name, known) else "  [not a canonical Statuscord name]"
        out(f"  recorded {entry.markdown}{detail}{note}")
    registry.save()
    out(f"Imported {len(items)} emoji id(s) into {registry.path}")
    return 0


# =========================================================================== parser
def add_emoji_parser(sub: Any) -> None:
    emoji = sub.add_parser("emoji", help="manage Discord Application Emojis and the emoji registry")
    esub = emoji.add_subparsers(dest="emoji_command", metavar="{list,sync,restore,import}", required=True)

    p = esub.add_parser("list", help="compare application emojis with the registry and the expected set")
    p.add_argument("--registry", metavar="PATH", help="registry file (default: settings emoji registry path)")
    p.set_defaults(handler=cmd_list)

    p = esub.add_parser(
        "sync",
        help="upload missing emojis (dry run unless --apply)",
        description="Plan (default) or apply an upload of missing canonical emojis. Existing "
        "Discord emojis are never modified or deleted.",
    )
    p.add_argument("--apply", action="store_true", help="actually upload and write the registry")
    p.add_argument("--names", metavar="A,B", help="only these canonical names (comma separated)")
    p.add_argument("--registry", metavar="PATH", help="registry file (default: settings emoji registry path)")
    p.add_argument("--badge", action="append", metavar="ID=PNG", help="sync your own licensed badge PNG")
    p.add_argument("--badge-hash", action="append", metavar="HASH", help="approve a Discord badge CDN icon")
    p.add_argument("--confirm-rights", action="store_true", help="confirm redistribution rights")
    p.add_argument(
        "--brands",
        action="store_true",
        help="sync the brand_<type> connection emojis (run `assets brands fetch` first)",
    )
    p.add_argument(
        "--brand-dir", metavar="DIR", help="brand source directory (default: <data_dir>/assets/brands)"
    )
    p.set_defaults(handler=cmd_sync)

    p = esub.add_parser(
        "restore",
        help="rebuild the registry from the application's existing emojis by name (dry run unless --apply)",
        description="Record the IDs of application emojis whose names Statuscord uses (platform, "
        "status, brand_* and badge_*). Only reads from Discord; never uploads, so it cannot create "
        "duplicates. Use it on a fresh deployment of an existing application.",
    )
    p.add_argument("--apply", action="store_true", help="write the registry")
    p.add_argument("--registry", metavar="PATH", help="registry file (default: settings emoji registry path)")
    p.set_defaults(handler=cmd_restore)

    p = esub.add_parser(
        "import",
        help="record IDs of manually uploaded emojis",
        description="Record emoji IDs uploaded by hand (source=manual). Does not contact Discord.",
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--badge", action="append", metavar="BADGE=ID", help="register a badge emoji ID")
    group.add_argument(
        "--file",
        metavar="FILE",
        help="JSON: {name: id} / {name: {id, animated}} / registry file / Discord emoji list",
    )
    group.add_argument(
        "--set",
        action="append",
        metavar="NAME=ID[:animated]",
        help="one emoji (repeatable), e.g. --set desktop_online=1234567890123456789",
    )
    p.add_argument("--registry", metavar="PATH", help="registry file (default: settings emoji registry path)")
    p.set_defaults(handler=cmd_import)
