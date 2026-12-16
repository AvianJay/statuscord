"""Request-local UI translations. Catalogs contain text only; markup lives in Jinja."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources
from typing import Any

from fastapi import Request
from markupsafe import Markup, escape

LANGUAGES = {"en": "English", "zh-TW": "繁體中文", "ja": "日本語"}
CATALOGS: dict[str, dict[str, str]] = {
    lang: json.loads(
        resources.files("statuscord.render").joinpath("locales", f"{lang}.json").read_text("utf-8")
    )
    for lang in LANGUAGES
}
COOKIE = "statuscord_lang"
_TAG = re.compile(r"(en|ja|zh)(?:-[a-z0-9]{1,8})*", re.ASCII)
_QUALITY = re.compile(r"q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?|\.\d{1,3})", re.ASCII | re.I)


@dataclass(frozen=True, slots=True)
class Translator:
    lang: str = "en"

    def message(self, key: str) -> str:
        return CATALOGS[self.lang].get(key, CATALOGS["en"][key])

    def __call__(self, key: str, **values: Any) -> str:
        return self.message(key).format(**values)

    def rich(self, key: str, **links: Markup) -> Markup:
        """Only pre-rendered Jinja links/strong tags can supply markup. Escape the catalog first."""
        return escape(self.message(key)).format(**links)


ENGLISH = Translator()


def supported(value: str | None) -> str | None:
    match = _TAG.fullmatch((value or "").strip().lower().replace("_", "-"))
    if not match:
        return None
    return "zh-TW" if match[1] == "zh" else match[1]


def negotiate(header: str) -> str:
    """Choose the highest positive weight, breaking ties in header order."""
    choice, best = "en", 0.0
    for token in header.split(","):
        tag, sep, weight = token.partition(";")
        lang = supported(tag)
        if not lang:
            continue
        quality = 1.0
        if sep:
            match = _QUALITY.fullmatch(weight.strip())
            if not match:
                continue
            quality = float(match[1])
        if quality > best:
            choice, best = lang, quality
    return choice


def page_language(request: Request) -> Translator:
    """Same order as the SPA. Only explicit switches in the browser write the preference."""
    return Translator(
        supported(request.query_params.get("lang"))
        or supported(request.cookies.get(COOKIE))
        or negotiate(request.headers.get("accept-language", ""))
    )


def image_language(request: Request) -> Translator:
    """Externally cached SVG/PNG URLs stay deterministic, independent of viewer cookies."""
    return Translator(supported(request.query_params.get("lang")) or "en")
