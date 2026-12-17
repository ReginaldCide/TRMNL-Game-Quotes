# TRMNL Game Quotes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python toolchain that turns Wikiquote pages into a reviewed `dist/quotes.json`, and a TRMNL private plugin that shows one random quote from it with speaker, game, year and ASCII art.

**Architecture:** Offline tools (fetch, extract, review, build) run on Joey's machine and publish a static JSON file to GitHub. The plugin polls that file; a Node Serverless function filters by the user's settings and picks one quote; Liquid templates render it.

**Tech Stack:** Python 3.11+ (requests, PyYAML, pytest), Node 20 (`node --test`), TRMNL Liquid templates and Framework CSS, python-liquid and Playwright for local previews.

**Spec:** `docs/superpowers/specs/2026-12-17-trmnl-game-quotes-design.md`

## Global Constraints

- UK English in all user-facing text. No em dashes anywhere in copy, code comments or docs.
- Quote length limit: 180 characters after cleaning.
- Art: plain ASCII (code points 32 to 126 plus newline), at most 22 columns and 10 rows.
- Default refresh interval: 60 minutes.
- Wikiquote API: `https://en.wikiquote.org/w/api.php`, `action=parse`, `prop=wikitext|categories|revid`, `format=json`, `formatversion=2`, `redirects=1`. One request per second. User-Agent must include contact details.
- Source link format: `https://en.wikiquote.org/w/index.php?oldid=<revid>`.
- Attribution string, exactly: `Quotes from Wikiquote, CC BY-SA 4.0`.
- Select values are ids from `slug()`: lowercase, every run of non-alphanumeric characters replaced by `_`, leading and trailing `_` stripped.
- Form field keynames: `mode`, `series`, `games`, `show_art`. Mode values: `random`, `series`, `games`.
- No character, logo or box art in `art/`.

## Review Focus

1. Multi-select values arriving as a comma-separated string instead of an array, and `show_art` arriving as the string `"false"`: both must work. Test in Task 6.
2. A saved setting naming a series or game id that a later rebuild removed: pick from all quotes and set `fallback: true`, never return nothing. Test in Task 6.
3. Quote text containing `<`, `&` or `"`: must render as text, not markup. Templates use `| escape`; the Task 7 preview fixture contains these characters.
4. Re-running fetch and extract after a Wikiquote edit changes the revid: an unchanged quote keeps its id, so its approval survives. Test in Task 2.
5. Non-ASCII quote text (curly quotes, accented letters) must survive cleaning unchanged, while art stays ASCII-only. Tests in Tasks 1 and 5.

---

## File structure

```
pyproject.toml                    pytest config, deps
tools/__init__.py
tools/wikitext.py                 markup cleaning, slug, year helpers
tools/extract.py                  page JSON + source -> candidates
tools/fetch.py                    API calls, cache, collect candidates (CLI)
tools/review.py                   interactive review (CLI)
tools/build.py                    approved -> dist/quotes.json, settings.yml options (CLI)
tools/preview.py                  render templates to PNG for checking
tests/fixtures/*.json             page JSON fixtures (real markup, invented text)
tests/test_*.py
art/*.txt                         motifs
sources/games.yaml                starter list
review/candidates.json            generated
review/decisions.json             generated
dist/quotes.json                  generated, published
plugin/src/settings.yml
plugin/src/full.liquid  half_horizontal.liquid  half_vertical.liquid  quadrant.liquid
plugin/serverless/pick.js
plugin/serverless/pick.test.js
plugin/preview/sample.json        output-shaped sample for previews
.trmnlp.yml
README.md                         runbook
```

Change from spec: no `shared.liquid`. The art style goes inline in each template, because it is not confirmed that trmnlp handles the Shared tab.

Shared candidate shape (Tasks 2 to 5):

```python
{
  "id": str,            # sha1(f"{game_id}|{norm}")[:10], norm = lowercase text with non-alphanumerics removed
  "text": str, "speaker": str | None,
  "game": str, "game_id": str, "series": str, "series_id": str,
  "year": int | None, "art": str, "source_url": str,
  "flags": list[str],   # any of "no_speaker", "no_year"
}
```

