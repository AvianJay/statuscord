"""Turn equipped profile cosmetics into bounded, non-interactive card layers."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..discord.collectibles import artwork_url
from ..models.customization import Cosmetic, EffectLayer, FrameLayer


@dataclass(frozen=True, slots=True)
class FrameBox:
    width: int
    top: int
    side: int
    bottom: int

    @property
    def style(self) -> str:
        # Inset percentages use the canvas width; layer offsets use the inner card width.
        inner = self.width - 2 * self.side
        margin = " ".join(f"{100 * n / self.width:.5f}%" for n in (self.top, self.side, self.bottom))
        return (
            f"width:{self.width}px;--sc-inset:{margin};--sc-side:{100 * self.side / inner:.5f}%;"
            f"--sc-top:{100 * self.top / inner:.5f}%;--sc-bottom:{100 * self.bottom / inner:.5f}%"
        )


def _effect_style(layer: EffectLayer) -> str:
    pos = layer.position
    x, y = (pos.x or 0, pos.y or 0) if pos else (0, 0)
    style = f"left:{max(-512, min(x, 512)):g}px;top:{max(-512, min(y, 512)):g}px"
    start = min(layer.start or 0, 120_000)
    duration = min(layer.duration or 0, 120_000)
    delay = min(layer.loop_delay or 0, 120_000) if layer.loop else 0
    if duration and (not layer.loop or delay):
        cycle = duration + delay
        active = f"{100 * duration / cycle:.4f}%"
        repeats = "infinite" if layer.loop else "1"
        style += f";animation:sc-play {cycle:g}ms step-end {start:g}ms {repeats} forwards"
        if delay:
            style += f";animation-timing-function:linear(0 0%,0 {active},1 {active},1 100%)"
    elif start:
        style += f";animation:sc-start 1ms {start:g}ms forwards"
    else:
        style += ";opacity:1"
    return style


@dataclass(slots=True)
class ProfileArt:
    frame: Cosmetic | None = None
    pieces: list[tuple[FrameLayer, str]] = field(default_factory=list)
    effects: list[tuple[str, str]] = field(default_factory=list)
    still: str | None = None
    reduced_motion: str | None = None

    def box(self, width: float) -> FrameBox | None:
        if not self.frame or not self.pieces:
            return None
        scale = width / max(1, self.frame.inner_width or 1200)
        top = math.ceil(min(width / 2, scale * (self.frame.overflow_top or 0)))
        bottom = math.ceil(min(width / 2, scale * (self.frame.overflow_bottom or 0)))
        side = math.ceil(min(width / 4, scale * (self.frame.overflow_horizontal or 0)))
        return FrameBox(int(width) + 2 * side, top, side, bottom)

    def urls(self, animate: bool) -> list[str]:
        urls = [url for _, url in self.pieces]
        if animate and self.effects:
            urls.extend(url for url, _ in self.effects)
            if fallback := self.reduced_motion or self.still:
                urls.append(fallback)
        elif self.still:
            urls.append(self.still)
        elif self.effects:
            urls.append(self.effects[0][0])
        return urls


def profile_art(items: list[Cosmetic]) -> ProfileArt:
    art = ProfileArt()
    for item in items:
        if item.type == "profile_frame" and not art.frame:
            art.frame = item
            art.pieces = [
                (layer, url) for layer in item.layers or [] if (url := artwork_url(item.sku_id, layer.src))
            ]
        if item.type == "profile_effect" and not (art.effects or art.still):
            still = item.static_frame_src or (item.still.src if item.still else item.reduced_motion_src)
            art.still = artwork_url(item.sku_id, still) if still else None
            if item.reduced_motion_src:
                art.reduced_motion = artwork_url(item.sku_id, item.reduced_motion_src)
            layers = sorted(item.effects or [], key=lambda layer: layer.z_index or 0)
            art.effects = [
                (url, _effect_style(layer))
                for layer in layers
                if (url := artwork_url(item.sku_id, layer.src))
            ]
    return art
