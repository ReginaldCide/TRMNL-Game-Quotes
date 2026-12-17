"""Fetch Wikiquote pages (with a local cache) and collect quote candidates."""

import argparse
import json
import os
import time
from pathlib import Path

import requests
import yaml

from tools.extract import extract, split_sections
from tools.wikitext import heading_year, slug

API_URL = "https://en.wikiquote.org/w/api.php"

SOURCES = Path("sources/games.yaml")
CACHE_DIR = Path("cache")
CANDIDATES = Path("review/candidates.json")


class FetchError(Exception):
    pass


def user_agent() -> str:
    contact = os.environ.get("WIKIQUOTE_CONTACT")
    if not contact:
        raise FetchError("Set WIKIQUOTE_CONTACT to an email or URL")
    return "trmnl-game-quotes/0.1 (" + contact + ")"


def fetch_page(title, session, cache_dir, refresh=False, sleep=time.sleep) -> dict:
    cache_dir = Path(cache_dir)
    cache_file = cache_dir / f"{slug(title)}.json"
    if cache_file.exists() and not refresh:
        return json.loads(cache_file.read_text(encoding="utf-8"))

    params = {
        "action": "parse",
        "page": title,
        "prop": "wikitext|categories|revid",
        "format": "json",
        "formatversion": 2,
        "redirects": 1,
    }
    response = session.get(
        API_URL,
        params=params,
        headers={"User-Agent": user_agent()},
        timeout=30,
    )
    if response.status_code != 200:
        raise FetchError(f"HTTP {response.status_code} fetching {title!r}")
    data = response.json()
    if "error" in data:
        code = data["error"].get("code", "unknown")
        raise FetchError(f"API error for {title!r}: {code}")
    parse = data.get("parse")
    if not parse:
        raise FetchError(f"Unexpected response for {title!r}")

    page = {
        "title": parse["title"],
        "revid": parse["revid"],
        "categories": [c["category"] for c in parse.get("categories", [])],
        "wikitext": parse["wikitext"],
    }
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")
    sleep(1.0)
    return page


def merge_candidates(existing: dict, new: list) -> dict:
    merged = dict(existing)
    for candidate in new:
        merged[candidate["id"]] = candidate
    return merged


def _load_sources(path: Path) -> list:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("games", [])
    return data or []


def _has_year_headings(page: dict) -> bool:
    return any(
        heading_year(heading) is not None
        for heading, _ in split_sections(page["wikitext"])
    )


def collect(sources, session, cache_dir, refresh=False, print_fn=print, sleep=time.sleep) -> list:
    """Fetch each source page once and extract candidates, warning on empty sources."""
    pages = {}
    warned = set()
    out = []
    for source in sources:
        title = source["page"]
        if title not in pages:
            pages[title] = fetch_page(title, session, cache_dir, refresh=refresh, sleep=sleep)
        if (title not in warned and not source.get("section")
                and _has_year_headings(pages[title])):
            warned.add(title)
            print_fn(
                f'Warning: {title} looks like a series page. Set "section" for '
                f"{source['game']} in sources/games.yaml."
            )
        found = extract(pages[title], source)
        if not found:
            section = source.get("section")
            detail = f'page "{title}"' + (f', section "{section}"' if section else "")
            print_fn(
                f"Warning: no quotes found for {source['game']} ({detail}). "
                "Check the section heading on Wikiquote."
            )
        out.extend(found)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fetch Wikiquote pages and collect candidates.")
    parser.add_argument("--refresh", action="store_true", help="ignore the cache")
    args = parser.parse_args(argv)

    sources = _load_sources(SOURCES)
    session = requests.Session()
    try:
        new = collect(sources, session, CACHE_DIR, refresh=args.refresh)
    except FetchError as err:
        print(f"Error: {err}")
        return 1

    existing = {}
    if CANDIDATES.exists():
        existing = json.loads(CANDIDATES.read_text(encoding="utf-8"))

    merged = merge_candidates(existing, new)
    added = len(merged) - len(existing)

    CANDIDATES.parent.mkdir(parents=True, exist_ok=True)
    ordered = {key: merged[key] for key in sorted(merged)}
    CANDIDATES.write_text(
        json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{added} candidates added ({len(merged)} total)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
