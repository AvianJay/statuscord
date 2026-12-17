"""SVG building blocks shared by the HTML/SVG card templates.

Everything returned here is :class:`markupsafe.Markup`; every dynamic value is escaped. All inline
``<svg>`` elements carry an explicit ``xmlns`` so they stay SVG when the card is embedded as
XHTML inside an SVG ``<foreignObject>``.
"""

from __future__ import annotations

from markupsafe import Markup, escape

from ..assets.icons import PLATFORM_ICONS, status_shape

SVG_NS = "http://www.w3.org/2000/svg"

# Own artwork (GPL-3.0-or-later), 24x24 grid.
_ICONS: dict[str, str] = {
    "link": '<path d="M14 3h7v7h-2V6.41l-8.29 8.3-1.42-1.42L17.59 5H14V3Z"/>'
            '<path d="M5 5h6v2H6v11h11v-5h2v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z"/>',
    "clock": '<path fill-rule="evenodd" d="M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm1-15h-2v6.2l4.9 2.9 '
             '1-1.7-3.9-2.3V7Z"/>',
    "calendar": '<path fill-rule="evenodd" d="M7 2h2v2h6V2h2v2h2a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H5a2 2 0 0 '
                '1-2-2V6a2 2 0 0 1 2-2h2V2Zm12 8H5v9h14v-9Z"/>',
}  # fmt: skip


def _shape_rect(shape: str) -> str:
    rx = {"circle": 50, "rounded": 20, "square": 0}.get(shape, 50)
    return f'<rect width="100" height="100" rx="{rx}" fill="#fff"/>'


def _status_cut(mobile: bool) -> str:
    """The hole the status indicator sits in (100x100 avatar units), drawn black inside a mask."""
    if mobile:
        return '<rect x="67.5" y="57.5" width="35" height="45" rx="10" fill="#000"/>'
    return '<circle cx="85" cy="85" r="17.5" fill="#000"/>'


def mask_id(shape: str, mobile: bool, with_status: bool) -> str:
    # Deterministic: identical ids always describe identical geometry, so duplicates are harmless.
    return f"sc-mask-{shape}-{'m' if mobile else 'r'}{'s' if with_status else 'n'}"


def avatar_svg(
    sources: list[tuple[str, str]],
    *,
    shape: str = "circle",
    mobile: bool = False,
    with_status: bool = True,
    label: str = "",
) -> Markup:
    """Masked avatar. ``sources`` is ``[(src, css_class), ...]`` (animated + still variants)."""
    mid = escape(mask_id(shape, mobile, with_status))
    cut = _status_cut(mobile) if with_status else ""
    images = "".join(
        f'<image class="{escape(cls or "sc-avatar-img")}" href="{escape(src)}" x="0" y="0" '
        f'width="100" height="100" preserveAspectRatio="xMidYMid slice"/>'
        for src, cls in sources
    )
    return Markup(  # noqa: S704 - label, mask id and image attributes escaped above/below
        f'<svg xmlns="{SVG_NS}" class="sc-avatar" viewBox="0 0 100 100" '
        f'role="img" aria-label="{escape(label)}">'
        f'<defs><mask id="{mid}" maskContentUnits="userSpaceOnUse">{_shape_rect(shape)}{cut}</mask></defs>'
        f'<g mask="url(#{mid})"><rect class="sc-avatar-bg" width="100" height="100"/>{images}</g></svg>'
    )


def decoration_svg(
    sources: list[tuple[str, str]], *, mobile: bool = False, with_status: bool = True
) -> Markup:
    """Avatar decoration, 120% of the avatar box, with the status indicator's hole cut out like Discord's.

    The viewBox keeps the avatar's 0-100 coordinates, so the hole matches :func:`avatar_svg` exactly.
    ``sources`` is ``[(src, css_class), ...]`` (animated + still variants).
    """
    images = "".join(
        f'<image class="{escape(cls or "sc-deco-img")}" href="{escape(src)}" x="-10" y="-10" '
        f'width="120" height="120" preserveAspectRatio="xMidYMid meet"/>'
        for src, cls in sources
        if src
    )
    if not images:
        return Markup("")
    body = images
    defs = ""
    if with_status:
        mid = f"sc-deco-mask-{'m' if mobile else 'r'}"  # deterministic, like mask_id()
        defs = (
            f'<defs><mask id="{mid}" maskUnits="userSpaceOnUse" x="-10" y="-10" width="120" height="120">'
            f'<rect x="-10" y="-10" width="120" height="120" fill="#fff"/>{_status_cut(mobile)}</mask></defs>'
        )
        body = f'<g mask="url(#{mid})">{images}</g>'
    return Markup(  # noqa: S704 - escaped image attributes plus fixed geometry
        f'<svg xmlns="{SVG_NS}" class="sc-deco" viewBox="-10 -10 120 120" aria-hidden="true">'
        f"{defs}{body}</svg>"
    )


def status_layer(status: str, *, mobile: bool = False, label: str = "") -> Markup:
    """The status indicator drawn over the avatar's cut-out (same 100x100 box as the avatar)."""
    if mobile:
        phone = PLATFORM_ICONS["mobile"]
        shape = (
            f'<svg x="72" y="67" width="26" height="26" viewBox="{phone.view_box}">'
            f"{phone.path_markup()}</svg>"
        )
    else:
        shape = f'<g transform="translate(75 75) scale(1.25)">{status_shape(status)}</g>'
    return Markup(  # noqa: S704 - escaped text plus registered geometry
        f'<svg xmlns="{SVG_NS}" class="sc-status-layer sc-st--{escape(status)}" viewBox="0 0 100 100" '
        f'fill="currentColor" role="img" aria-label="{escape(label)}">'
        f"<title>{escape(label)}</title>{shape}</svg>"
    )


def status_dot(status: str, *, css_class: str = "sc-status-dot") -> Markup:
    return Markup(  # noqa: S704 - escaped classes plus registered geometry
        f'<svg xmlns="{SVG_NS}" class="{escape(css_class)} sc-st--{escape(status)}" viewBox="0 0 16 16" '
        f'fill="currentColor" aria-hidden="true">{status_shape(status)}</svg>'
    )


def platform_icon(platform: str, status: str, label: str) -> Markup:
    icon = PLATFORM_ICONS.get(platform)
    if icon is None:
        return Markup("")
    return Markup(  # noqa: S704 - escaped label/status plus registered geometry
        f'<span class="sc-platform sc-st--{escape(status)}" title="{escape(label)}">'
        f'<svg xmlns="{SVG_NS}" viewBox="{icon.view_box}" fill="currentColor" role="img" '
        f'aria-label="{escape(label)}">{icon.path_markup()}</svg></span>'
    )


def icon(name: str) -> Markup:
    if name == "gamepad":
        pad = PLATFORM_ICONS["embedded"]
        view_box, inner = pad.view_box, pad.path_markup()
    else:
        view_box, inner = "0 0 24 24", _ICONS[name]
    return Markup(  # noqa: S704 - registered artwork only
        f'<svg xmlns="{SVG_NS}" viewBox="{view_box}" fill="currentColor" aria-hidden="true">{inner}</svg>'
    )
