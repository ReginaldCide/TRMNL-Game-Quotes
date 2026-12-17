import copy
import json
from pathlib import Path

from tools.extract import extract, split_sections
from tools.wikitext import slug

FIX = Path(__file__).parent / "fixtures"


def load(name):
    with open(FIX / name, encoding="utf-8") as fh:
        return json.load(fh)


def src(**kw):
    base = {"page": "Test", "game": "Test Game", "series": "Test Series", "art": "cake"}
    base.update(kw)
    return base


def test_split_sections_preamble_and_level3():
    sections = split_sections("pre\n== A ==\nx\n=== sub ===\ny\n== ''B'' ==\nz")
    assert [h for h, _ in sections] == ["", "A", "B"]
    assert "=== sub ===" in sections[1][1]


def test_character_sections():
    out = extract(load("character_sections.json"), src())
    assert {(c["speaker"], c["text"]) for c in out} == {
        ("Announcer", "Invented announcement: please remain calm."),
        ("GLaDOS", "Invented line about the weather in the facility."),
        ("GLaDOS", "Another invented remark about tidy shelves."),
    }
    assert all(c["year"] == 2011 for c in out)
    assert all(c["flags"] == [] for c in out)


def test_speaker_lines_section_filter():
    out = extract(load("speaker_lines.json"), src(section="Game One (1998)"))
    assert [(c["speaker"], c["text"]) for c in out] == [
        ("Alpha Person", "First invented line."),
        ("Alpha Person", "Second invented continuation line."),
        ("Delta", "Fish & chips <3 invented."),
    ]
    assert all(c["year"] == 1998 for c in out)


def test_year_override_wins():
    out = extract(load("speaker_lines.json"), src(section="Game One (1998)", year=1999))
    assert out and all(c["year"] == 1999 for c in out)


def test_no_year_flag():
    page = load("speaker_lines.json")
    out = extract(page, src())
    by_speaker = {c["speaker"]: c["year"] for c in out}
    assert by_speaker["Alpha Person"] == 1998
    assert by_speaker["Epsilon"] == 2004
    page = copy.deepcopy(page)
    page["wikitext"] = page["wikitext"].replace(" (2004)", "")
    out = extract(page, src())
    two = [c for c in out if c["speaker"] == "Epsilon"]
    assert two and all(c["year"] is None and "no_year" in c["flags"] for c in two)


def test_bullet_without_speaker_in_section_mode():
    page = {
        "title": "T", "revid": 1, "categories": [],
        "wikitext": "== ''[[w:G|G]]'' (2001) ==\n* An invented bullet line.\n",
    }
    out = extract(page, src(section="G (2001)"))
    assert len(out) == 1
    assert out[0]["speaker"] is None and "no_speaker" in out[0]["flags"]


def test_bullet_speaker_prefix():
    page = {
        "title": "T", "revid": 1, "categories": [],
        "wikitext": "== Someone ==\n* '''Other''': An invented line.\n",
    }
    out = extract(page, src())
    assert out[0]["speaker"] == "Other" and out[0]["text"] == "An invented line."


def test_id_stable_across_revids():
    page = load("character_sections.json")
    a = extract({**page, "revid": 1}, src())
    b = extract({**page, "revid": 2}, src())
    assert [c["id"] for c in a] == [c["id"] for c in b]
    assert all(c["source_url"].endswith("oldid=1") for c in a)
    assert all(c["source_url"].endswith("oldid=2") for c in b)


def test_ids_and_slugs():
    source = src(game="Half-Life 2", series="Half-Life")
    out = extract(load("character_sections.json"), source)
    for c in out:
        assert c["game_id"] == slug(source["game"])
        assert c["series_id"] == slug(source["series"])
        assert c["art"] == source["art"]
        assert c["game"] == "Half-Life 2" and c["series"] == "Half-Life"
        assert len(c["id"]) == 10


def _page(wikitext):
    return {"title": "T", "revid": 1, "categories": [], "wikitext": wikitext}


def test_colon_inside_bold_exchange_is_dropped():
    out = extract(_page("== Someone ==\n: '''A''': x\n: '''B:''' y\n"), src())
    assert out == []


def test_colon_inside_bold_single_speaker():
    out = extract(_page("== Someone ==\n: '''B:''' y\n"), src())
    assert [(c["speaker"], c["text"]) for c in out] == [("B", "y")]


def test_bold_line_is_never_a_continuation():
    out = extract(_page("== Someone ==\n: '''A''': x\n: '''broken line without colon\n"), src())
    assert [(c["speaker"], c["text"]) for c in out] == [("A", "x")]


def test_series_page_unnamed_bullets_have_no_speaker():
    page = _page("== Mass Effect 2 (2010) ==\n* An invented bullet line.\n")
    out = extract(page, src())
    assert len(out) == 1
    assert out[0]["speaker"] is None and "no_speaker" in out[0]["flags"]
    assert out[0]["year"] == 2010


def test_character_heading_without_year_still_speaker():
    out = extract(_page("== Someone ==\n* An invented bullet line.\n"), src())
    assert out[0]["speaker"] == "Someone"


def test_nested_bullets_ignored():
    out = extract(_page("== Someone ==\n* Top line.\n** Nested note.\n"), src())
    assert [c["text"] for c in out] == ["Top line."]
