from tools.wikitext import clean, slug, heading_year, category_year


def test_clean_links_bold_entities():
    assert clean("'''[[w:Wallace Breen|Wallace Breen]]'''") == "Wallace Breen"
    assert clean("Go to [[Xen]] now&hellip; ''fast''") == "Go to Xen now… fast"


def test_clean_removes_stage_directions_templates_refs_tags():
    assert clean("''[laughs]'' Hello {{cite|x}} there<ref>src</ref><br/>") == "Hello there"


def test_clean_keeps_unicode():
    assert clean("“Café” – naïve") == "“Café” – naïve"


def test_clean_collapses_whitespace():
    assert clean("  a \n  b  ") == "a b"


def test_slug():
    assert slug("Half-Life 2: Episode One") == "half_life_2_episode_one"
    assert slug("  Portal (series) ") == "portal_series"


def test_heading_year():
    assert heading_year("Half-Life 2 (2004)") == 2004
    assert heading_year("GLaDOS") is None


def test_category_year():
    assert category_year(["Xbox_360_video_games", "2011_video_games"]) == 2011
    assert category_year(["2008_video_games", "2011_video_games"]) == 2008
    assert category_year(["Portal_(series)"]) is None


def test_wikipedia_template_keeps_visible_text():
    assert clean("Welcome to {{w|City 17}}. Safer.") == "Welcome to City 17. Safer."
    assert clean("{{w|Gordon Freeman|Gordon}} ran") == "Gordon ran"


def test_external_link_keeps_label():
    assert clean("see [https://example.com the site] now") == "see the site now"
    assert clean("see [http://x] now") == "see now"


def test_pagename_template_uses_title():
    assert clean("About ''{{PAGENAME}}''", page_title="Metal Gear") == "About Metal Gear"
    assert clean("About {{ PAGENAME }}", page_title="Fallout") == "About Fallout"
    assert clean("About ''{{PAGENAME}}''") == "About"
