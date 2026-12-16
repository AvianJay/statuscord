"""A deliberately tiny, safe subset of Discord markdown for user bios.

Supported: ``**bold**``, ``*italic*`` / ``_italic_``, ``__underline__``, ``~~strike~~``,
`` `code` ``, ``||spoiler||``, custom emoji ``<:name:id>`` / ``<a:name:id>`` and HTTPS links.
No raw HTML or images by URL.

Safety model: the input is parsed into a small tree, and HTML is produced *only* from that tree:
text nodes are always escaped and every tag comes from a fixed list. Delimiters are matched
inside the substring they enclose, so the output is always well-formed (required for XHTML inside
SVG ``<foreignObject>``).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from markupsafe import Markup, escape

from ..models.customization import safe_link
from .text import clean

MAX_INPUT = 2000
MAX_DEPTH = 6
EMOJI_RE = re.compile(r"<(a?):([A-Za-z0-9_~]{1,32}):(\d{15,21})>")
URL_RE = re.compile(r"https://[^\s<>\"'`|\\^{}]+")
# Also used by the Discord text display renderer. Allow balanced parentheses in a URL path.
MARKDOWN_LINK = re.compile(
    r"\[(?P<label>[^\[\]<>\n\\]+)\]\((?P<target>(?:[^\s()]|\([^\s()]*\))+)\)"
    r"|<(?P<autolink>https://[^\s<>]+)>"
)
# Order matters: two-character delimiters first.
DELIMITERS: tuple[tuple[str, str], ...] = (
    ("**", "strong"),
    ("__", "u"),
    ("~~", "s"),
    ("||", "spoiler"),
    ("*", "em"),
    ("_", "em"),
)

ImageResolver = Callable[[str], str | None]


@dataclass(slots=True)
class Node:
    kind: str  # text | strong | em | u | s | spoiler | code | emoji | link
    text: str = ""
    children: list[Node] = field(default_factory=list)
    animated: bool = False
    ident: str = ""
    href: str = ""


def emoji_url(emoji_id: str, animated: bool, size: int = 48) -> str:
    return f"https://cdn.discordapp.com/emojis/{emoji_id}.{'gif' if animated else 'png'}?size={size}"


def _valid_link(url: str) -> bool:
    try:
        safe_link(url)
    except ValueError:
        return False
    return True


def _trim_url(url: str) -> str:
    # Trailing punctuation is almost never part of the link; balance parentheses.
    while url and url[-1] in ".,;:!?*_~":
        url = url[:-1]
    while url.endswith(")") and url.count("(") < url.count(")"):
        url = url[:-1]
    return url


def parse(text: str) -> list[Node]:
    source = clean(text, MAX_INPUT, multiline=True)
    return _parse(source, 0)


def _parse(text: str, depth: int) -> list[Node]:
    nodes: list[Node] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            nodes.append(Node("text", "".join(buffer)))
            buffer.clear()

    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] in "*_~|`\\<":
            buffer.append(text[i + 1])
            i += 2
            continue
        if ch == "`":
            end = text.find("`", i + 1)
            if end > i + 1:
                flush()
                nodes.append(Node("code", text[i + 1 : end]))
                i = end + 1
                continue
        if ch in "[<" and (link := MARKDOWN_LINK.match(text, i)):
            url = link["target"] or link["autolink"]
            if _valid_link(url):
                flush()
                nodes.append(Node("link", link["label"] or url, href=url))
                i = link.end()
                continue
        if ch == "<":
            m = EMOJI_RE.match(text, i)
            if m:
                flush()
                nodes.append(Node("emoji", m.group(2), animated=m.group(1) == "a", ident=m.group(3)))
                i = m.end()
                continue
        if ch == "h" and text.startswith("https://", i) and (i == 0 or not text[i - 1].isalnum()):
            m = URL_RE.match(text, i)
            if m:
                url = _trim_url(m.group(0))
                if len(url) > len("https://") and _valid_link(url):
                    flush()
                    nodes.append(Node("link", url, href=url))
                    i += len(url)
                    continue
        if depth < MAX_DEPTH and ch in "*_~|":
            matched = False
            for delim, kind in DELIMITERS:
                if not text.startswith(delim, i):
                    continue
                if delim == "_" and i > 0 and text[i - 1].isalnum():
                    continue  # snake_case words are not italic
                start = i + len(delim)
                end = _closing(text, delim, start)
                if end is None:
                    continue
                inner = text[start:end]
                if delim in ("*", "_") and (inner[0].isspace() or inner[-1].isspace()):
                    continue
                flush()
                nodes.append(Node(kind, children=_parse(inner, depth + 1)))
                i = end + len(delim)
                matched = True
                break
            if matched:
                continue
        buffer.append(ch)
        i += 1
    flush()
    return nodes


def _closing(text: str, delim: str, start: int) -> int | None:
    pos = start
    while True:
        end = text.find(delim, pos)
        if end < 0:
            return None
        if end == start:  # empty content
            return None
        if delim in ("*", "_") and text.startswith(delim * 2, end) and not text.startswith(delim * 3, end):
            # ``*a **b** c*``: skip over a double delimiter that belongs to a nested strong/underline.
            inner_end = text.find(delim * 2, end + 2)
            if inner_end < 0:
                return None
            pos = inner_end + 2
            continue
        if delim == "_" and end + 1 < len(text) and text[end + 1].isalnum():
            pos = end + 1
            continue
        return end


_TAGS = {"strong": "strong", "em": "em", "u": "u", "s": "s"}


def to_html(nodes: list[Node], resolve: ImageResolver | None = None) -> Markup:
    out: list[str] = []
    for node in nodes:
        if node.kind == "text":
            out.append(str(escape(node.text)))
        elif node.kind in _TAGS:
            tag = _TAGS[node.kind]
            out.append(f"<{tag}>{to_html(node.children, resolve)}</{tag}>")
        elif node.kind == "spoiler":
            out.append(f'<span class="sc-spoiler" title="Spoiler">{to_html(node.children, resolve)}</span>')
        elif node.kind == "code":
            out.append(f'<code class="sc-code">{escape(node.text)}</code>')
        elif node.kind == "emoji":
            url = emoji_url(node.ident, node.animated)
            src = resolve(url) if resolve else url
            label = f":{node.text}:"
            if src:
                out.append(
                    f'<img class="sc-emoji" src="{escape(src)}" alt="{escape(label)}" title="{escape(label)}"'
                    ' width="22" height="22" />'
                )
            else:
                out.append(str(escape(label)))
        elif node.kind == "link":
            out.append(
                f'<a class="sc-link" href="{escape(node.href)}" rel="noopener nofollow ugc" target="_blank">'
                f"{escape(node.text)}</a>"
            )
    return Markup("".join(out))  # noqa: S704 - fixed tag vocabulary, all text and attributes escaped


def render(text: str | None, resolve: ImageResolver | None = None) -> Markup:
    """Bio markdown to safe (X)HTML. ``resolve`` maps emoji URLs to the ``src`` to use."""
    if not text:
        return Markup("")
    return to_html(parse(text), resolve)


def image_urls(text: str | None) -> list[str]:
    """Every image URL :func:`render` would reference (for pre-fetching / inlining)."""
    if not text:
        return []
    urls: list[str] = []

    def walk(nodes: list[Node]) -> None:
        for node in nodes:
            if node.kind == "emoji":
                urls.append(emoji_url(node.ident, node.animated))
            walk(node.children)

    walk(parse(text))
    return urls


def plain_text(text: str | None) -> str:
    """Markdown stripped to plain text (Open Graph descriptions, alt text)."""
    if not text:
        return ""
    parts: list[str] = []

    def walk(nodes: list[Node]) -> None:
        for node in nodes:
            if node.kind in ("text", "code", "link"):
                parts.append(node.text)
            elif node.kind == "emoji":
                parts.append(f":{node.text}:")
            elif node.kind == "spoiler":
                parts.append("[spoiler]")
            else:
                walk(node.children)

    walk(parse(text))
    return "".join(parts)
