import copy
import json
from pathlib import Path

from tools.preview import render

SAMPLE = json.loads(Path("plugin/preview/sample.json").read_text(encoding="utf-8"))
CREDIT = "Dr Example, Test Game (2001)"


def test_full_escapes_and_credits():
    html = render("full", SAMPLE)
    assert "&lt;b&gt;" in html
    assert "&amp;" in html
    assert CREDIT in html
    assert "<b>" not in html


def test_full_shows_art_and_hides_when_null():
    assert "gq-art" in render("full", SAMPLE).split("</style>")[1]
    data = copy.deepcopy(SAMPLE)
    data["art_text"] = None
    assert '<pre class="gq-art">' not in render("full", data)
    assert "/_____" in render("full", SAMPLE)


def test_quadrant_truncates_and_has_no_art():
    data = copy.deepcopy(SAMPLE)
    data["quote"]["text"] = "word " * 60
    html = render("quadrant", data)
    assert '<pre class="gq-art">' not in html
    assert "word " * 40 not in html
    assert "..." in html or "\u2026" in html
    half = render("half_vertical", data)
    assert "word " * 40 not in half and "word " * 20 in half


def test_half_horizontal_art_only_for_short_quotes():
    assert '<pre class="gq-art">' in render("half_horizontal", SAMPLE)
    data = copy.deepcopy(SAMPLE)
    data["quote"]["text"] = "x" * 150
    assert '<pre class="gq-art">' not in render("half_horizontal", data)


def test_error_and_fallback_messages():
    err = {"quote": None, "art_text": None, "attribution": "A", "fallback": False,
           "error": "No quotes available"}
    for layout in ("full", "half_horizontal", "half_vertical", "quadrant"):
        assert "No quotes available" in render(layout, err)
    fb = copy.deepcopy(SAMPLE)
    fb["fallback"] = True
    for layout in ("full", "half_horizontal", "half_vertical", "quadrant"):
        assert "Showing all games: your selection matched nothing" in render(layout, fb)
    assert "Showing all games" not in render("full", SAMPLE)


def test_trmnlp_yml_matches_sample():
    import yaml
    cfg = yaml.safe_load(Path(".trmnlp.yml").read_text(encoding="utf-8"))
    assert cfg["variables"]["art_text"] == SAMPLE["art_text"]
    assert cfg["variables"]["quote"]["text"] == SAMPLE["quote"]["text"]


def test_wrap_sets_framework_scope_classes():
    # The TRMNL framework CSS only applies under .environment.trmnl.
    from tools.preview import wrap
    assert '<body class="environment trmnl">' in wrap("full", "<p>x</p>")
