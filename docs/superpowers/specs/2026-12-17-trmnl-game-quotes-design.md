# TRMNL Game Quotes: design

Date: 2026-12-17
Status: draft for Joey's approval

## Intent

A TRMNL plugin that shows one video game quote per refresh: the quote, who said it, the game and its release year, and a small ASCII art motif for the game. The user chooses quotes from every game, from chosen series, or from chosen games.

It starts as Joey's private plugin and should be publishable as a public recipe later without redesign. That means nothing on screen may depend on Joey's homelab being up, and every quote must be correctly attributed.

## Goals

- One quote per refresh, filtered by the user's settings.
- Quote, speaker, game and year are accurate. Nothing reaches the dataset without Joey's review.
- Quotes come from Wikiquote, pulled by a script that Joey runs when he wants to add games.
- Works on full, half horizontal, half vertical and quadrant layouts.
- No server to run. The plugin reads a static JSON file from a public GitHub repo.

## Non-goals (v1)

- Fetching from Wikiquote at display time.
- A dropdown with a search box (that needs a live endpoint; see Later).
- Multi-line dialogue exchanges. Single-speaker quotes only.

## Anti-goals

- A wrong speaker, game or year on screen.
- ASCII art that copies a character, logo or box art. Motifs are generic (sword, starship, skull and so on).
- Art that renders misaligned because the font is not monospace.
- Scraping Fandom wikis, whose terms forbid automated retrieval.

## Approaches considered

1. Hand-curated JSON only. Accurate and simple, but slow to grow.
2. Build script plus review (chosen). A script pulls candidates from Wikiquote, Joey approves them, approved quotes are published as a static file. Same plugin as option 1, faster to grow, no server.
3. Live API on regicide.cloud with Postgres and a search endpoint. Best picker, but Joey runs a public service for every recipe user and parsing errors go straight to screens.

Joey chose option 2. Option 3's search endpoint can be added later without changing the data format.

## Components

### 1. Source list: `sources/games.yaml` (Joey edits)

One entry per Wikiquote page:

```yaml
- page: "Portal (video game)"   # exact Wikiquote title
  game: "Portal"                # display name
  series: "Portal"              # display name for the series filter
  art: lab-flask                # key of a file in art/
  year: 2007                    # optional override if the page has no year category
  section: "Half-Life 2 (2004)" # optional: one game's heading on a series page
```

Select values in the plugin are ids that the build generates (lowercase, non-alphanumerics replaced by `_`), written as label/value pairs, so filtering compares ids, never display names.

### 2. Fetch: `tools/fetch.py`

- Calls the MediaWiki API on en.wikiquote.org (`action=parse`, `prop=wikitext|categories|revid`, `formatversion=2`).
- Sends a descriptive User-Agent with contact details, one request per second, and caches the raw response in `cache/` so re-runs are offline.
- Records the revision id so every quote can link to the exact version it came from.

### 3. Extract: `tools/extract.py`

Turns cached wikitext into candidates in `review/candidates.json`. Rules:

- Under a section heading that is a character name, each bullet is a quote by that character.
- A bullet or line starting with a bold name and a colon (`'''Name''': text`) is a quote by that name.
- Dialogue exchanges (several speakers in one item), taglines and quotes with no clear speaker are dropped, or kept only with `speaker: null` so the review step flags them.
- Wiki markup is stripped: links, bold, italics, templates, references.
- Quotes longer than 220 characters are dropped (the limit is a setting).
- Year comes from a `NNNN video games` category, then from the `year` override in `games.yaml`. If neither exists the candidate is flagged.
- Each candidate gets a stable id (a hash of game and normalised text), so re-runs do not create duplicates.

Wikiquote formatting varies between pages. The parser aims to be safe rather than complete: anything uncertain is flagged for review, not guessed.

Formats confirmed on real pages (17 Dec 2026, via the API in a browser):

- Character sections (for example Portal 2): `== GLaDOS ==` followed by `* quote` bullets. A section headed `Dialogue` holds exchanges and is skipped, as are `External links`, `See also`, `Cast` and `Taglines`.
- Speaker lines (for example Half-Life): `: '''Name''': text`, where the name may be a link (`'''[[w:Wallace Breen|Wallace Breen]]'''`). Groups are separated by `<hr ...>` tags in several spellings. Within a group, any `:` line with no speaker continues the previous speaker. `::` lines are notes and are skipped. A group with more than one speaker is a dialogue exchange and is skipped.
- Series pages hold several games, one per heading such as `== ''[[w:Half-Life 2|Half-Life 2]]'' (2004) ==`. A `games.yaml` entry can name a `section`, and the year can come from that heading.
- Some titles redirect (Half-Life 2 redirects to a section of Half-Life), so the fetch follows redirects.
- Stage directions appear as `''[...]''` and are removed. Text uses HTML entities such as `&hellip;` and `&ndash;`, which are decoded.
- Year categories look like `2011_video_games`.

Year order of preference: `year` override in games.yaml, then the section heading, then the year category.

### 4. Review: `tools/review.py`

A command-line walk through new candidates. For each one it shows the text, speaker, game, year and source link. Joey presses approve, reject, edit (speaker, text or year) or skip. Decisions are saved in `review/decisions.json` by candidate id, so only new candidates are shown next time.

### 5. Build: `tools/build.py`

