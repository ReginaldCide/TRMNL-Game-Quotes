"""Turn a Wikiquote page (wikitext plus metadata) into quote candidates."""

import hashlib
import re

from tools.wikitext import category_year, clean, heading_year, slug

SKIP_HEADINGS = {
    "dialogue", "external links", "see also", "cast", "taglines", "references",
}

_HEADING = re.compile(r"^==([^=].*?)==[ \t]*$", re.MULTILINE)
# Quote groups are separated by <hr> or the {{line}} template.
_SEPARATOR = re.compile(r"<hr[^>]*>|\{\{\s*line\s*\}\}", re.IGNORECASE)
# '''Name''': text  or  '''Name:''' text
_NAMED = r"'''(.+?)(?::\s*'''|'''\s*:)\s*(.*)$"
_SPEAKER_LINE = re.compile(r"^:\s*" + _NAMED)
_CONTINUATION = re.compile(r"^:(?!\s*''')\s*(.*)$")
_BULLET = re.compile(r"^\*\s*(.*)$")
_BULLET_SPEAKER = re.compile(r"^" + _NAMED)
# "** '''Name'''" under a quote names its speaker; anything after it is ignored.
_ATTRIBUTION = re.compile(r"^\*\*\s*'''([^']+?)'''")

MAX_LEN = 220
# In a dialogue between several speakers, a line other than the first is kept
# only if it has at least this many words, so that it can stand on its own.
STANDALONE_WORDS = 5


def split_sections(wikitext: str, title: str | None = None) -> list[tuple[str, str]]:
    """Split on level-2 headings. Text before the first has heading ''.

    title fills in {{PAGENAME}} in headings.
    """
    sections = []
    pos = 0
    heading = ""
    for match in _HEADING.finditer(wikitext):
        sections.append((heading, wikitext[pos:match.start()]))
        heading = clean(match.group(1), page_title=title)
        pos = match.end()
    sections.append((heading, wikitext[pos:]))
    return sections


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _candidates(body: str, heading: str, unnamed_speaker, max_len: int = MAX_LEN):
    """Yield (speaker, raw_text) pairs from one section body."""
    lines = [
        line for line in body.splitlines()
        if not line.lstrip().startswith("[[File:")
    ]
    for group in _SEPARATOR.split("\n".join(lines)):
        found = []  # [speaker, raw_text, is_continuation]
        current = None
        speakers = set()
        attributable = None  # index in found of a bullet with no named speaker
        for line in group.splitlines():
            line = line.strip()
            if not line or line.startswith("::"):
                continue
            if line.startswith("**"):
                credit = _ATTRIBUTION.match(line)
                if credit and attributable is not None:
                    found[attributable][0] = clean(credit.group(1))
                attributable = None
                continue
            attributable = None
            bullet = _BULLET.match(line)
            if bullet:
                text = bullet.group(1)
                named = _BULLET_SPEAKER.match(text)
                if named:
                    found.append([clean(named.group(1)), named.group(2), False])
                else:
                    attributable = len(found)
                    found.append([unnamed_speaker, text, False])
                continue
            spoken = _SPEAKER_LINE.match(line)
            if spoken:
                current = clean(spoken.group(1))
                speakers.add(current)
                found.append([current, spoken.group(2), False])
                continue
            more = _CONTINUATION.match(line)
            if more and current is not None:
                found.append([current, more.group(1), True])
        if len(speakers) > 1:
            # A dialogue: keep its first usable line, then only lines that
            # stand alone.
            first = next(
                (i for i, entry in enumerate(found)
                 if 0 < len(clean(entry[1])) <= max_len),
                None,
            )
            found = [
                entry for index, entry in enumerate(found)
                if index == first or (
                    not entry[2]
                    and len(clean(entry[1]).split()) >= STANDALONE_WORDS
                )
            ]
        for speaker, raw, _ in found:
            yield speaker, raw


def extract(page: dict, source: dict, max_len: int = MAX_LEN) -> list[dict]:
    wanted = source.get("section")
    section_mode = wanted is not None
    game_id = slug(source["game"])
    page_year = category_year(page.get("categories", []))
    out = []
    for heading, body in split_sections(page["wikitext"], page.get("title")):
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
        for speaker, raw in _candidates(body, heading, unnamed, max_len):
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