---

### Task 1: Project setup and wikitext helpers

**Files:**
- Create: `pyproject.toml`, `tools/__init__.py`, `tools/wikitext.py`, `.gitignore` (`cache/`, `__pycache__/`, `.pytest_cache/`, `node_modules/`, `preview-out/`)
- Test: `tests/test_wikitext.py`

**Interfaces:**
- Produces: `clean(text: str) -> str`, `slug(text: str) -> str`, `heading_year(heading: str) -> int | None`, `category_year(categories: list[str]) -> int | None`

- [ ] **Step 1: Write failing tests**

```python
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
```

- [ ] **Step 2: Run** `python3 -m pytest tests/test_wikitext.py -q`. Expected: FAIL, module not found.

- [ ] **Step 3: Implement `tools/wikitext.py`** with regexes. Order inside `clean`: drop `<ref>...</ref>`, drop `{{...}}` (non-nested is enough), drop `''[...]''` and bare `[...]` stage directions, replace `[[a|b]]` with `b` and `[[a]]` with `a`, drop `'''` and `''`, drop remaining HTML tags, `html.unescape`, collapse whitespace, strip. `File:` links are not handled here; the extractor never passes them in. `pyproject.toml` sets `[tool.pytest.ini_options] testpaths = ["tests"]` and lists `requests`, `PyYAML`, `pytest`, `python-liquid`, `playwright` as dependencies.

- [ ] **Step 4: Run** the same command. Expected: 7 passed.

- [ ] **Step 5: Commit** `git add pyproject.toml .gitignore tools tests && git commit -m "Add wikitext helpers"`

---

### Task 2: Extractor

**Files:**
- Create: `tools/extract.py`, `tests/fixtures/character_sections.json`, `tests/fixtures/speaker_lines.json`
- Test: `tests/test_extract.py`

**Interfaces:**
- Consumes: Task 1 helpers.
- Produces: `split_sections(wikitext: str) -> list[tuple[str, str]]` (level-2 heading cleaned, body; the text before the first heading has heading `""`), `extract(page: dict, source: dict, max_len: int = 180) -> list[dict]` returning the candidate shape above.
- `page` is `{"title": str, "revid": int, "categories": list[str], "wikitext": str}`. `source` is one `games.yaml` entry: `page`, `game`, `series`, `art`, optional `year`, optional `section`.

Fixtures copy the real markup patterns recorded in the spec, with invented text:
- `character_sections.json`: categories `["2011_video_games", "Portal_(series)"]`; sections `Announcer` (two `* ` bullets, one over 180 characters), `GLaDOS` (two bullets, one with `''[sighs]''`), `Dialogue` (an exchange), `External links`.
- `speaker_lines.json`: no year category; a preamble paragraph and a `[[File:...|thumb|caption]]` line; heading `== ''[[w:Game One|Game One]]'' (1998) ==` holding three `<hr width="50% "/>`-separated groups (a single speaker with a link name plus one `: ` continuation line and one `::` note; a two-speaker exchange; a single speaker with `&` and `<` in the text); heading `== ''[[w:Game Two|Game Two]]'' (2004) ==` holding one group separated by `<Hr width=“50% “/>`.

