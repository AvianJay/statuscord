"""Repositories: the only code that talks SQL."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from ..models.common import utcnow
from ..models.customization import EmbedLayout, ProfileImport
from ..models.settings import CardConfig, ProfileOverrides, Visibility
from ..security.tokens import hash_token, new_token
from .db import Database
from .tables import ApiKeyRow, CollectibleRow, KvRow, ProfileExtrasRow, SessionRow, UserRow

# Key/value store limits (Lanyard-compatible defaults).
# Same limits and messages as Lanyard (lib/kv/interface.ex) so clients can reuse their error handling.
KV_KEY_RE = re.compile(r"^[a-zA-Z0-9_]+$")
KV_MAX_KEY_BYTES = 255
KV_MAX_VALUE_BYTES = 30_000
KV_MAX_VALUE_LENGTH = KV_MAX_VALUE_BYTES  # backwards-compatible alias
KV_MAX_KEYS = 512
KV_ERROR = "kv_validation_failed"

API_KEY_PREFIX = "sc_"


class RepoError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class UserRecord:
    id: str
    slug: str | None
    public: bool
    consented_at: datetime | None
    consent_version: str | None
    visibility: Visibility
    overrides: ProfileOverrides
    card: CardConfig
    discord_user: dict[str, Any] | None
    discord_user_fetched_at: datetime | None
    premium_type: int | None
    created_at: datetime
    imported: ProfileImport | None = None
    embed_layout: EmbedLayout = field(default_factory=EmbedLayout)

    @classmethod
    def from_row(cls, row: UserRow, extras: ProfileExtrasRow | None = None) -> UserRecord:
        imported = None
        if extras and extras.imported:
            try:
                claim = ProfileImport.model_validate(extras.imported)
                if claim.user_id == row.id:
                    imported = claim
            except ValueError:
                pass  # fail closed on corrupt or unsupported stored data
        return cls(
            id=row.id,
            slug=row.slug,
            public=row.public,
            consented_at=row.consented_at,
            consent_version=row.consent_version,
            visibility=_load(Visibility, row.visibility),
            overrides=_load(ProfileOverrides, row.overrides),
            card=_load(CardConfig, row.card),
            discord_user=row.discord_user,
            discord_user_fetched_at=row.discord_user_fetched_at,
            premium_type=row.premium_type,
            created_at=row.created_at,
            imported=imported,
            embed_layout=_load(EmbedLayout, extras.embed_layout if extras else None),
        )


def _load[T: (Visibility, ProfileOverrides, CardConfig, EmbedLayout)](
    model: type[T], data: dict[str, Any] | None
) -> T:
    """Load stored settings, ignoring keys removed in newer versions instead of failing."""
    try:
        return model.model_validate(data or {})
    except ValueError:
        known = {k: v for k, v in (data or {}).items() if k in model.model_fields}
        try:
            return model.model_validate(known)
        except ValueError:
            return model()


class Repository:
    def __init__(self, db: Database, pepper: str) -> None:
        self.db = db
        self.pepper = pepper

    # ------------------------------------------------------------------ users
    async def _user(self, predicate: Any) -> UserRecord | None:
        async with self.db.session() as s:
            query = select(UserRow, ProfileExtrasRow).outerjoin(ProfileExtrasRow).where(predicate)
            row = (await s.execute(query)).one_or_none()
            return UserRecord.from_row(*row) if row else None

    async def get_user(self, user_id: str) -> UserRecord | None:
        return await self._user(UserRow.id == user_id)

    async def get_user_by_slug(self, slug: str) -> UserRecord | None:
        return await self._user(UserRow.slug == slug.lower())

    async def save_extra(self, user_id: str, value: ProfileImport | EmbedLayout | None) -> None:
        """Save one column only. None deletes the import, not the layout."""
        if isinstance(value, ProfileImport) and value.user_id != user_id:
            raise ValueError("account mismatch")
        column = "embed_layout" if isinstance(value, EmbedLayout) else "imported"
        # Persist only the selected fields of this import version. Layout defaults,
        # on the other hand, must survive future changes to the builder defaults.
        data = (
            value.model_dump(
                mode="json", exclude_none=True, exclude_defaults=isinstance(value, ProfileImport)
            )
            if value
            else None
        )
        for attempt in range(2):
            try:
                async with self.db.session() as s, s.begin():
                    row = await s.get(ProfileExtrasRow, user_id)
                    if row is None:
                        if value is None:
                            return
                        row = ProfileExtrasRow(user_id=user_id)
                        s.add(row)
                    setattr(row, column, data)
                return
            except IntegrityError:
                if attempt:
                    raise
                # Concurrent first save of the other column: retry the update, not the insert.

    async def public_user_ids(self) -> set[str]:
        async with self.db.session() as s:
            rows = await s.execute(select(UserRow.id).where(UserRow.public.is_(True)))
            return {r[0] for r in rows}

    async def collectible(self, sku_id: str) -> CollectibleRow | None:
        async with self.db.session() as s:
            return await s.get(CollectibleRow, sku_id)

    async def cache_collectible(
        self, sku_id: str, item: dict[str, Any] | None, fetched_at: datetime, refresh_at: datetime
    ) -> None:
        async with self.db.session() as s, s.begin():
            row = await s.get(CollectibleRow, sku_id)
            if row is None:
                s.add(CollectibleRow(sku_id=sku_id, item=item, fetched_at=fetched_at, refresh_at=refresh_at))
            elif row.fetched_at <= fetched_at:
                row.item, row.fetched_at, row.refresh_at = item, fetched_at, refresh_at

    async def purge_collectibles(self) -> None:
        async with self.db.session() as s, s.begin():
            await s.execute(
                delete(CollectibleRow).where(CollectibleRow.fetched_at < utcnow() - timedelta(days=7))
            )

    async def upsert_login(
        self, user_id: str, discord_user: dict[str, Any], premium_type: int | None
    ) -> UserRecord:
        now = utcnow()
        async with self.db.session() as s, s.begin():
            row = await s.get(UserRow, user_id)
            if row is None:
                row = UserRow(id=user_id, public=False, visibility={}, overrides={}, card={})
                s.add(row)
            row.discord_user = discord_user
            row.discord_user_fetched_at = now
            row.premium_type = premium_type
            row.premium_checked_at = now
        return UserRecord.from_row(row)

    async def set_discord_user(self, user_id: str, discord_user: dict[str, Any]) -> None:
        async with self.db.session() as s, s.begin():
            await s.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(discord_user=discord_user, discord_user_fetched_at=utcnow())
            )

    async def set_public(self, user_id: str, public: bool, consent_version: str | None = None) -> None:
        async with self.db.session() as s, s.begin():
            values: dict[str, Any] = {"public": public}
            if public:
                values["consented_at"] = utcnow()
                values["consent_version"] = consent_version
            await s.execute(update(UserRow).where(UserRow.id == user_id).values(**values))

    async def set_slug(self, user_id: str, slug: str | None) -> None:
        try:
            async with self.db.session() as s, s.begin():
                await s.execute(update(UserRow).where(UserRow.id == user_id).values(slug=slug))
        except IntegrityError as exc:
            raise RepoError("slug_taken", "this profile URL is already taken") from exc

    async def save_settings(
        self,
        user_id: str,
        *,
        visibility: Visibility | None = None,
        overrides: ProfileOverrides | None = None,
        card: CardConfig | None = None,
    ) -> None:
        values: dict[str, Any] = {}
        if visibility is not None:
            values["visibility"] = visibility.model_dump(mode="json")
        if overrides is not None:
            values["overrides"] = overrides.model_dump(mode="json")
        if card is not None:
            values["card"] = card.model_dump(mode="json")
        if not values:
            return
        async with self.db.session() as s, s.begin():
            await s.execute(update(UserRow).where(UserRow.id == user_id).values(**values))

    async def delete_user(self, user_id: str) -> bool:
        """Delete every row belonging to the user (GDPR-style erase)."""
        async with self.db.session() as s, s.begin():
            for table in (KvRow, ApiKeyRow, SessionRow, ProfileExtrasRow):
                await s.execute(delete(table).where(table.user_id == user_id))
            result = await s.execute(delete(UserRow).where(UserRow.id == user_id))
            return (result.rowcount or 0) > 0  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ api keys
    async def create_api_key(self, user_id: str) -> str:
        """Create a new API key, revoking previous ones. Returns the plaintext key (shown once)."""
        key = new_token(API_KEY_PREFIX, 24)
        async with self.db.session() as s, s.begin():
            await s.execute(delete(ApiKeyRow).where(ApiKeyRow.user_id == user_id))
            s.add(ApiKeyRow(user_id=user_id, key_hash=hash_token(key, self.pepper), prefix=key[:8]))
        return key

    async def api_key_prefix(self, user_id: str) -> str | None:
        async with self.db.session() as s:
            row = (await s.execute(select(ApiKeyRow.prefix).where(ApiKeyRow.user_id == user_id))).first()
            return row[0] if row else None

    async def revoke_api_keys(self, user_id: str) -> None:
        async with self.db.session() as s, s.begin():
            await s.execute(delete(ApiKeyRow).where(ApiKeyRow.user_id == user_id))

    async def user_for_api_key(self, key: str) -> str | None:
        digest = hash_token(key, self.pepper)
        async with self.db.session() as s, s.begin():
            query = select(ApiKeyRow).where(ApiKeyRow.key_hash == digest)
            row = (await s.execute(query)).scalar_one_or_none()
            if row is None:
                return None
            row.last_used_at = utcnow()
            return row.user_id

    # ------------------------------------------------------------------ key/value
    async def kv_all(self, user_id: str) -> dict[str, str]:
        async with self.db.session() as s:
            query = select(KvRow.key, KvRow.value).where(KvRow.user_id == user_id).order_by(KvRow.key)
            rows = await s.execute(query)
            return {k: v for k, v in rows}

    async def kv_set_many(self, user_id: str, items: dict[str, str]) -> dict[str, str]:
        for key, value in items.items():
            validate_kv(key, value)
        async with self.db.session() as s, s.begin():
            existing = {
                r[0]: r[1] for r in await s.execute(select(KvRow.key, KvRow).where(KvRow.user_id == user_id))
            }
            new_keys = [k for k in items if k not in existing]
            if len(existing) + len(new_keys) > KV_MAX_KEYS:
                raise RepoError(
                    KV_ERROR,
                    f"request would exceed the key limit ({KV_MAX_KEYS}), please delete some keys first",
                )
            for key, value in items.items():
                if key in existing:
                    existing[key].value = value
                else:
                    s.add(KvRow(user_id=user_id, key=key, value=value))
        return await self.kv_all(user_id)

    async def kv_delete(self, user_id: str, key: str) -> bool:
        async with self.db.session() as s, s.begin():
            result = await s.execute(delete(KvRow).where(KvRow.user_id == user_id, KvRow.key == key))
            return (result.rowcount or 0) > 0  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ sessions
    async def create_session(self, user_id: str, max_age: timedelta) -> tuple[str, str]:
        token = new_token(nbytes=32)
        csrf = new_token(nbytes=24)
        async with self.db.session() as s, s.begin():
            s.add(
                SessionRow(
                    token_hash=hash_token(token, self.pepper),
                    user_id=user_id,
                    csrf_token=csrf,
                    expires_at=utcnow() + max_age,
                )
            )
        return token, csrf

    async def get_session(self, token: str) -> SessionRow | None:
        async with self.db.session() as s:
            row = await s.get(SessionRow, hash_token(token, self.pepper))
            if row is None or row.expires_at <= utcnow():
                return None
            return row

    async def delete_session(self, token: str) -> None:
        async with self.db.session() as s, s.begin():
            await s.execute(delete(SessionRow).where(SessionRow.token_hash == hash_token(token, self.pepper)))

    async def purge_expired_sessions(self) -> int:
        async with self.db.session() as s, s.begin():
            result = await s.execute(delete(SessionRow).where(SessionRow.expires_at <= utcnow()))
            return result.rowcount or 0  # type: ignore[attr-defined]

    async def count_users(self) -> dict[str, int]:
        async with self.db.session() as s:
            total = (await s.execute(select(func.count()).select_from(UserRow))).scalar_one()
            public = (
                await s.execute(select(func.count()).select_from(UserRow).where(UserRow.public.is_(True)))
            ).scalar_one()
            return {"users": int(total), "public": int(public)}


def validate_kv(key: str, value: str) -> None:
    """Lanyard's validation order and messages (limits are measured in UTF-8 bytes)."""
    if not isinstance(key, str) or len(key.encode()) > KV_MAX_KEY_BYTES:
        raise RepoError(KV_ERROR, f"key must be {KV_MAX_KEY_BYTES} characters or less")
    if not KV_KEY_RE.fullmatch(key):
        raise RepoError(KV_ERROR, "key must be alphanumeric (a-zA-Z0-9_)")
    if not isinstance(value, str):
        raise RepoError(KV_ERROR, "value must be a UTF-8 string")
    if len(value.encode()) > KV_MAX_VALUE_BYTES:
        raise RepoError(KV_ERROR, f"value must be {KV_MAX_VALUE_BYTES} bytes or less")
