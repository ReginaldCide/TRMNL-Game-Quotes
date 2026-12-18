import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from tools.build import (
    ArtError,
    approved_quotes,
    build_dataset,
    load_art,
    option_lists,
    update_settings,
)

ROOT = Path(__file__).resolve().parent.parent
KEYS = {"id", "text", "speaker", "game", "game_id", "series", "series_id",
        "year", "art", "source_url"}


def cand(cid, game="Portal 2", series="Portal", speaker="Wheatley", year=2011,
         art="robot", game_id=None, series_id=None):
    flags = []
    if not speaker:
        flags.append("no_speaker")
    if year is None:
        flags.append("no_year")
    return {
        "id": cid, "text": f"Text {cid}.", "speaker": speaker, "game": game,
        "game_id": game_id or game.lower().replace(" ", "_"),
        "series": series,
        "series_id": series_id or series.lower().replace(" ", "_"),
        "year": year, "art": art, "source_url": "https://example.org/x",
        "flags": flags,
    }


def quote(cid, **kw):
    c = cand(cid, **kw)
    del c["flags"]
    return c


def test_load_art_ok(tmp_path):
    (tmp_path / "a.txt").write_text("/\\\n\\/\n")
    (tmp_path / "b-c.txt").write_text("x")
    assert load_art(tmp_path) == {"a": "/\\\n\\/", "b-c": "x"}


def test_load_art_rejects_wide(tmp_path):
    (tmp_path / "wide.txt").write_text("x" * 23 + "\n")
    with pytest.raises(ArtError, match="wide"):
        load_art(tmp_path)


def test_load_art_rejects_tall(tmp_path):
    (tmp_path / "tall.txt").write_text("x\n" * 11)
    with pytest.raises(ArtError, match="tall"):
        load_art(tmp_path)


def test_load_art_rejects_non_ascii(tmp_path):
    (tmp_path / "accent.txt").write_text("caf\u00e9\n")
    with pytest.raises(ArtError, match="accent"):
        load_art(tmp_path)


def test_repo_art_is_valid():
    art = load_art(ROOT / "art")
    assert len(art) == 20
    for name, text in art.items():
        assert text.strip(), name


def test_approved_applies_edits_and_skips_flagged():
    candidates = {
        "a": cand("a", speaker=None),
        "b": cand("b"),
        "c": cand("c"),
        "d": cand("d", game="Alpha", series="Zed"),
        "e": cand("e"),
    }
    decisions = {
        "a": {"status": "approved", "edits": {"speaker": "GLaDOS"}},
        "b": {"status": "rejected"},
        "c": {"status": "approved", "edits": {"year": None}},
        "d": {"status": "approved"},
    }
    out = approved_quotes(candidates, decisions)
    assert [q["id"] for q in out] == ["a", "d"]
    assert out[0]["speaker"] == "GLaDOS"
    for q in out:
        assert set(q) == KEYS


def test_build_dataset_shape():
    quotes = [quote("a", art="robot"), quote("b", art="robot")]
    art = {"robot": "[o_o]", "unused": "zzz"}
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    data = build_dataset(quotes, art, now)
    assert set(data) == {"version", "generated_at", "attribution", "art", "quotes"}
    assert data["version"] == 1
    assert data["generated_at"] == "2026-12-17T12:00:00Z"
    assert data["attribution"] == "Quotes from Wikiquote, CC BY-SA 4.0"
    assert data["art"] == {"robot": "[o_o]"}
    assert data["quotes"] == quotes


def test_build_dataset_missing_art_raises():
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ArtError, match="nope"):
        build_dataset([quote("a", art="nope")], {"robot": "x"}, now)


def test_option_lists_sorted_unique_and_disambiguated():
    quotes = [
        quote("1", game="Zeta", series="B", game_id="zeta", series_id="b"),
        quote("2", game="Zeta", series="B", game_id="zeta", series_id="b"),
        quote("3", game="Alpha", series="A", game_id="alpha", series_id="a"),
        quote("4", game="Doom", series="Doom", game_id="doom_1993", series_id="doom"),
        quote("5", game="Doom", series="Doom Eternal", game_id="doom_2",
              series_id="doom_eternal"),
    ]
    series, games = option_lists(quotes)
    assert series == [{"A": "a"}, {"B": "b"}, {"Doom": "doom"},
                      {"Doom Eternal": "doom_eternal"}]
    assert games == [
        {"Alpha": "alpha"},
        {"Doom (Doom Eternal)": "doom_2"},
        {"Doom (Doom)": "doom_1993"},
        {"Zeta": "zeta"},
    ]


def test_update_settings_replaces_only_options(tmp_path):
    src = ROOT / "plugin" / "src" / "settings.yml"
    path = tmp_path / "settings.yml"
    shutil.copy(src, path)
    before = yaml.safe_load(path.read_text())
    quotes = [quote("1", game="Alpha", series="A", game_id="alpha", series_id="a"),
              quote("2", game="Beta", series="B", game_id="beta", series_id="b")]
    update_settings(path, quotes)
    after = yaml.safe_load(path.read_text())
    series, games = option_lists(quotes)

    def field(data, key):
        return next(f for f in data["custom_fields"] if f["keyname"] == key)

    assert field(after, "series")["options"] == series
    assert field(after, "games")["options"] == games
    assert field(after, "mode") == field(before, "mode")
    assert field(after, "show_art") == field(before, "show_art")
    assert {k: v for k, v in after.items() if k != "custom_fields"} == \
           {k: v for k, v in before.items() if k != "custom_fields"}
    assert after["no_screen_padding"] == "no"
    assert after["dark_mode"] == "no"
    assert "no_screen_padding: 'no'" in path.read_text()


