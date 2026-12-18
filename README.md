# TRMNL Game Quotes

A TRMNL plugin that shows one quote from a video game, with the speaker, the
game, its year of release and a small piece of ASCII art. The user chooses all
games, one or more series, or particular games.

The project has two halves. A Python toolchain runs on your own machine: it
fetches Wikiquote pages, extracts candidate quotes, lets you review them and
builds `dist/quotes.json`. That file is published on GitHub. The TRMNL plugin
polls it, and a small serverless function filters it by the user's settings and
picks one quote.

## One-off setup

Prerequisites: Python 3.11 or later, git, and Node 20 or later (only to run the
plugin tests). All commands in this file run from the repository root.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,preview]'
python3 -m playwright install chromium   # optional, only for local previews
export WIKIQUOTE_CONTACT="you@example.com"
```

`WIKIQUOTE_CONTACT` is an email address or URL. It is sent in the User-Agent
header, which Wikimedia asks of automated clients. Fetching stops with an error
if it is not set.

The repository must stay public: TRMNL fetches `dist/quotes.json` from
`https://raw.githubusercontent.com/ReginaldCide/TRMNL-Game-Quotes/main/dist/quotes.json`
(the `polling_url` in `plugin/src/settings.yml`) without signing in.

## The update cycle

```
python3 -m tools.fetch     # fetch pages (cached in cache/), write review/candidates.json
python3 -m tools.review    # approve, reject, edit or skip each new candidate
python3 -m tools.build     # write dist/quotes.json and refresh the select options
git add dist review plugin/src/settings.yml plugin/src/form_fields.yml
git commit -m "Update quotes"
git push
```

Add games by editing `sources/games.yaml`. Each entry has `page` (the Wikiquote
page title), `game`, `series` and `art` (a file name in `art/`, without
`.txt`). Add `section` when the page covers several games, using the heading
text without markup, for example `Half-Life 2 (2004)`. Use `python3 -m
tools.fetch --refresh` to ignore the cache.

To stop one game crowding out the rest in random mode, add `random_pool` to
its entry: a list of quote ids, each in double quotes. Only those quotes appear
in random mode, but all the game's approved quotes appear when the game or its
series is chosen. Deus Ex uses this because its Wikiquote page is far larger
than the others. The build prints how many quotes are in random mode and warns
about any id that matches no approved quote.

The build marks quotes that contain strong language with `"strong": true`, using
the word list `STRONG_LANGUAGE` in `tools/build.py`. The plugin hides them in
every mode unless the user turns off "Hide strong language". The build names any
game that has no other quotes.

The tests run with:

```
python3 -m pytest -q
node --test plugin/serverless/pick.test.js
```

`python3 -m tools.preview` is an optional local check. It renders the four
templates from `plugin/preview/sample.json` into `preview-out/`, each for the
original TRMNL, TRMNL X and TRMNL X in portrait (and takes
screenshots if Playwright and a browser are installed).

## Creating the private plugin in TRMNL

Before you start, build and push the data: run the update cycle above so that
`dist/quotes.json` exists on GitHub. Otherwise the polling URL returns 404.

To have a Claude in Chrome session do the setup, point it at
`docs/trmnl-browser-setup.md`. It covers every field, the paste method and the
checks.

1. In TRMNL, go to Plugins, then Private Plugin, and create a new one.
2. Set the strategy to Polling and the refresh interval to 60 minutes.
3. Set the polling URL to the raw GitHub address of `dist/quotes.json`, as in
   `plugin/src/settings.yml`.
4. Paste `plugin/src/form_fields.yml` into Form Fields. The build writes it:
   it is the list under `custom_fields:` in `plugin/src/settings.yml`.
5. Paste each file in `plugin/src/` into its matching Markup tab: `full.liquid`,
   `half_horizontal.liquid`, `half_vertical.liquid` and `quadrant.liquid`.
6. Paste `plugin/serverless/pick.js` into the Serverless tab, with Node
   selected.
7. Save, then check the first save. In the Markup editor's variables or data
   view, confirm that the polled `quotes` and
   `trmnl.plugin_settings.custom_fields_values` appear, and that the
   Serverless output has `quote.text`. If not, stop and adjust
   `plugin/serverless/pick.js` to match what TRMNL provides.
8. Use Force Refresh.

## Verification

- The TRMNL preview shows a quote with its speaker, game and year.
- The art lines up in its columns.
- Changing Mode between random, series and games changes the pool the quote
  comes from. A saved series or game that no longer exists falls back to all
  quotes rather than showing nothing.
- Random mode and the fallback leave out quotes marked `"random": false`.
  Choosing their game or series brings them back.
- Quotes marked `"strong": true` never appear, in any mode, while Hide strong
  language is on.

## Known pitfalls

- TRMNL rejects the whole Form Fields list if any entry, `author_bio`
  included, lacks `keyname`, `field_type` or `name`. The build checks this and
  stops with an error naming the entry.
- Wikiquote formats vary from page to page, so review every candidate. Quotes
  missing a speaker or year cannot be approved until you edit them.
- A game that produces no quotes usually means its `section` does not match
  the heading on the Wikiquote page exactly. Open the page, copy the heading
  text without formatting and update `sources/games.yaml`. The fetch step
  prints a warning for each such game.
- The select options for series and games change only after a rebuild and a
  re-paste of Form Fields into TRMNL.
- If the art is misaligned, the fallback font is not monospaced. Add an
  `@font-face` rule for a monospace font in the templates.
- Renaming a game in `sources/games.yaml` changes its ids, so its quotes need
  reviewing again. Approved quotes whose game is no longer listed are skipped
  by the build, which prints how many.
- A series page with a year in each heading (for example `Mass Effect 2
  (2010)`) needs a `section` for each game, otherwise quotes have no speaker.
  The fetch step warns about this.
- A Wikiquote edit changes the revision id but not a quote's id, so approvals
  survive a refetch. If the wording changes, the quote gets a new id and needs
  reviewing again.

## Rollback

Revert the commit that changed `dist/quotes.json` and push. TRMNL picks up the
earlier file at its next refresh.

## Licensing

The code is under the MIT licence (`LICENSE`). The data in `dist/` and
`review/` is under CC BY-SA 4.0 (`DATA-LICENSE.md`). The game dialogue remains
the property of the studios and publishers. Quotes are kept short and are
attributed to their speaker and game.
