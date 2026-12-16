"""Discord CDN URL builders.

Templates follow Discord's "Image Formatting" documentation where documented. Patterns that
were only observed in the Discord client (badge icons, nameplates) are marked as such — they
may change without notice and must degrade gracefully.
"""

from __future__ import annotations

from urllib.parse import quote

DEFAULT_CDN = "https://cdn.discordapp.com"
MEDIA_PROXY = "https://media.discordapp.net"

ALLOWED_SIZES = (16, 20, 22, 24, 28, 32, 40, 44, 48, 56, 60, 64, 80, 96, 100, 128, 160, 240, 256,
                 300, 320, 480, 512, 600, 640, 1024, 1280, 1536, 2048, 3072, 4096)  # fmt: skip


def clamp_size(size: int) -> int:
    for allowed in ALLOWED_SIZES:
        if allowed >= size:
            return allowed
    return ALLOWED_SIZES[-1]


class Cdn:
    def __init__(self, base: str = DEFAULT_CDN) -> None:
        self.base = base.rstrip("/")

    # ---------------------------------------------------------------- users
    def avatar(
        self,
        user_id: str,
        avatar_hash: str | None,
        *,
        size: int = 256,
        animated: bool = True,
        discriminator: str | None = None,
    ) -> tuple[str, str, bool]:
        """Return ``(best_url, static_url, is_animated)`` for a user avatar."""
        if not avatar_hash:
            url = self.default_avatar(user_id, discriminator)
            return url, url, False
        size = clamp_size(size)
        is_animated = avatar_hash.startswith("a_")
        static = f"{self.base}/avatars/{user_id}/{avatar_hash}.png?size={size}"
        if is_animated and animated:
            return f"{self.base}/avatars/{user_id}/{avatar_hash}.gif?size={size}", static, True
        return static, static, False

    def default_avatar(self, user_id: str, discriminator: str | None = None) -> str:
        # Users on the new username system (discriminator "0") use (id >> 22) % 6,
        # legacy users use discriminator % 5.
        if discriminator and discriminator not in ("0", "0000"):
            index = int(discriminator) % 5
        else:
            index = (int(user_id) >> 22) % 6
        return f"{self.base}/embed/avatars/{index}.png"

    def banner(
        self, user_id: str, banner_hash: str | None, *, size: int = 600, animated: bool = True
    ) -> tuple[str, str, bool] | None:
        if not banner_hash:
            return None
        size = clamp_size(size)
        is_animated = banner_hash.startswith("a_")
        static = f"{self.base}/banners/{user_id}/{banner_hash}.png?size={size}"
        if is_animated and animated:
            return f"{self.base}/banners/{user_id}/{banner_hash}.gif?size={size}", static, True
        return static, static, False

    def avatar_decoration(self, asset: str, *, size: int = 160, animated: bool = True) -> str:
        # Documented: avatar-decoration-presets/{asset}.png (animated APNG by default, size ignored).
        # Undocumented but working: passthrough=false returns a static, resizable PNG.
        url = f"{self.base}/avatar-decoration-presets/{quote(asset)}.png?size={clamp_size(size)}"
        return url if animated else url + "&passthrough=false"

    def guild_tag_badge(self, guild_id: str, badge_hash: str, *, size: int = 32) -> str:
        # Documented "Guild Tag Badge" template. (The client's clan-badges/ path is an alias.)
        return f"{self.base}/guild-tag-badges/{guild_id}/{quote(badge_hash)}.png?size={clamp_size(size)}"

    def nameplate(self, asset: str) -> dict[str, str]:
        # Undocumented (docs PR #7783): assets/collectibles/{asset}{static.png|img.png|asset.webm}
        root = f"{self.base}/assets/collectibles/{asset}"
        if not root.endswith("/"):
            root += "/"
        return {"static": root + "static.png", "animated": root + "img.png", "video": root + "asset.webm"}

    def badge_icon(self, icon_hash: str) -> str:
        # Client-observed: badge-icons/{icon}.png
        return f"{self.base}/badge-icons/{quote(icon_hash)}.png"

    # ---------------------------------------------------------------- emoji & apps
    def emoji(self, emoji_id: str, *, animated: bool = False, size: int = 48) -> str:
        ext = "gif" if animated else "png"
        return f"{self.base}/emojis/{emoji_id}.{ext}?size={clamp_size(size)}"

    def app_asset(self, application_id: str, asset_id: str, *, size: int | None = None) -> str:
        url = f"{self.base}/app-assets/{application_id}/{asset_id}.png"
        return f"{url}?size={clamp_size(size)}" if size else url

    def app_icon(self, application_id: str, icon_hash: str, *, size: int = 64) -> str:
        return f"{self.base}/app-icons/{application_id}/{icon_hash}.png?size={clamp_size(size)}"

    def activity_image(self, key: str | None, application_id: str | None) -> str | None:
        """Resolve an activity asset key to a URL.

        Documented forms: application asset ids (snowflakes) and media-proxy keys ``mp:{path}``.
        ``spotify:``, ``twitch:`` and ``youtube:`` prefixes are long-standing client behaviour.
        Unknown formats return ``None`` (renderers then fall back to the application icon or nothing).
        """
        if not key:
            return None
        if key.startswith("mp:"):
            return f"{MEDIA_PROXY}/{key[3:]}"
        if key.startswith("spotify:"):
            return f"https://i.scdn.co/image/{key.split(':', 1)[1]}"
        if key.startswith("twitch:"):
            return f"https://static-cdn.jtvnw.net/previews-ttv/live_user_{key.split(':', 1)[1]}-640x360.jpg"
        if key.startswith("youtube:"):
            return f"https://i.ytimg.com/vi/{key.split(':', 1)[1]}/hqdefault_live.jpg"
        if key.isdigit() and application_id:
            return self.app_asset(application_id, key)
        return None