def test_approved_skips_games_not_in_allowed_ids():
    candidates = {"a": cand("a"), "b": cand("b", game="Gone Game")}
    decisions = {"a": {"status": "approved"}, "b": {"status": "approved"}}
    out = approved_quotes(candidates, decisions, allowed_game_ids={"portal_2"})
    assert [q["id"] for q in out] == ["a"]
    assert {q["id"] for q in approved_quotes(candidates, decisions)} == {"a", "b"}


def test_allowed_game_ids_from_sources(tmp_path):
    from tools.build import allowed_game_ids
    path = tmp_path / "games.yaml"
    path.write_text("- {page: P, game: Half-Life 2, series: S, art: x}\n", encoding="utf-8")
    assert allowed_game_ids(path) == {"half_life_2"}


def test_random_pools_from_sources(tmp_path):
    from tools.build import random_pools
    path = tmp_path / "games.yaml"
    path.write_text(
        '- {page: P, game: Deus Ex, series: S, art: x, random_pool: ["a", "b"]}\n'
        "- {page: Q, game: Portal 2, series: T, art: y}\n", encoding="utf-8")
    assert random_pools(path) == {"deus_ex": {"a", "b"}}


def test_mark_random_limits_only_games_with_a_pool():
    from tools.build import mark_random
    quotes = [quote("a", game="Deus Ex"), quote("b", game="Deus Ex"), quote("c")]
    unknown = mark_random(quotes, {"deus_ex": {"a", "gone"}})
    assert "random" not in quotes[0]
    assert quotes[1]["random"] is False
    assert "random" not in quotes[2]
    assert unknown == ["gone"]


def test_update_settings_writes_form_fields(tmp_path):
    path = tmp_path / "settings.yml"
    shutil.copy(ROOT / "plugin" / "src" / "settings.yml", path)
    update_settings(path, [quote("1", game="Alpha", series="A", game_id="alpha", series_id="a")])
    text = (tmp_path / "form_fields.yml").read_text(encoding="utf-8")
    assert text.startswith("- keyname:")
    assert yaml.safe_load(text) == yaml.safe_load(path.read_text(encoding="utf-8"))["custom_fields"]


def test_repo_form_fields_match_settings():
    src = ROOT / "plugin" / "src"
    fields = yaml.safe_load((src / "form_fields.yml").read_text(encoding="utf-8"))
    assert fields == yaml.safe_load((src / "settings.yml").read_text(encoding="utf-8"))["custom_fields"]


def test_check_form_fields_rejects_missing_mandatory_keys():
    from tools.build import FormFieldError, check_form_fields
    check_form_fields([{"keyname": "a", "field_type": "boolean", "name": "A"}])
    with pytest.raises(FormFieldError, match=r"author_bio.*name"):
        check_form_fields([{"keyname": "author_bio", "field_type": "author_bio"}])
    with pytest.raises(FormFieldError, match=r"field 2.*keyname"):
        check_form_fields([{"keyname": "a", "field_type": "boolean", "name": "A"},
                           {"field_type": "boolean", "name": "B"}])


def test_update_settings_refuses_invalid_form_fields(tmp_path):
    path = tmp_path / "settings.yml"
    path.write_text("custom_fields:\n- keyname: author_bio\n  field_type: author_bio\n",
                    encoding="utf-8")
    from tools.build import FormFieldError
    with pytest.raises(FormFieldError):
        update_settings(path, [quote("1")])
    assert not (tmp_path / "form_fields.yml").exists()


def test_repo_form_fields_have_mandatory_keys():
    from tools.build import check_form_fields
    src = ROOT / "plugin" / "src"
    check_form_fields(yaml.safe_load((src / "settings.yml").read_text(encoding="utf-8"))["custom_fields"])
    check_form_fields(yaml.safe_load((src / "form_fields.yml").read_text(encoding="utf-8")))


@pytest.mark.parametrize("text", [
    "This fucking place.", "FUCK!", "Bullshit.", "You son of a BITCH!", "Bastards!",
    "Goddamn Splicers.", "Those damn killswitches.", "Twelve dumbass scientists.",
    "Badass machines.", "New Age crap?", "What an asshole."])
def test_mark_strong_flags_strong_language(text):
    from tools.build import mark_strong
    q = quote("a")
    q["text"] = text
    mark_strong([q])
    assert q["strong"] is True


@pytest.mark.parametrize("text", [
    "A little more class.", "Pass the assassin a glass.", "They assigned us.",
    "The whole city went to hell.", "Scrape the scrap.", "An embarrassing mass."])
def test_mark_strong_leaves_clean_text(text):
    from tools.build import mark_strong
    q = quote("a")
    q["text"] = text
    mark_strong([q])
    assert "strong" not in q


def test_published_quotes_are_flagged_and_every_series_has_clean_ones():
    import json
    from tools.build import mark_strong
    quotes = json.loads((ROOT / "dist" / "quotes.json").read_text(encoding="utf-8"))["quotes"]
    fresh = [{k: v for k, v in q.items() if k != "strong"} for q in quotes]
    mark_strong(fresh)
    assert fresh == quotes
    clean = [q for q in quotes if not q.get("strong")]
    assert {q["series_id"] for q in clean} == {q["series_id"] for q in quotes}


def test_hide_strong_language_setting_is_on_by_default():
    src = ROOT / "plugin" / "src"
    fields = yaml.safe_load((src / "form_fields.yml").read_text(encoding="utf-8"))
    field = next(f for f in fields if f["keyname"] == "hide_strong_language")
    assert field["field_type"] == "boolean"
    assert field["default"] is True