- Writes approved quotes to `dist/quotes.json` (schema below).
- Regenerates the series and games option lists in the plugin's `settings.yml`, so the dropdowns always match the data.
- Checks every art file: ASCII only, at most 22 columns and 10 rows. The build fails if one does not fit.

### 6. Data file: `dist/quotes.json`

```json
{
  "version": 1,
  "generated_at": "2026-12-17T12:00:00Z",
  "attribution": "Quotes from Wikiquote, CC BY-SA 4.0",
  "art": { "lab-flask": "...ascii..." },
  "quotes": [
    {
      "id": "a1b2c3d4",
      "text": "...",
      "speaker": "...",
      "game": "Portal",
      "series": "Portal",
      "year": 2007,
      "art": "lab-flask",
      "source_url": "https://en.wikiquote.org/w/index.php?oldid=..."
    }
  ]
}
```

Art is stored once per motif, not per quote, to keep the file small.

A quote may also carry `"random": false`. The build sets it on quotes of a game whose `sources/games.yaml` entry has a `random_pool`, for every quote not in that pool, so a game with a very large page does not crowd out the others in random mode.

### 7. ASCII art: `art/*.txt`

A library of about 20 generic motifs, each at most 22 by 10 characters, plain ASCII. Several games can share one motif. No characters, logos or box art.

### 8. The TRMNL plugin: `plugin/`

Strategy: Polling. Polling URL: the raw GitHub URL of `dist/quotes.json`. Default refresh: 60 minutes.

Form fields (`plugin/src/settings.yml`):

- `mode` (select): Random from all games, From chosen series, From chosen games. Default: random.
- `series` (select, multiple): generated from the data.
- `games` (select, multiple): generated from the data.
- `show_art` (boolean): default true.
- `hide_strong_language` (boolean): default true.
- `author_bio`: what the plugin does, the source and the licence.

Serverless (Node 20, `plugin/serverless/pick.js`, pasted into the Serverless tab):

- Reads `input.quotes`, `input.art` and the form values from `input.trmnl.plugin_settings.custom_fields_values`.
- Leaves out quotes with `"strong": true` in every mode, and in the fallback, unless `hide_strong_language` is off. The build sets that flag from a word list.
- Filters by mode. If the filter matches nothing (for example "chosen series" with none ticked), it picks from all quotes and sets `fallback: true`.
- Random mode and the fallback leave out quotes with `"random": false`. These still show when their game or series is chosen.
- Picks one quote at random and returns `{ quote, art_text, attribution, fallback }`. The art key is `art_text`, not `art`, so it cannot clash with the polled top-level `art` dictionary if TRMNL merges Serverless output into the polled data. Because the pick changes every run, the rendered screen changes on every refresh even though the JSON file does not.

Templates (`plugin/src/*.liquid`):

- Full: the quote large on the left, then `Speaker, Game (Year)`, with the art in a bordered box on the right. A small footer shows the attribution.
- Half horizontal: as full, with the art smaller or hidden if the quote is long.
- Half vertical and quadrant: no art. The whole quote is shown, in a smaller size when it is long.
- The art block uses `<pre>` with a forced monospace font. The TRMNL Framework's own fonts are proportional pixel fonts and must not be used for the art.

## Licensing and attribution

- Wikiquote text is CC BY-SA. The published `quotes.json` carries the attribution line and a per-quote source link, and the repo's data is licensed CC BY-SA 4.0. Code is MIT.
- The dialogue itself belongs to the game studios. Quotes stay short and are always attributed. This is a judgement, not legal advice.

## Testing

- `extract.py`: pytest against fixture wikitext covering character sections, bold-name lines, dialogue to drop, missing year and markup stripping.
- `build.py`: pytest for schema output, option-list generation and art size checks.
- `pick.js`: `node --test` for each mode, empty filters, fallback and the shape of the returned object.
- Templates: `trmnlp serve` (Docker) with sample data, checking each layout and that the art lines up.

## Known unknowns

1. The workspace cannot reach Wikiquote directly, so the fetcher's network call is first run on Joey's machine. The page formats were checked through a browser (see Extract) and the fixtures copy that markup, with invented text.
2. The Serverless docs show top-level keys of the polled JSON appearing on `input`, but do not show the full object. The first save in the TRMNL editor confirms it.
3. Which monospace fonts the TRMNL renderer has is not documented. If a generic `monospace` stack does not line up in the preview, load a monospace webfont with `@font-face`.

## Later

- A searchable game picker: an `xhrSelectSearch` field backed by an n8n webhook on regicide.cloud that searches the same data.
- Dialogue exchanges as a second quote type.
- Submit as a public recipe once the dataset is a reasonable size.

## Repo layout

```
sources/games.yaml
tools/fetch.py  extract.py  review.py  build.py
tests/          (pytest and node tests, fixtures)
art/*.txt
cache/          (git-ignored)
review/candidates.json  decisions.json
dist/quotes.json
plugin/src/settings.yml  full.liquid  half_horizontal.liquid  half_vertical.liquid  quadrant.liquid  shared.liquid
plugin/serverless/pick.js
.trmnlp.yml
```

## Builder's calls (made during design, open to change)

- Python 3.11 or later for the tools, run on Joey's PC or the NAS.
- 220-character quote limit, 22 by 10 art limit, 60-minute refresh.
- Single-speaker quotes only in v1.
- The starter `games.yaml` holds about 15 well-known games for Joey to edit.
