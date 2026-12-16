from datetime import timedelta

import pytest

from core_helpers import OTHER_ID, USER_ID, discord_user
from statuscord.discord.normalize import sanitize_user
from statuscord.models import ProfileOverrides, Visibility
from statuscord.runtime import Runtime
from statuscord.storage.repo import KV_MAX_KEYS, RepoError


@pytest.fixture
async def rt(runtime: Runtime):
    await runtime.db.create_all()
    yield runtime
    await runtime.db.close()


async def test_login_creates_private_user(rt: Runtime) -> None:
    record = await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), premium_type=None)
    assert record.public is False and record.consented_at is None
    assert "email" not in (record.discord_user or {})
    assert await rt.repo.public_user_ids() == set()


async def test_publication_sets_consent_timestamp(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    await rt.repo.set_public(USER_ID, True)
    record = await rt.repo.get_user(USER_ID)
    assert record and record.public and record.consented_at is not None
    assert await rt.repo.public_user_ids() == {USER_ID}


async def test_slug_uniqueness(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    await rt.repo.upsert_login(OTHER_ID, sanitize_user(discord_user(OTHER_ID)), None)
    await rt.repo.set_slug(USER_ID, "phin")
    with pytest.raises(RepoError):
        await rt.repo.set_slug(OTHER_ID, "phin")
    assert (await rt.repo.get_user_by_slug("PHIN")) is not None


async def test_settings_roundtrip(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    await rt.repo.save_settings(
        USER_ID,
        visibility=Visibility(spotify=False),
        overrides=ProfileOverrides(bio="hello", pronouns="they/them"),
    )
    record = await rt.repo.get_user(USER_ID)
    assert record and record.visibility.spotify is False and record.overrides.bio == "hello"


async def test_api_keys_hashed_and_rotated(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    key1 = await rt.repo.create_api_key(USER_ID)
    assert key1.startswith("sc_")
    assert await rt.repo.user_for_api_key(key1) == USER_ID
    key2 = await rt.repo.create_api_key(USER_ID)
    assert await rt.repo.user_for_api_key(key1) is None
    assert await rt.repo.user_for_api_key(key2) == USER_ID
    assert await rt.repo.user_for_api_key("sc_wrong") is None


async def test_kv_limits(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    assert await rt.repo.kv_set_many(USER_ID, {"location": "Taipei"}) == {"location": "Taipei"}
    with pytest.raises(RepoError):
        await rt.repo.kv_set_many(USER_ID, {"bad key!": "x"})
    with pytest.raises(RepoError):
        await rt.repo.kv_set_many(USER_ID, {"big": "x" * 30_001})
    with pytest.raises(RepoError) as exc:
        await rt.repo.kv_set_many(USER_ID, {f"k{i}": "v" for i in range(KV_MAX_KEYS)})
    assert exc.value.code == "kv_validation_failed" and "key limit (512)" in str(exc.value)
    with pytest.raises(RepoError):
        await rt.repo.kv_set_many(USER_ID, {"multibyte": "\u00e9" * 15_001})  # 30002 bytes
    await rt.repo.kv_set_many(USER_ID, {"multibyte": "\u00e9" * 15_000})  # exactly 30000 bytes
    assert await rt.repo.kv_delete(USER_ID, "location") is True
    assert await rt.repo.kv_delete(USER_ID, "multibyte") is True
    assert await rt.repo.kv_all(USER_ID) == {}


async def test_sessions_expire(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    token, csrf = await rt.repo.create_session(USER_ID, timedelta(days=1))
    session = await rt.repo.get_session(token)
    assert session and session.user_id == USER_ID and session.csrf_token == csrf
    expired, _ = await rt.repo.create_session(USER_ID, timedelta(seconds=-1))
    assert await rt.repo.get_session(expired) is None
    assert await rt.repo.purge_expired_sessions() == 1


async def test_delete_user_removes_everything(rt: Runtime) -> None:
    await rt.repo.upsert_login(USER_ID, sanitize_user(discord_user()), None)
    await rt.repo.kv_set_many(USER_ID, {"a": "b"})
    key = await rt.repo.create_api_key(USER_ID)
    token, _ = await rt.repo.create_session(USER_ID, timedelta(days=1))
    assert await rt.repo.delete_user(USER_ID) is True
    assert await rt.repo.get_user(USER_ID) is None
    assert await rt.repo.user_for_api_key(key) is None
    assert await rt.repo.get_session(token) is None
    assert await rt.repo.kv_all(USER_ID) == {}
