"""Builds privacy-filtered :class:`UserSnapshot` objects — the single input of every output format."""

from __future__ import annotations

from ..models.presence import Presence
from ..models.settings import normalize_slug
from ..models.snapshot import UserSnapshot
from ..presence.store import PresenceStore
from ..privacy.visibility import filter_kv, filter_presence, filter_profile
from ..storage.repo import Repository, UserRecord
from .appicons import AppIconResolver
from .collectibles import CollectibleResolver
from .profiles import ProfileService


class SnapshotService:
    def __init__(self, repo: Repository, store: PresenceStore, profiles: ProfileService) -> None:
        self.repo = repo
        self.store = store
        self.profiles = profiles
        self.collectibles = CollectibleResolver(repo)
        self.app_icons = AppIconResolver(profiles.cdn)

    async def resolve(self, ident: str) -> UserRecord | None:
        """Find a user by Discord ID or custom profile slug (``@`` prefix allowed)."""
        ident = ident.strip()
        if ident.startswith("@"):
            ident = ident[1:]
        if ident.isdigit():
            return await self.repo.get_user(ident)
        return await self.repo.get_user_by_slug(normalize_slug(ident))

    async def public_record(self, ident: str) -> UserRecord | None:
        record = await self.resolve(ident)
        return record if record and record.public else None

    async def build(self, record: UserRecord, *, apply_privacy: bool = True) -> UserSnapshot:
        """Snapshot for ``record``. ``apply_privacy=False`` is only for the owner's own previews."""
        du = await self.profiles.discord_user(record)
        profile = self.profiles.build(du, record)
        stored = await self.store.get(record.id)
        presence = stored or Presence.offline()
        kv = await self.repo.kv_all(record.id)
        layout = record.embed_layout
        if apply_privacy:
            vis = record.visibility
            profile = filter_profile(profile, vis)
            presence = filter_presence(presence, vis)
            kv = filter_kv(kv, vis)
            layout = layout.model_copy(
                update={
                    "links": layout.links if vis.links else [],
                    "markdown": layout.markdown if vis.bio else "",
                }
            )
        profile = await self.collectibles.enrich(profile)
        if not apply_privacy or record.visibility.activity_details:  # artwork is a "detail"
            presence = await self.app_icons.enrich(presence)
        return UserSnapshot(
            user_id=record.id,
            profile=profile,
            embed_layout=layout,
            presence=presence,
            kv=kv,
            slug=record.slug,
            presence_known=stored is not None and (not apply_privacy or record.visibility.status),
        )

    async def public_snapshot(self, ident: str) -> UserSnapshot | None:
        record = await self.public_record(ident)
        if record is None:
            return None
        return await self.build(record)
