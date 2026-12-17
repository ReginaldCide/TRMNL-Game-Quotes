"""Markup cleaning and small text helpers for Wikiquote wikitext."""

import html
import re

_REF = re.compile(r"<ref[^>]*?(?:/>|>.*?</ref>)", re.DOTALL | re.IGNORECASE)
_WP_TEMPLATE = re.compile(r"\{\{\s*w\s*\|([^{}|]*)(?:\|([^{}]*))?\}\}", re.IGNORECASE)
_EXT_LINK = re.compile(r"\[https?://[^\s\]]*(?:\s+([^\]]*))?\]")
_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_PAGENAME = re.compile(r"\{\{\s*(?:FULL|BASE|SUB)?PAGENAME\s*\}\}")
_PIPE_LINK = re.compile(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]")
_PLAIN_LINK = re.compile(r"\[\[([^\[\]]*)\]\]")
_STAGE_ITALIC = re.compile(r"''\[[^\[\]]*\]''")
_STAGE_BARE = re.compile(r"\[[^\[\]]*\]")
_BOLD_ITALIC = re.compile(r"'{2,}")
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_HEADING_YEAR = re.compile(r"\((\d{4})\)")
_CATEGORY_YEAR = re.compile(r"^(\d{4})[_ ]video[_ ]games$", re.IGNORECASE)


def clean(text: str, page_title: str | None = None) -> str:
    """Strip wikitext markup from a quote, keeping its visible words.

    With page_title, {{PAGENAME}} becomes that title instead of vanishing.
    """
    text = _REF.sub("", text)
    if page_title:
        text = _PAGENAME.sub(lambda _: page_title, text)
    text = _WP_TEMPLATE.sub(lambda m: m.group(2) or m.group(1), text)
    text = _EXT_LINK.sub(lambda m: m.group(1) or "", text)
    text = _TEMPLATE.sub("", text)
    # Links first, so [[Xen]] is not mistaken for a bare [...] stage direction.
    text = _PIPE_LINK.sub(r"\1", text)
    text = _PLAIN_LINK.sub(r"\1", text)
    text = _STAGE_ITALIC.sub("", text)
    text = _STAGE_BARE.sub("", text)
    text = _BOLD_ITALIC.sub("", text)
    text = _TAG.sub("", text)
    text = html.unescape(text)
    return _SPACE.sub(" ", text).strip()


def slug(text: str) -> str:
    """Lowercase id: runs of non-alphanumerics become '_', edges stripped."""
    return _NON_ALNUM.sub("_", text.lower()).strip("_")


def heading_year(heading: str) -> int | None:
    """Year in a section heading such as 'Half-Life 2 (2004)'."""
    match = _HEADING_YEAR.search(heading)
    return int(match.group(1)) if match else None


def category_year(categories: list[str]) -> int | None:
    """Earliest year among '<year> video games' categories, if any."""
    years = [
        int(match.group(1))
        for name in categories
        if (match := _CATEGORY_YEAR.match(name))
    ]
    return min(years) if years else None
