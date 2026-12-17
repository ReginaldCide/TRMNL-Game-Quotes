import copy
import hashlib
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
        # An exchange: its first line, then lines of five or more words.
        ("Beta", "Invented question for the exchange?"),
        ("Gamma", "Invented reply for the exchange."),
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


def test_colon_inside_bold_exchange_keeps_first_line():
    out = extract(_page("== Someone ==\n: '''A''': x\n: '''B:''' y\n"), src())
    assert [(c["speaker"], c["text"]) for c in out] == [("A", "x")]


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


def _pairs(out):
    return [(c["speaker"], c["text"]) for c in out]


def test_line_template_separates_groups():
    # Metal Gear Solid 4 / Peace Walker layout: groups split by {{line}}.
    page = _page(
        "== G (2008) ==\n"
        ":'''Old Snake:''' An invented line about war.\n"
        "\n{{line}}\n"
        ":'''Otacon:''' Another invented line, said alone.\n"
        "\n{{Line}}\n"
        "* '''Snake:''' A third invented bullet line.\n"
    )
    out = extract(page, src(section="G (2008)"))
    assert _pairs(out) == [
        ("Old Snake", "An invented line about war."),
        ("Otacon", "Another invented line, said alone."),
        ("Snake", "A third invented bullet line."),
    ]


def test_dialogue_keeps_first_line_and_standalone_lines():
    # Half-Life: Alyx layout: one exchange between two speakers.
    page = _page(
        "== G (2020) ==\n"
        ": '''A''': ''[at the end]'' Impressive invented work, friend.\n"
        ": '''B''': Who?\n"
        ": '''A''': Perhaps what I am matters less than what I can offer.\n"
        ": '''B''': Well, you asked.\n"
        ":''[A stage direction that runs on]''\n"
        "continued invented reply\n"
    )
    out = extract(page, src(section="G (2020)"))
    assert _pairs(out) == [
        ("A", "Impressive invented work, friend."),
        ("A", "Perhaps what I am matters less than what I can offer."),
    ]


def test_dialogue_first_line_kept_even_if_short():
    out = extract(_page("== Someone ==\n: '''A''': Go now.\n: '''B''': Fine, I will go.\n"), src())
    assert _pairs(out)[0] == ("A", "Go now.")


def test_dialogue_first_usable_line_when_opener_too_long():
    # Metal Gear Solid 4 layout: a long speech, then a short famous reply.
    page = _page(
        "== G (2008) ==\n"
        f":'''Liquid:''' {'word ' * 60}\n"
        ":'''Revolver Ocelot:''' You're pretty good...\n"
        ":'''Liquid:''' Ok.\n"
    )
    out = extract(page, src(section="G (2008)"))
    assert _pairs(out) == [("Revolver Ocelot", "You're pretty good...")]


def test_bullet_speaker_colon_inside_bold():
    # Metal Gear Solid 2 layout.
    page = _page(
        "== G (2001) ==\n"
        "* '''Revolver Ocelot:''' Gift of the invented tongue.\n"
        "* '''Solid Snake''': A second invented line.\n"
    )
    out = extract(page, src(section="G (2001)"))
    assert _pairs(out) == [
        ("Revolver Ocelot", "Gift of the invented tongue."),
        ("Solid Snake", "A second invented line."),
    ]


def test_nested_bold_attribution_sets_speaker():
    # Fallout 3 / New Vegas layout: quote, then "** '''Speaker'''" below it.
    page = _page(
        "== G (2008) ==\n"
        "{{Main|G}}\n"
        "* An invented quote about water.\n"
        "** '''James'''\n"
        "\n"
        "* Another invented quote.\n"
        "** '''Benny''' ''[Before shooting]''\n"
        "* A quote with no attribution.\n"
        "** Some critic, ''A Magazine'', 2009\n"
    )
    out = extract(page, src(section="G (2008)"))
    assert _pairs(out) == [
        ("James", "An invented quote about water."),
        ("Benny", "Another invented quote."),
        (None, "A quote with no attribution."),
    ]
    assert out[0]["flags"] == [] and "no_speaker" in out[2]["flags"]


def test_nested_bold_attribution_does_not_override_named_bullet():
    page = _page("== Someone ==\n* '''A''': An invented line.\n** '''B'''\n")
    assert _pairs(extract(page, src())) == [("A", "An invented line.")]


def test_default_max_len_allows_220():
    out = extract(_page(f"== Someone ==\n* {'y' * 220}\n"), src())
    assert len(out) == 1 and len(out[0]["text"]) == 220
    out = extract(_page(f"== Someone ==\n* {'y' * 221}\n"), src())
    assert out == []


def test_ids_unchanged_for_existing_layouts():
    # ids are sha1(game_id|normalised text)[:10]; pin one so they never drift.
    out = extract(_page("== Someone ==\n* '''Other''': An invented line.\n"), src())
    expected = hashlib.sha1(b"test_game|aninventedline").hexdigest()[:10]
    assert out[0]["id"] == expected


def test_pagename_heading_uses_page_title():
    page = {**_page("== About ''{{PAGENAME}}'' ==\n* An invented remark.\n"), "title": "Metal Gear"}
    assert [h for h, _ in split_sections(page["wikitext"], page["title"])] == ["", "About Metal Gear"]
    out = extract(page, src(section="About Metal Gear"))
    assert [c["text"] for c in out] == ["An invented remark."]


def test_linked_heading_keeps_name():
    sections = split_sections("== About ''[[w:Metal Gear|Metal Gear]]'' ==\nx\n")
    assert sections[1][0] == "About Metal Gear"
