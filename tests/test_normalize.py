from core_helpers import USER_ID, discord_user, gateway_presence
from statuscord.discord.cdn import Cdn
from statuscord.discord.normalize import (
    normalize_client_status,
    normalize_presence,
    normalize_user,
    sanitize_user,
)
from statuscord.models import ActivityType, Status

cdn = Cdn()


def test_presence_basic_fields() -> None:
    p = normalize_presence(gateway_presence(), cdn)
    assert p.status == Status.ONLINE
    assert p.platforms == {"desktop": Status.ONLINE, "mobile": Status.IDLE}
    assert [a.type for a in p.activities] == [
        ActivityType.CUSTOM,
        ActivityType.LISTENING,
        ActivityType.PLAYING,
    ]
    assert p.custom_status is not None and p.custom_status.text == "building statuscord"
    assert p.custom_status.emoji is not None and p.custom_status.emoji.name == "🛠️"
    assert p.custom_status.emoji.url is None  # unicode emoji has no CDN URL


def test_each_platform_keeps_its_own_status_and_unknown_keys_survive() -> None:
    raw = {
        "desktop": "dnd",
        "mobile": "online",
        "web": "idle",
        "embedded": "online",
        "vr": "idle",
        "Bad Key!": "online",
        "desktop2": "offline",
    }
    platforms = normalize_client_status(raw)
    assert platforms == {
        "desktop": Status.DND,
        "mobile": Status.ONLINE,
        "web": Status.IDLE,
        "embedded": Status.ONLINE,
        "vr": Status.IDLE,
    }


def test_offline_presence_drops_platforms_and_activities() -> None:
    p = normalize_presence(gateway_presence(status="offline"), cdn)
    assert p.status == Status.OFFLINE and p.platforms == {} and p.activities == [] and p.spotify is None


def test_invisible_is_offline() -> None:
    assert Status.parse("invisible") == Status.OFFLINE
    assert Status.parse("garbage") == Status.OFFLINE


def test_spotify_extraction() -> None:
    p = normalize_presence(gateway_presence(), cdn)
    s = p.spotify
    assert s is not None
    assert s.track_id == "3kxfsdsCpFgN412fpnW85Y"
    assert s.song == "Let Go"
    assert s.artists == ["Ark Patrol", "Veronika Redd"]
    assert s.album_art_url == "https://i.scdn.co/image/ab67616d0000b27364840a7d2a7dfd8d9b08b7dc"
    assert s.duration_ms == 248000
    assert s.track_url == "https://open.spotify.com/track/3kxfsdsCpFgN412fpnW85Y"


def test_activity_images_resolve() -> None:
    p = normalize_presence(gateway_presence(), cdn)
    vscode = p.activities[2]
    assert vscode.large_image is not None
    assert (
        vscode.large_image.url
        == "https://cdn.discordapp.com/app-assets/383226320970055681/565944799468945408.png"
    )
    assert cdn.activity_image("mp:external/abc/https/example.com/x.png", None) == (
        "https://media.discordapp.net/external/abc/https/example.com/x.png"
    )
    assert cdn.activity_image("unknown:thing", "1") is None
    assert cdn.activity_image("https://evil.example/x.png", "1") is None


def test_secrets_never_kept_in_raw_activity() -> None:
    p = normalize_presence(gateway_presence(), cdn)
    assert all("secrets" not in (a.raw or {}) for a in p.activities)
    assert p.activities[2].raw is not None and p.activities[2].raw["details"] == "Editing presence.py"


def test_malformed_activity_fields_are_ignored() -> None:
    raw = {
        "user": {"id": USER_ID},
        "status": "online",
        "client_status": "nope",
        "activities": [
            {
                "type": "x",
                "name": 5,
                "timestamps": "bad",
                "assets": [],
                "party": {"size": "1/2"},
                "buttons": [{"label": "Join", "url": "https://x"}, 3],
                "url": "javascript:alert(1)",
            },
            "not-a-dict",
        ],
    }
    p = normalize_presence(raw, cdn)
    assert len(p.activities) == 1
    a = p.activities[0]
    assert a.name == "5" and a.timestamps is None and a.url is None and a.buttons == ["Join"]
    assert p.platforms == {}


def test_user_sanitization_drops_private_fields() -> None:
    clean = sanitize_user(discord_user())
    assert "email" not in clean and "mfa_enabled" not in clean and "verified" not in clean
    user = normalize_user(discord_user())
    assert user.display_name == "Phineas"
    assert user.primary_guild and user.primary_guild["tag"] == "SC"
    assert "email" not in user.raw


def test_default_avatar_index() -> None:
    assert cdn.default_avatar(USER_ID).startswith("https://cdn.discordapp.com/embed/avatars/")
    best, static, animated = cdn.avatar(USER_ID, "a_123")
    assert animated and best.endswith(".gif?size=256") and static.endswith(".png?size=256")
