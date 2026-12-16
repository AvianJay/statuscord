from core_helpers import gateway_presence
from statuscord.discord.cdn import Cdn
from statuscord.discord.normalize import normalize_presence
from statuscord.models import Status, Visibility
from statuscord.privacy.visibility import filter_kv, filter_presence

cdn = Cdn()


def _presence():
    return normalize_presence(gateway_presence(), cdn)


def test_default_visibility_keeps_everything() -> None:
    p = filter_presence(_presence(), Visibility())
    assert len(p.activities) == 3 and p.spotify is not None and p.custom_status is not None


def test_hidden_status_looks_offline() -> None:
    p = filter_presence(_presence(), Visibility(status=False))
    assert p.status == Status.OFFLINE and p.platforms == {} and p.activities == [] and p.spotify is None


def test_hide_platforms_only() -> None:
    p = filter_presence(_presence(), Visibility(platforms=False))
    assert p.platforms == {} and p.status == Status.ONLINE


def test_hide_activity_details_also_filters_raw() -> None:
    p = filter_presence(_presence(), Visibility(activity_details=False))
    vscode = next(a for a in p.activities if a.name == "Visual Studio Code")
    assert vscode.details is None and vscode.state is None and vscode.large_image is None
    assert vscode.raw is not None
    assert "details" not in vscode.raw and "state" not in vscode.raw and "assets" not in vscode.raw
    # Spotify and custom status are governed by their own switches.
    assert p.spotify is not None and p.custom_status is not None


def test_hide_timestamps() -> None:
    p = filter_presence(_presence(), Visibility(activity_timestamps=False))
    assert all(a.timestamps is None and a.created_at is None for a in p.activities)
    assert all("timestamps" not in (a.raw or {}) for a in p.activities)
    assert p.spotify is not None and p.spotify.timestamps is None


def test_hide_spotify_and_custom_status() -> None:
    p = filter_presence(_presence(), Visibility(spotify=False, custom_status=False))
    assert p.spotify is None and p.custom_status is None
    assert [a.name for a in p.activities] == ["Visual Studio Code"]


def test_hidden_application_and_names() -> None:
    p = filter_presence(_presence(), Visibility(hidden_application_ids=["383226320970055681"]))
    assert "Visual Studio Code" not in [a.name for a in p.activities]
    p = filter_presence(_presence(), Visibility(hidden_activity_names=["visual studio CODE"]))
    assert "Visual Studio Code" not in [a.name for a in p.activities]


def test_hide_all_activities_keeps_spotify_when_allowed() -> None:
    p = filter_presence(_presence(), Visibility(activities=False))
    assert [a.name for a in p.activities] == ["Custom Status", "Spotify"]


def test_kv_visibility() -> None:
    assert filter_kv({"a": "b"}, Visibility(kv=False)) == {}
    assert filter_kv({"a": "b"}, Visibility()) == {"a": "b"}


def test_badge_claims_cannot_introduce_flag_badges() -> None:
    from statuscord.assets.badges import BadgeCatalog
    from statuscord.models.customization import BadgeClaim

    catalog = BadgeCatalog.default()
    staff = next(d for d in catalog.flags.values() if d.id == "staff")
    claims = [
        BadgeClaim(id="staff", name="Discord Staff"),
        BadgeClaim(id="totally_custom", name="Discord Staff", icon=staff.icon_hash),
        BadgeClaim(id="employee", name="D i s c o r d  S t a f f"),
        BadgeClaim(id="other", simple_icon=f"https://cdn.discordapp.com/badge-icons/{staff.icon_hash}.png"),
        BadgeClaim(id=catalog.premium_def.id, name="Nitro"),
        BadgeClaim(id="quest_completed", name="Completed a Quest"),
    ]
    assert [b.id for b in catalog.with_claims([], claims)] == ["quest_completed"]
    owned = catalog.from_public_flags(1 << next(bit for bit, d in catalog.flags.items() if d.id == "staff"))
    merged = catalog.with_claims(owned, claims[:1])
    assert merged[0].verified and merged[0].reported is not None
