"""Application Emoji registry: maps canonical emoji names to Discord Application Emoji IDs.

The Discord Components V2 renderer cannot embed SVGs, so platform/status indicators are shown as
Application Emojis. The ``statuscord assets emoji`` CLI uploads them (or records IDs of emojis the
owner uploaded by hand) and stores the IDs in a small JSON file::

    {
      "version": 1,
      "application_id": "123456789012345678",
      "emojis": {
        "desktop_online": {"id": "...", "animated": false, "sha256": "...",
                           "source": "synced", "updated_at": "2026-12-16T12:00:00+00:00"}
      }
    }

Renderers read the registry. The collector can reconcile it with the application on startup.

This module deliberately has no rasterisation dependency; PNG rendering lives in the CLI.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .icons import PLATFORM_ICONS, emoji_name, platform_svg, status_svg

log = logging.getLogger(__name__)

REGISTRY_VERSION = 1
EMOJI_NAME_RE = re.compile(r"^[A-Za-z0-9_]{2,32}$")
_SNOWFLAKE_RE = re.compile(r"^[0-9]{17,20}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

EmojiSource = Literal["synced", "manual"]
SOURCES: tuple[str, ...] = ("synced", "manual")

# Per-platform presence states (each client platform reports its own status).
PLATFORM_STATUSES: tuple[str, ...] = ("online", "idle", "dnd", "offline")
# Status-only indicators additionally include "streaming".
STATUS_EMOJI_STATUSES: tuple[str, ...] = (*PLATFORM_STATUSES, "streaming")


class EmojiRegistryError(ValueError):
    """Invalid registry data (bad name/ID, unreadable file in strict mode)."""


def is_valid_emoji_name(name: object) -> bool:
    return isinstance(name, str) and bool(EMOJI_NAME_RE.fullmatch(name))


def is_snowflake(value: object) -> bool:
    """Discord snowflake as a decimal string (17-20 digits, fits in 64 bits)."""
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    return isinstance(value, str) and bool(_SNOWFLAKE_RE.fullmatch(value)) and int(value) < 2**64


def status_emoji_name(status: str) -> str:
    """Canonical name of a status-only emoji, e.g. ``status_online``."""
    return f"status_{status}"


def badge_emoji_name(badge_id: str, icon_hash: str | None = None) -> str:
    """Use a stable, collision-resistant key even for long, tiered or future IDs."""
    if icon_hash:
        # Reserve a separate namespace so an untrusted badge ID can't alias a privileged icon.
        return "badge_i_" + hashlib.sha256(icon_hash.lower().encode()).hexdigest()[:24]
    key = "badge_" + badge_id
    if is_valid_emoji_name(key) and not badge_id.startswith(("x_", "i_")):
        return key
    return "badge_x_" + hashlib.sha256(badge_id.encode()).hexdigest()[:24]


def guild_tag_emoji_name(guild_id: str | None, badge: str | None) -> str | None:
    """Key a tag by its CDN identity, independent of its mutable display text."""
    if not re.fullmatch(r"[0-9]{15,21}", guild_id or "") or not re.fullmatch(r"[a-fA-F0-9]{32}", badge or ""):
        return None
    digest = hashlib.sha256(f"{guild_id}/{badge}".lower().encode()).hexdigest()
    return "tag_i_" + digest[:24]


def platform_emoji_name(platform: str, status: str) -> str:
    """Canonical name of a platform x status emoji, e.g. ``desktop_online`` (same as ``icons.emoji_name``)."""
    return emoji_name(platform, status)


# --------------------------------------------------------------------------- canonical set
@dataclass(frozen=True, slots=True)
class EmojiSpec:
    """One canonical emoji: a platform icon in a status color, or a status-only indicator."""

    name: str
    kind: Literal["platform", "status", "badge", "brand"]
    status: str
    platform: str | None = None
    markup: str | None = None  # brand emojis: composed SVG without width/height (see assets.brands)

    def svg(self, size: int) -> str:
        if self.kind == "badge":
            raise ValueError("badges use PNG artwork")
        if self.kind == "brand":
            if not self.markup or not self.markup.startswith("<svg "):
                raise ValueError("brand emoji without markup")
            return self.markup.replace("<svg ", f'<svg width="{size}" height="{size}" ', 1)
        if self.kind == "platform" and self.platform is not None:
            markup = platform_svg(self.platform, self.status, size=size)
            if markup is None:  # pragma: no cover - specs are built from PLATFORM_ICONS
                raise KeyError(self.platform)
            return markup
        return status_svg(self.status, size=size)


def canonical_emoji_specs() -> list[EmojiSpec]:
    """Every emoji Statuscord expects: {platforms} x {online,idle,dnd,offline} + status_* indicators."""
    specs = [
        EmojiSpec(platform_emoji_name(platform, status), "platform", status, platform)
        for platform in PLATFORM_ICONS
        for status in PLATFORM_STATUSES
    ]
    specs.extend(EmojiSpec(status_emoji_name(status), "status", status) for status in STATUS_EMOJI_STATUSES)
    return specs


def canonical_emoji_names() -> list[str]:
    return [spec.name for spec in canonical_emoji_specs()]


def known_emoji_names() -> list[str]:
    """Canonical platform/status names followed by every ``brand_*`` name (see assets.brands)."""
    from .brands import brand_emoji_names

    return [*canonical_emoji_names(), *brand_emoji_names()]


def is_recognized_emoji_name(name: str, known: set[str] | frozenset[str] | None = None) -> bool:
    """A name Statuscord renders: a known name or an operator badge emoji (``badge_*``)."""
    known = known if known is not None else set(known_emoji_names())
    return (
        name in known
        or (name.startswith("badge_") and is_valid_emoji_name(name))
        or bool(re.fullmatch(r"tag_i_[0-9a-f]{24}", name))
    )


# --------------------------------------------------------------------------- registry
@dataclass(frozen=True, slots=True)
class EmojiEntry:
    name: str
    id: str
    animated: bool = False
    sha256: str | None = None
    source: str = "manual"
    updated_at: str = ""

    @property
    def markdown(self) -> str:
        return f"<{'a' if self.animated else ''}:{self.name}:{self.id}>"

    def component(self) -> dict[str, Any]:
        """Partial emoji object for buttons/select options in (Components V2) messages."""
        return {"id": self.id, "name": self.name, "animated": self.animated}

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"id": self.id, "animated": self.animated}
        if self.sha256:
            data["sha256"] = self.sha256
        data["source"] = self.source
        data["updated_at"] = self.updated_at
        return data


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _normalize_id(value: object) -> object:
    """Accept integer IDs from hand-written JSON; everything else is validated as-is."""
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else value


def _validate(name: object, emoji_id: object, source: object, sha256: object) -> None:
    if not is_valid_emoji_name(name):
        raise EmojiRegistryError(
            f"invalid emoji name {name!r} (2-32 characters: letters, digits, underscore)"
        )
    if not is_snowflake(emoji_id):
        raise EmojiRegistryError(f"invalid emoji id {emoji_id!r} for {name!r} (expected a Discord snowflake)")
    if source not in SOURCES:
        raise EmojiRegistryError(f"invalid source {source!r} for {name!r} (expected: {', '.join(SOURCES)})")
    if sha256 is not None and not (isinstance(sha256, str) and _SHA256_RE.fullmatch(sha256)):
        raise EmojiRegistryError(f"invalid sha256 for {name!r}")


class EmojiRegistry:
    """In-memory view of the emoji registry file. Reads never raise; writes validate."""

    def __init__(self, path: Path | str | None = None, *, application_id: str | None = None) -> None:
        self.path: Path | None = Path(path) if path is not None else None
        self.application_id: str | None = application_id
        self.warnings: list[str] = []
        self._entries: dict[str, EmojiEntry] = {}
        self._mtime_ns: int | None = None

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, path: Path | str, *, strict: bool = False) -> EmojiRegistry:
        """Load ``path``. Missing file -> empty registry.

        A corrupt file yields an empty registry and a logged warning; with ``strict=True`` it raises
        :class:`EmojiRegistryError` instead (the CLI uses this so it never overwrites a damaged file).
        Individual invalid entries are skipped with a warning in both modes.
        """
        registry = cls(path)
        registry._read(strict=strict)
        return registry

    @classmethod
    def from_settings(cls, settings: Any, *, strict: bool = False) -> EmojiRegistry:
        return cls.load(settings.effective_emoji_registry_path, strict=strict)

    def _warn(self, message: str) -> None:
        self.warnings.append(message)
        log.warning("emoji registry: %s", message, extra={"path": str(self.path)})

    def _read(self, *, strict: bool) -> None:
        # Parse into locals and swap at the end so concurrent readers never see a half-filled registry.
        self.warnings = []
        self.application_id, self._entries = self._parse(strict=strict)

    def _parse(self, *, strict: bool) -> tuple[str | None, dict[str, EmojiEntry]]:
        assert self.path is not None
        try:
            stat = self.path.stat()
            raw_text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self._mtime_ns = None
            return None, {}
        except OSError as exc:
            if strict:
                raise EmojiRegistryError(f"cannot read {self.path}: {exc}") from exc
            self._warn(f"cannot read file ({exc}); using an empty registry")
            return None, {}
        self._mtime_ns = stat.st_mtime_ns
        try:
            data = json.loads(raw_text)
            if not isinstance(data, dict):
                raise ValueError("top level must be a JSON object")
            version = data.get("version", REGISTRY_VERSION)
            if version != REGISTRY_VERSION:
                raise ValueError(f"unsupported version {version!r}")
            emojis = data.get("emojis", {})
            if not isinstance(emojis, dict):
                raise ValueError("'emojis' must be an object")
            app_id = data.get("application_id")
            if app_id is not None and not is_snowflake(app_id):
                raise ValueError(f"invalid application_id {app_id!r}")
        except ValueError as exc:  # json.JSONDecodeError is a ValueError
            if strict:
                raise EmojiRegistryError(f"{self.path} is not a valid emoji registry: {exc}") from exc
            self._warn(f"corrupt file ({exc}); using an empty registry")
            return None, {}

        entries: dict[str, EmojiEntry] = {}
        for name, item in emojis.items():
            try:
                if not isinstance(item, dict):
                    raise EmojiRegistryError(f"entry {name!r} must be an object")
                emoji_id = _normalize_id(item.get("id"))
                source = item.get("source", "manual")
                sha256 = item.get("sha256") or None
                _validate(name, emoji_id, source, sha256)
                entries[name] = EmojiEntry(
                    name=name,
                    id=str(emoji_id),
                    animated=bool(item.get("animated", False)),
                    sha256=sha256,
                    source=source,
                    updated_at=str(item.get("updated_at") or ""),
                )
            except EmojiRegistryError as exc:
                self._warn(f"skipping invalid entry: {exc}")
        return (str(app_id) if app_id is not None else None), entries

    def reload_if_changed(self) -> bool:
        """Re-read the file if its mtime changed (cheap; lets a running server pick up CLI changes)."""
        if self.path is None:
            return False
        try:
            mtime = self.path.stat().st_mtime_ns
        except OSError:
            mtime = None
        if mtime == self._mtime_ns:
            return False
        self._read(strict=False)
        return True

    # ------------------------------------------------------------------ saving
    def to_json(self) -> dict[str, Any]:
        return {
            "version": REGISTRY_VERSION,
            "application_id": self.application_id,
            "emojis": {name: self._entries[name].to_json() for name in sorted(self._entries)},
        }

    def save(self, path: Path | str | None = None) -> Path:
        """Atomically write the registry (temp file in the same directory + ``os.replace``)."""
        target = Path(path) if path is not None else self.path
        if target is None:
            raise EmojiRegistryError("no registry path configured")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_json(), indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, target)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        if path is None or target == self.path:
            self.path = target
            try:
                self._mtime_ns = target.stat().st_mtime_ns
            except OSError:  # pragma: no cover
                self._mtime_ns = None
        return target

    # ------------------------------------------------------------------ access
    def get(self, name: str) -> EmojiEntry | None:
        return self._entries.get(name)

    def discard_synced(self, live_ids: set[str]) -> bool:
        """Remove deleted application IDs, never operator overrides."""
        stale = [e.name for e in self if e.source == "synced" and e.id not in live_ids]
        for name in stale:
            del self._entries[name]
        return bool(stale)

    def set(
        self,
        name: str,
        id: str | int,  # mirrors the JSON field name
        animated: bool = False,
        source: str = "manual",
        sha256: str | None = None,
    ) -> EmojiEntry:
        """Validate and store an entry (in memory; call :meth:`save` to persist)."""
        emoji_id = _normalize_id(id)
        _validate(name, emoji_id, source, sha256)
        entry = EmojiEntry(
            name=name,
            id=str(emoji_id),
            animated=bool(animated),
            sha256=sha256,
            source=source,
            updated_at=_now_iso(),
        )
        self._entries[name] = entry
        return entry

    def names(self) -> list[str]:
        return sorted(self._entries)

    def entries(self) -> list[EmojiEntry]:
        return [self._entries[name] for name in sorted(self._entries)]

    def __contains__(self, name: object) -> bool:
        return name in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[EmojiEntry]:
        return iter(self.entries())

    # ------------------------------------------------------------------ rendering helpers
    def markdown(self, name: str, fallback: str = "") -> str:
        """``<:name:id>`` / ``<a:name:id>`` for message content, or ``fallback`` if unknown."""
        entry = self._entries.get(name)
        return entry.markdown if entry else fallback

    def component_emoji(self, name: str) -> dict[str, Any] | None:
        """``{"id", "name", "animated"}`` for a button/select ``emoji`` field, or ``None`` if unknown."""
        entry = self._entries.get(name)
        return entry.component() if entry else None

    def platform_status(self, platform: str, status: str, fallback: str = "") -> str:
        """Markdown for a platform in a status (``desktop`` + ``idle`` -> ``<:desktop_idle:id>``)."""
        return self.markdown(platform_emoji_name(str(platform), str(status)), fallback)

    def badge(self, badge_id: str, icon_hash: str | None = None, tier: str | None = None) -> str:
        """Never substitute a different tier or a legacy ID for changed artwork."""
        from .badges import BadgeCatalog

        catalog = BadgeCatalog.default()
        key = f"{badge_id}:{tier}" if tier and not badge_id.endswith(f":{tier}") else badge_id
        known = catalog.declarable.get(key)
        if not known and key == badge_id:
            known = next((d for d in catalog.flags.values() if d.id == key), None)
            if key == catalog.premium_def.id:
                known = catalog.premium_def
        expected = known.icon_hash if known else None
        artwork = icon_hash or expected
        if artwork:
            emoji = self.markdown(badge_emoji_name(key, artwork))
            if emoji or artwork.lower() != expected:
                return emoji
        return self.markdown(badge_emoji_name(key))

    def status(self, status: str, fallback: str = "") -> str:
        """Markdown for a status-only indicator (``online`` -> ``<:status_online:id>``)."""
        return self.markdown(status_emoji_name(str(status)), fallback)


def brand_emoji_specs(directory: Path, manifest: Any = None) -> tuple[list[EmojiSpec], list[str]]:
    """``brand_<type>`` specs for every available connection brand whose verified source is in
    ``directory``. Returns ``(specs, problems)``; unavailable brands are not listed as problems."""
    from .brands import BrandError, default_manifest, load_brand_svg

    manifest = manifest or default_manifest()
    specs: list[EmojiSpec] = []
    problems: list[str] = []
    for brand in manifest.available():
        try:
            markup = load_brand_svg(brand, directory, manifest, size=None)
        except BrandError as exc:
            problems.append(str(exc))
            continue
        specs.append(EmojiSpec(brand.emoji_name, "brand", "", brand.type, markup))
    return specs, problems
