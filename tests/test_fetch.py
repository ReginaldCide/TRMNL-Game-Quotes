import pytest

from tools import fetch
from tools.fetch import FetchError, fetch_page, merge_candidates, user_agent


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        return FakeResponse(self.payload, self.status_code)


PAYLOAD = {
    "parse": {
        "title": "Portal 2",
        "pageid": 125340,
        "revid": 4057612,
        "redirects": [],
        "categories": [{"sortkey": "", "category": "2011_video_games"}],
        "wikitext": "== Announcer ==\n* Hello.",
    }
}


@pytest.fixture(autouse=True)
def contact(monkeypatch):
    monkeypatch.setenv("WIKIQUOTE_CONTACT", "me@example.com")


def test_fetch_uses_params_and_caches(tmp_path):
    session = FakeSession(PAYLOAD)
    page = fetch_page("Portal 2", session, tmp_path, sleep=lambda s: None)
    assert page == {
        "title": "Portal 2",
        "revid": 4057612,
        "categories": ["2011_video_games"],
        "wikitext": "== Announcer ==\n* Hello.",
    }
    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["url"] == fetch.API_URL
    assert call["params"]["action"] == "parse"
    assert call["params"]["page"] == "Portal 2"
    assert call["params"]["redirects"] == 1
    assert call["params"]["formatversion"] == 2
    assert call["params"]["format"] == "json"
    assert call["params"]["prop"] == "wikitext|categories|revid"
    assert "me@example.com" in call["headers"]["User-Agent"]
    again = fetch_page("Portal 2", session, tmp_path, sleep=lambda s: None)
    assert again == page
    assert len(session.calls) == 1


def test_fetch_refresh_bypasses_cache(tmp_path):
    session = FakeSession(PAYLOAD)
    fetch_page("Portal 2", session, tmp_path, sleep=lambda s: None)
    fetch_page("Portal 2", session, tmp_path, refresh=True, sleep=lambda s: None)
    assert len(session.calls) == 2


def test_fetch_api_error_raises(tmp_path):
    session = FakeSession({"error": {"code": "missingtitle", "info": "gone"}})
    with pytest.raises(FetchError):
        fetch_page("Nope", session, tmp_path, sleep=lambda s: None)
    assert not list(tmp_path.iterdir())


def test_fetch_http_error_raises(tmp_path):
    session = FakeSession({}, status_code=503)
    with pytest.raises(FetchError):
        fetch_page("Portal 2", session, tmp_path, sleep=lambda s: None)


def test_user_agent_requires_contact(monkeypatch):
    monkeypatch.delenv("WIKIQUOTE_CONTACT", raising=False)
    with pytest.raises(FetchError, match="WIKIQUOTE_CONTACT"):
        user_agent()


def test_merge_keeps_existing_and_adds_new():
    existing = {"a": {"id": "a", "text": "old"}, "b": {"id": "b", "text": "keep"}}
    new = [{"id": "a", "text": "new"}, {"id": "c", "text": "added"}]
    merged = merge_candidates(existing, new)
    assert merged["a"]["text"] == "new"
    assert merged["b"]["text"] == "keep"
    assert merged["c"]["text"] == "added"
    assert existing["a"]["text"] == "old"


def test_collect_warns_when_section_missing(tmp_path):
    import json
    import shutil
    from pathlib import Path
    from tools.wikitext import slug

    fixtures = Path(__file__).parent / "fixtures"
    shutil.copy(fixtures / "speaker_lines.json", tmp_path / f"{slug('Half-Life')}.json")

    class Raises:
        def get(self, *a, **k):
            raise AssertionError("network used")

    sources = [
        {"page": "Half-Life", "game": "Game One", "series": "S", "section": "Game One (1998)", "art": "sword"},
        {"page": "Half-Life", "game": "Nope", "series": "S", "section": "Nope (2000)", "art": "sword"},
    ]
    messages = []
    found = fetch.collect(sources, Raises(), tmp_path, print_fn=messages.append, sleep=lambda s: None)
    assert found
    assert len(messages) == 1
    assert 'Nope' in messages[0] and 'page "Half-Life"' in messages[0] and 'section "Nope (2000)"' in messages[0]


def test_collect_warns_for_series_page_without_section(tmp_path):
    import json
    from tools.wikitext import slug

    page = {"title": "Mass Effect", "revid": 1, "categories": [],
            "wikitext": "== Mass Effect 2 (2010) ==\n* An invented bullet line.\n"}
    (tmp_path / f"{slug('Mass Effect')}.json").write_text(json.dumps(page), encoding="utf-8")

    class Raises:
        def get(self, *a, **k):
            raise AssertionError("network used")

    sources = [
        {"page": "Mass Effect", "game": "Mass Effect 2", "series": "Mass Effect", "art": "x"},
        {"page": "Mass Effect", "game": "Mass Effect 3", "series": "Mass Effect", "art": "x"},
    ]
    messages = []
    fetch.collect(sources, Raises(), tmp_path, print_fn=messages.append, sleep=lambda s: None)
    warnings = [m for m in messages if "looks like a series page" in m]
    assert len(warnings) == 1
    assert warnings[0] == (
        'Warning: Mass Effect looks like a series page. Set "section" for '
        'Mass Effect 2 in sources/games.yaml.')
