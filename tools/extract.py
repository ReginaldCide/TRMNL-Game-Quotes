"""Turn a Wikiquote page (wikitext plus metadata) into quote candidates."""

import hashlib
import re

from tools.wikitext import category_year, clean, heading_year, slug

SKIP_HEADINGS = {
    "dialogue", "external links", "see also", "cast", "taglines", "references",
}

_HEADING = re.compile(r"^==([^=].*?)==[ \t]*$", re.MULTILINE)
_HR = re.compile(r"<hr[^>]*>", re.IGNORECASE)
_SPEAKER_LINE = re.compile(r"^:\s*'''(.+?)(?::\s*'''|'''\s*:)\s*(.*)$")
_CONTINUATION = re.compile(r"^:(?!\s*''')\s*(.*)$")
_BULLET = re.compile(r"^\*\s*(.*)$")
_BULLET_SPEAKER = re.compile(r"^'''(.+?)'''\s*:\s*(.*)$")


def split_sections(wikitext: str) -> list[tuple[str, str]]:
    """Split on level-2 headings. Text before the first has heading ''."""
    sections = []
    pos = 0
    heading = ""
    for match in _HEADING.finditer(wikitext):
        sections.append((heading, wikitext[pos:match.start()]))
        heading = clean(match.group(1))
        pos = match.end()
    sections.append((heading, wikitext[pos:]))
    return sections


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _candidates(body: str, heading: str, unnamed_speaker):
    """Yield (speaker, raw_text) pairs from one section body."""
    lines = [
        line for line in body.splitlines()
        if not line.lstrip().startswith("[[File:")
    ]
    for group in _HR.split("\n".join(lines)):
        found = []
        current = None
        speakers = set()
        for line in group.splitlines():
            line = line.strip()
            if not line or line.startswith(("::", "**")):
                continue
            bullet = _BULLET.match(line)
            if bullet:
                text = bullet.group(1)
                named = _BULLET_SPEAKER.match(text)
                if named:
                    found.append((clean(named.group(1)), named.group(2)))
                else:
                    found.append((unnamed_speaker, text))
                continue
            spoken = _SPEAKER_LINE.match(line)
            if spoken:
                current = clean(spoken.group(1))
                speakers.add(current)
                found.append((current, spoken.group(2)))
                continue
            more = _CONTINUATION.match(line)
            if more and current is not None:
                found.append((current, more.group(1)))
        if len(speakers) > 1:
            continue
        yield from found


def extract(page: dict, source: dict, max_len: int = 180) -> list[dict]:
    wanted = source.get("section")
    section_mode = wanted is not None
    game_id = slug(source["game"])
    page_year = category_year(page.get("categories", []))
    out = []
    for heading, body in split_sections(page["wikitext"]):
        if heading == "" or heading.lower() in SKIP_HEADINGS:
            continue
        if section_mode and heading != wanted:
            continue
        year = heading_year(heading)
        if year is None and not section_mode:
            year = page_year
        if source.get("year") is not None:
            year = source["year"]
        # Unnamed bullets take a character heading as speaker. Under a section
        # or a year-bearing game heading they have no known speaker.
        unnamed = None if (section_mode or heading_year(heading) is not None) else heading
        for speaker, raw in _candidates(body, heading, unnamed):
            text = clean(raw)
            if not text or len(text) > max_len:
                continue
            flags = []
            if not speaker:
                speaker = None
                flags.append("no_speaker")
            if year is None:
                flags.append("no_year")
            digest = hashlib.sha1(f"{game_id}|{_norm(text)}".encode("utf-8"))
            out.append({
                "id": digest.hexdigest()[:10],
                "text": text,
                "speaker": speaker,
                "game": source["game"],
                "game_id": game_id,
                "series": source["series"],
                "series_id": slug(source["series"]),
                "year": year,
                "art": source["art"],
                "source_url": f"https://en.wikiquote.org/w/index.php?oldid={page['revid']}",
                "flags": flags,
            })
    return out