- [ ] **Step 1: Write failing tests**, loading fixtures with `json.load`:
  - `test_character_sections`: source without `section`. Expect exactly the GLaDOS and short Announcer quotes; speakers are the headings; `year == 2011`; nothing from Dialogue or External links; the over-limit bullet is absent; stage direction removed from text.
  - `test_speaker_lines_section_filter`: source `section: "Game One (1998)"`. Expect three candidates: two from the first group (speaker line and continuation, same speaker), one from the third group; none from the exchange or the `::` note; `year == 1998`; `&` and `<` present in decoded text.
  - `test_year_override_wins`: source `year: 1999` on the speaker-lines page, section Game One. All candidates have `year == 1999`.
  - `test_no_year_flag`: speaker-lines page, no section, no override. Candidates from Game One get 1998 and Game Two get 2004 (heading year per section). Then, in the test, replace ` (2004)` with an empty string in the page's wikitext: the Game Two candidates have `year is None` and `"no_year" in flags`.
  - `test_bullet_without_speaker_in_section_mode`: a bullet under a series-page heading gets `speaker is None` and `"no_speaker" in flags`.
  - `test_id_stable_across_revids`: extract the same page with `revid` 1 and 2. Ids are equal; `source_url` ends with `oldid=1` and `oldid=2` respectively.
  - `test_ids_and_slugs`: `game_id == slug(source["game"])`, `series_id == slug(source["series"])`, `art == source["art"]`.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_extract.py -q`. Expected: FAIL, module not found.

- [ ] **Step 3: Implement `tools/extract.py`.** Rules, applied per section:
  - Skip headings (case-insensitive): `dialogue`, `external links`, `see also`, `cast`, `taglines`, `references`, and the preamble `""`.
  - With `source.section`: keep only the section whose cleaned heading equals it; the year candidate is `heading_year(heading)`. Without: all non-skipped sections; the year candidate is `heading_year(heading)` or `category_year(categories)`. An override `source.year` always wins.
  - Ignore lines starting with `[[File:` and lines starting with `::`.
  - Bullet lines `* text`: if the text starts with `'''Name''':`, that is the speaker; else the speaker is the heading when no `section` is set, otherwise `None`.
  - Speaker-line groups: split the section on `<hr[^>]*>` (case-insensitive). In a group, `^:\s*'''(.+?)'''\s*:\s*(.*)$` starts a speaker; `^:\s*(.*)$` continues the current speaker (ignored if none yet). A group with more than one distinct speaker is dropped whole.
  - Each quote text goes through `clean`; drop it if empty or longer than `max_len`. Clean speaker names too.

- [ ] **Step 4: Run** the same command. Expected: all pass.

- [ ] **Step 5: Commit** `git add tools/extract.py tests && git commit -m "Add Wikiquote extractor"`

---

### Task 3: Fetch and collect

**Files:**
- Create: `tools/fetch.py`
- Test: `tests/test_fetch.py`

**Interfaces:**
- Consumes: `extract`, `slug`.
- Produces:
  - `API_URL = "https://en.wikiquote.org/w/api.php"`
  - `class FetchError(Exception)`
  - `user_agent() -> str`: `"trmnl-game-quotes/0.1 (" + os.environ["WIKIQUOTE_CONTACT"] + ")"`; raises `FetchError("Set WIKIQUOTE_CONTACT to an email or URL")` when unset.
  - `fetch_page(title: str, session, cache_dir: Path, refresh: bool = False, sleep=time.sleep) -> dict` returning the `page` shape from Task 2. It reads `cache_dir / f"{slug(title)}.json"` when present and `refresh` is false; otherwise calls `session.get(API_URL, params=..., headers={"User-Agent": user_agent()}, timeout=30)`, raises `FetchError` on an `error` key or a non-200 status, saves the normalised page to cache, then calls `sleep(1.0)`. Category names come from `parse.categories[*].category`.
  - `merge_candidates(existing: dict[str, dict], new: list[dict]) -> dict[str, dict]` keyed by id; new values replace old for the same id.
  - `main(argv: list[str] | None = None) -> int`: reads `sources/games.yaml`, fetches each unique `page` once, extracts per source, merges into `review/candidates.json` (written sorted by id, indent 2), prints a count of candidates added. Flag `--refresh`.

- [ ] **Step 1: Write failing tests** using a fake session class with a `get` method that records calls and returns an object with `status_code` and `json()`:
  - `test_fetch_uses_params_and_caches(tmp_path, monkeypatch)`: sets `WIKIQUOTE_CONTACT`. First call hits the session once with `params` including `action=parse`, `page=<title>`, `redirects=1`, `formatversion=2`; second call returns the cached result without a second `get`.
  - `test_fetch_refresh_bypasses_cache`.
  - `test_fetch_api_error_raises`: response `{"error": {"code": "missingtitle"}}` raises `FetchError`.
  - `test_user_agent_requires_contact`: env var unset raises `FetchError`.
  - `test_merge_keeps_existing_and_adds_new`.
  All tests pass `sleep=lambda s: None`.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_fetch.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement `tools/fetch.py`** to the interface above. `if __name__ == "__main__": raise SystemExit(main())` so it runs as `python3 -m tools.fetch`.

- [ ] **Step 4: Run** the same command. Expected: 5 passed.

- [ ] **Step 5: Commit** `git add tools/fetch.py tests/test_fetch.py && git commit -m "Add Wikiquote fetcher with cache"`

---

### Task 4: Review CLI

**Files:**
- Create: `tools/review.py`
- Test: `tests/test_review.py`

**Interfaces:**
- Produces:
  - Decision record: `{"status": "approved" | "rejected", "edits": {"speaker"?: str, "text"?: str, "year"?: int}}` stored in `review/decisions.json` keyed by candidate id.
  - `pending(candidates: dict, decisions: dict) -> list[dict]`: candidates without a decision, sorted by `(game, id)`.
  - `apply_edits(candidate: dict, decision: dict) -> dict`: a copy with edits applied and `flags` recomputed (`no_speaker` if speaker is falsy, `no_year` if year is None).
  - `run(candidates_path: Path, decisions_path: Path, input_fn=input, print_fn=print) -> int`: for each pending candidate prints text, speaker, game, year, source URL and flags, then reads one of `a` (approve), `r` (reject), `e` (edit), `s` (skip), `q` (quit). `e` prompts for speaker, text and year in turn; an empty answer keeps the value; a non-integer year re-prompts; it then asks again for a/r/s/q. `a` on a candidate still flagged after edits prints `Needs a speaker and a year before approval` and asks again. Decisions are written after every answer. Returns the number of decisions made.
  - `main()` uses the default paths under `review/`.

- [ ] **Step 1: Write failing tests** with scripted `input_fn` (an iterator's `__next__`) and a list-appending `print_fn`:
  - `test_pending_excludes_decided`
  - `test_approve_and_reject_saved`: answers `["a", "r"]` for two candidates; decisions file has both statuses.
  - `test_edit_then_approve`: a `no_speaker` candidate; answers `["e", "GLaDOS", "", "", "a"]`; saved edits `{"speaker": "GLaDOS"}` and status approved.
  - `test_flagged_cannot_be_approved`: answers `["a", "r"]`; the warning text appears and the status is rejected.
  - `test_quit_stops_and_keeps_earlier`: answers `["a", "q"]` over three candidates; one decision saved.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_review.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement `tools/review.py`** to the interface.

- [ ] **Step 4: Run** the same command. Expected: 5 passed.

- [ ] **Step 5: Commit** `git add tools/review.py tests/test_review.py && git commit -m "Add review CLI"`

---

### Task 5: Art library and build

**Files:**
- Create: `art/*.txt` (20 motifs: `sword`, `shield`, `castle`, `crown`, `skull`, `ghost`, `starship`, `planet`, `robot`, `lab-flask`, `wrench`, `potion`, `key`, `heart`, `tree`, `mountain`, `city`, `car`, `controller`, `book`), `tools/build.py`, `plugin/src/settings.yml`
- Test: `tests/test_build.py`

**Interfaces:**
- Consumes: Task 4 `apply_edits`, decision format.
- Produces:
  - `class ArtError(Exception)`; `load_art(art_dir: Path) -> dict[str, str]` keyed by file stem, trailing newline stripped; raises `ArtError` naming the file for non-ASCII, more than 22 columns or more than 10 rows.
  - `approved_quotes(candidates: dict, decisions: dict) -> list[dict]`: approved candidates with edits applied, without `flags`; skips any still flagged; sorted by `(series, game, id)`.
  - `build_dataset(quotes: list[dict], art: dict[str, str], now: datetime) -> dict`: `{"version": 1, "generated_at": ISO UTC with Z, "attribution": "Quotes from Wikiquote, CC BY-SA 4.0", "art": <only keys used by quotes>, "quotes": quotes}`; raises `ArtError` if a quote names an art key that does not exist.
  - `option_lists(quotes) -> tuple[list[dict], list[dict]]`: series and games options as `[{label: id}]`, sorted by label, unique. Game labels with the same name in different series are disambiguated as `Game (Series)`.
  - `update_settings(settings_path: Path, quotes) -> None`: replaces `options` of the `series` and `games` custom fields, leaves everything else as loaded, writes with `yaml.safe_dump(sort_keys=False, allow_unicode=True)`.
  - `main() -> int`: reads `review/*.json`, `art/`, writes `dist/quotes.json` (indent 2, `ensure_ascii=False`), updates `plugin/src/settings.yml`, prints counts. Exits 1 with the error message on `ArtError`.

Initial `plugin/src/settings.yml` (hand-written, then maintained by `update_settings`): `name: Game Quotes`, `strategy: polling`, `refresh_interval: 60`, `polling_verb: GET`, `polling_url: https://raw.githubusercontent.com/GITHUB_USER/trmnl-game-quotes/main/dist/quotes.json`, `no_screen_padding: 'no'`, `dark_mode: 'no'`, and `custom_fields`:
  - `author_bio` field: describes the plugin in one paragraph, credits Wikiquote and CC BY-SA 4.0, `category: games`.
  - `mode`: select, options `[{"Random from all games": random}, {"From chosen series": series}, {"From chosen games": games}]`, `default: random`.
  - `series`: select, `multiple: true`, `optional: true`, help text `Used when the mode is From chosen series. Hold Ctrl or Cmd to pick more than one.`, options generated.
  - `games`: same pattern for games.
  - `show_art`: boolean, `default: true`, name `Show ASCII art`.

- [ ] **Step 1: Write failing tests:**
  - `test_load_art_ok(tmp_path)`; `test_load_art_rejects_wide`, `_tall`, `_non_ascii` (art containing `é` is rejected, Review Focus 5).
  - `test_repo_art_is_valid`: `load_art(Path("art"))` succeeds and has 20 keys.
  - `test_approved_applies_edits_and_skips_flagged`.
  - `test_build_dataset_shape`: exact top-level keys, attribution string, only used art keys, `generated_at == "2026-12-17T12:00:00Z"` for that `now`.
  - `test_build_dataset_missing_art_raises`.
  - `test_option_lists_sorted_unique_and_disambiguated`.
  - `test_update_settings_replaces_only_options(tmp_path)`: copy of the real settings file; after update the `mode` field is unchanged and the `series` options equal `option_lists(...)[0]`.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_build.py -q`. Expected: FAIL.

- [ ] **Step 3: Draw the 20 motifs.** Generic objects only, each within 22 by 10, ASCII only. Then implement `tools/build.py` to the interface.

- [ ] **Step 4: Run** `python3 -m pytest -q`. Expected: all tests in the repo pass.

- [ ] **Step 5: Commit** `git add art tools/build.py plugin/src/settings.yml tests/test_build.py && git commit -m "Add art library, build step and plugin settings"`

---

### Task 6: Serverless pick function

**Files:**
- Create: `plugin/serverless/pick.js`
- Test: `plugin/serverless/pick.test.js`

**Interfaces:**
- Consumes: `dist/quotes.json` shape (Task 5) as top-level keys of `input`, and `input.trmnl.plugin_settings.custom_fields_values`.
- Produces: `function run(input)` returning `{ quote, art, attribution, fallback }` (`art` is the motif string or `null`), or `{ quote: null, art: null, attribution, fallback: false, error: "No quotes available" }` when `input.quotes` is missing or empty. Helpers `toList(value) -> string[]` (array as is; string split on commas and trimmed; anything else `[]`), `toBool(value, dflt) -> boolean` (`true`/`"true"` true, `false`/`"false"` false, else `dflt`), `filterQuotes(quotes, settings) -> { pool, fallback }`. The file ends with `if (typeof module !== "undefined") { module.exports = { run, toList, toBool, filterQuotes }; }` so the same file pastes into TRMNL unchanged. `run` takes an optional second argument `rand = Math.random` for tests.

- [ ] **Step 1: Write failing tests** with `node:test` and `node:assert/strict`, on a three-quote fixture across two series:
  - `random mode picks from all` (with `rand` returning 0.99, the last quote is chosen).
  - `series mode filters by series_id`.
  - `games mode filters by game_id`.
  - `comma string multi-select works` (`series: "a, b"`; Review Focus 1).
  - `show_art string false hides art` (`show_art: "false"` gives `art === null`; Review Focus 1).
  - `unknown ids fall back to all` (`series: ["gone"]` gives a quote and `fallback === true`; Review Focus 2).
  - `empty selection falls back` (`mode: "series"` with no series).
  - `missing settings defaults to random with art`.
  - `no quotes returns error object`.

- [ ] **Step 2: Run** `node --test plugin/serverless/pick.test.js`. Expected: FAIL, cannot find module.

- [ ] **Step 3: Implement `plugin/serverless/pick.js`.** No dependencies and no `async`; plain ES2020.

- [ ] **Step 4: Run** `node --test plugin/serverless/pick.test.js`. Expected: 9 passed.

- [ ] **Step 5: Commit** `git add plugin/serverless && git commit -m "Add serverless quote picker"`

---

### Task 7: Templates and preview

**Files:**
- Create: `plugin/src/full.liquid`, `half_horizontal.liquid`, `half_vertical.liquid`, `quadrant.liquid`, `plugin/preview/sample.json`, `tools/preview.py`, `.trmnlp.yml`
- Test: `tests/test_preview.py`

**Interfaces:**
- Consumes: the `run` output shape (Task 6) as Liquid variables `quote`, `art`, `attribution`, `fallback`, `error`.
- Produces: `render(layout: str, data: dict) -> str` (HTML string, python-liquid against `plugin/src/<layout>.liquid`) and `main()` that writes `preview-out/<layout>.html` and, when Playwright's Chromium is available, `preview-out/<layout>.png` at 800 by 480 (half layouts inside the matching size box: 800x240, 400x480; quadrant 400x240). Each HTML file links `https://trmnl.com/css/latest/plugins.css` and wraps the template in `<div class="screen"><div class="view view--<layout>">...</div></div>`, matching how TRMNL wraps private plugin markup.

Template rules:
- Start each template at `<div class="layout">`; the TRMNL editor supplies `screen` and `view`.
- Every text output uses `| escape` (Review Focus 3).
- Credit line, exactly: `{{ quote.speaker | escape }}, {{ quote.game | escape }} ({{ quote.year }})`.
- `full`: two columns. Left: the quote (class `value`), then the credit (class `label`). Right: art in `<pre class="gq-art">` inside a bordered box, only `{% if art %}`. Footer `title_bar` with title `Game Quotes` and instance `{{ attribution }}`.
- `half_horizontal`: as full; art only when `quote.text.size <= 110`.
- `half_vertical` and `quadrant`: no art; quote truncated with `truncate: 140` (half vertical) and `truncate: 90` (quadrant).
- Each template carries `<style>.gq-art{font-family:"DejaVu Sans Mono","Liberation Mono","Courier New",monospace;white-space:pre;line-height:1.1;margin:0}</style>`.
- `{% if error %}` shows the error text in place of the quote.
- `{% if fallback %}` adds a small label `Showing all games: your selection matched nothing`.
- `sample.json` holds one quote whose text contains `<b>`, `&` and `"`, plus `lab-flask` art. `.trmnlp.yml` loads the same values under `variables:` for anyone using trmnlp.

- [ ] **Step 1: Write failing tests:**
  - `test_full_escapes_and_credits`: `render("full", sample)` contains `&lt;b&gt;`, `&amp;` and the exact credit line; does not contain `<b>`.
  - `test_full_shows_art_and_hides_when_null`.
  - `test_quadrant_truncates_and_has_no_art`.
  - `test_error_and_fallback_messages`.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_preview.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement the four templates and `tools/preview.py`.**

- [ ] **Step 4: Run** `python3 -m pytest -q`. Expected: all pass.

- [ ] **Step 5: Visual check.** Run `python3 -m tools.preview` (install Chromium first with `python3 -m playwright install chromium` if missing). Open each PNG and confirm the art columns line up, nothing is cut off, and the credit line is readable. If `trmnl.com` CSS cannot load from the workspace, record that the check covered layout and art alignment only, and leave the styled check to TRMNL's own preview (Task 8 runbook).

- [ ] **Step 6: Commit** `git add plugin .trmnlp.yml tools/preview.py tests/test_preview.py && git commit -m "Add templates and local preview"`

---

### Task 8: Starter list, end-to-end test and runbook

**Files:**
- Create: `sources/games.yaml`, `tests/test_end_to_end.py`, `README.md`, `LICENSE` (MIT, code), `DATA-LICENSE.md` (CC BY-SA 4.0 for `dist/` and `review/`, crediting Wikiquote contributors)

**Interfaces:**
- Consumes: every earlier task.

- [ ] **Step 1: Write `sources/games.yaml`** with 15 entries across at least 8 series. Confirm each `page` resolves by opening `https://en.wikiquote.org/w/api.php?action=parse&page=<title>&prop=revid&format=json&formatversion=2&redirects=1` in the browser; for a redirect into a series page, use the series title and set `section` to the exact cleaned heading. Each entry names an art key that exists.

- [ ] **Step 2: Write the end-to-end test `test_pipeline(tmp_path)`:** copy both Task 2 fixtures into `tmp_path/cache` under their `slug(title)` names; call `fetch_page` for each with a session whose `get` raises (proving the cache is used); `extract` and `merge_candidates`; write candidates and run `review.run` with scripted input that answers `a` for unflagged and `r` for flagged candidates; build with `approved_quotes`, `load_art(Path("art"))` and `build_dataset`; write the dataset to `tmp_path/quotes.json`; then `subprocess.run(["node", "-e", "const {run}=require('./plugin/serverless/pick.js');const d=require(process.argv[1]);d.trmnl={plugin_settings:{custom_fields_values:{}}};console.log(JSON.stringify(run(d)))", str(tmp_path / "quotes.json")])` and assert the printed result has a quote with `speaker`, `game` and `year`. Also assert `test_games_yaml_valid`: every entry has `page`, `game`, `series`, `art`, and every `art` key exists in `art/`.

- [ ] **Step 3: Run** `python3 -m pytest -q && node --test plugin/serverless/pick.test.js`. Expected: all pass.

- [ ] **Step 4: Write `README.md`** as a runbook: purpose; one-off setup (Python venv, `pip install -e .`, `export WIKIQUOTE_CONTACT=...`); the cycle `python3 -m tools.fetch`, `python3 -m tools.review`, `python3 -m tools.build`, commit and push `dist/quotes.json`; creating the private plugin in TRMNL (Polling strategy, polling URL, paste `settings.yml` custom fields into Form Fields, paste each template into its Markup tab, paste `pick.js` into the Serverless tab with Node, Save, Force Refresh); verification (TRMNL preview shows a quote, the art lines up, changing Mode changes the pool); known pitfalls (Wikiquote formats vary so review everything; select options change only after a rebuild and re-paste of Form Fields; monospace fallback via `@font-face` if alignment is off); rollback (revert the commit of `dist/quotes.json`, TRMNL picks it up at the next refresh).

- [ ] **Step 5: Commit** `git add sources tests README.md LICENSE DATA-LICENSE.md && git commit -m "Add starter games list, end-to-end test and runbook"`
