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

```
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
python3 -m playwright install chromium   # optional, only for local previews
export WIKIQUOTE_CONTACT="you@example.com"
```

`WIKIQUOTE_CONTACT` is an email address or URL. It is sent in the User-Agent
header, which Wikimedia asks of automated clients. Fetching stops with an error
if it is not set.

After creating a public GitHub repository named `trmnl-game-quotes`, replace
`GITHUB_USER` in `plugin/src/settings.yml` (the `polling_url` line) with your
GitHub username.

## The update cycle

```
python3 -m tools.fetch     # fetch pages (cached in cache/), write review/candidates.json
python3 -m tools.review    # approve, reject, edit or skip each new candidate
python3 -m tools.build     # write dist/quotes.json and refresh the select options
git add dist review plugin/src/settings.yml
git commit -m "Update quotes"
git push
```

Add games by editing `sources/games.yaml`. Each entry has `page` (the Wikiquote
page title), `game`, `series` and `art` (a file name in `art/`, without
`.txt`). Add `section` when the page covers several games, using the heading
text without markup, for example `Half-Life 2 (2004)`. Use `python3 -m
tools.fetch --refresh` to ignore the cache.

The tests run with:

```
python3 -m pytest -q
node --test "plugin/serverless/*.test.js"
```

## Creating the private plugin in TRMNL

1. In TRMNL, go to Plugins, then Private Plugin, and create a new one.
2. Set the strategy to Polling.
3. Set the polling URL to the raw GitHub address of `dist/quotes.json`, as in
   `plugin/src/settings.yml`.
4. Paste the custom fields from `plugin/src/settings.yml` into Form Fields.
5. Paste each file in `plugin/src/` into its matching Markup tab: `full.liquid`,
   `half_horizontal.liquid`, `half_vertical.liquid` and `quadrant.liquid`.
6. Paste `plugin/serverless/pick.js` into the Serverless tab, with Node
   selected.
7. Save, then use Force Refresh.

## Verification

- The TRMNL preview shows a quote with its speaker, game and year.
- The art lines up in its columns.
- Changing Mode between random, series and games changes the pool the quote
  comes from. A saved series or game that no longer exists falls back to all
  quotes rather than showing nothing.

## Known pitfalls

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
