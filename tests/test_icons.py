"""Platform/status icon registry: default set is license-clean, local icon sets can override it."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from statuscord.assets import icons
from statuscord.assets.icons import PLATFORM_ICONS, STATUS_COLORS, load_icon_set, platform_svg, status_svg


@pytest.fixture
def restore_icons():
    saved = dict(PLATFORM_ICONS)
    yield
    PLATFORM_ICONS.clear()
    PLATFORM_ICONS.update(saved)


def test_default_platform_icons_are_apache_licensed():
    assert set(PLATFORM_ICONS) == {"desktop", "mobile", "web", "embedded", "vr"}
    for icon in PLATFORM_ICONS.values():
        assert icon.license.startswith("Apache-2.0"), icon.id
        assert "discord" not in icon.source.lower(), icon.id


@pytest.mark.parametrize("platform", sorted(PLATFORM_ICONS))
@pytest.mark.parametrize("status", ["online", "idle", "dnd", "offline"])
def test_platform_svg_is_well_formed_and_colored(platform, status):
    svg = platform_svg(platform, status, size=24)
    root = ET.fromstring(svg)  # noqa: S314 - locally generated test output
    assert root.get("fill") == STATUS_COLORS[status]
    assert root.get("width") == "24"


@pytest.mark.parametrize("status", ["online", "idle", "dnd", "offline", "streaming", "bogus"])
def test_status_svg_is_well_formed(status):
    ET.fromstring(status_svg(status))  # noqa: S314 - locally generated test output


def test_svg_color_is_escaped():
    svg = PLATFORM_ICONS["web"].svg('red" onload="x')
    assert 'onload="x"' not in svg
    ET.fromstring(svg)  # noqa: S314 - locally generated test output


def test_load_icon_set_overrides(tmp_path, restore_icons):
    path = tmp_path / "set.json"
    path.write_text(
        json.dumps(
            {
                "icons": {
                    "vr": {
                        "view_box": "0 0 24 24",
                        "original_view_box": "0 4 24 16",
                        "license": "local",
                        "paths": [
                            {"d": "M1 1h2v2H1Z"},
                            {"d": "M4 4h2v2H4Z", "fill_rule": "evenodd", "clip_rule": "evenodd"},
                        ],
                    },
                    "unknown": {"view_box": "0 0 1 1", "paths": [{"d": "M0 0Z"}]},
                }
            }
        ),
        encoding="utf-8",
    )
    assert load_icon_set(path) == ["vr"]
    vr = icons.PLATFORM_ICONS["vr"]
    assert vr.original_view_box == "0 4 24 16" and vr.license == "local"
    svg = vr.svg("#fff")
    assert 'fill-rule="evenodd"' in svg and 'clip-rule="evenodd"' in svg


@pytest.mark.parametrize(
    "spec",
    [
        {"view_box": "0 0 24 24", "paths": [{"d": "M0 0<script>"}]},
        {"view_box": '0 0 24 24" onload="x', "paths": [{"d": "M0 0Z"}]},
        {"view_box": "0 0 24 24", "paths": []},
        {"view_box": "0 0 24 24", "paths": [{"d": "M0 0Z", "fill_rule": 'evenodd" onload="x'}]},
    ],
)
def test_load_icon_set_rejects_unsafe_markup(tmp_path, restore_icons, spec):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"icons": {"web": spec}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_icon_set(path)
