const test = require("node:test");
const assert = require("node:assert/strict");
const { run, toList, toBool, filterQuotes } = require("./pick.js");

function q(id, game_id, series_id) {
  return { id, text: "t" + id, speaker: "S", game: game_id, game_id, series: series_id, series_id, year: 2000, art: "flask", source_url: "u" };
}

function fixture(settings) {
  return {
    attribution: "Quotes from Wikiquote, CC BY-SA 4.0",
    art: { flask: "ART" },
    quotes: [q("1", "g1", "a"), q("2", "g2", "a"), q("3", "g3", "b")],
    trmnl: { plugin_settings: { custom_fields_values: settings } },
  };
}

test("random mode picks from all", () => {
  const r = run(fixture({ mode: "random" }), () => 0.99);
  assert.equal(r.quote.id, "3");
  assert.equal(r.fallback, false);
  assert.equal(r.art_text, "ART");
});

test("series mode filters by series_id", () => {
  for (const v of [0, 0.99]) {
    const r = run(fixture({ mode: "series", series: ["a"] }), () => v);
    assert.equal(r.quote.series_id, "a");
    assert.equal(r.fallback, false);
  }
});

test("games mode filters by game_id", () => {
  const r = run(fixture({ mode: "games", games: ["g2"] }), () => 0.99);
  assert.equal(r.quote.id, "2");
});

test("comma string multi-select works", () => {
  const r = run(fixture({ mode: "series", series: "a, b" }), () => 0.99);
  assert.equal(r.quote.id, "3");
  assert.equal(r.fallback, false);
  assert.deepEqual(toList("a, b,,"), ["a", "b"]);
  assert.deepEqual(toList(["x"]), ["x"]);
  assert.deepEqual(toList(5), []);
});

test("show_art string false hides art", () => {
  const r = run(fixture({ mode: "random", show_art: "false" }));
  assert.equal(r.art_text, null);
  assert.equal(toBool(false, true), false);
  assert.equal(toBool("true", false), true);
  assert.equal(toBool(undefined, true), true);
});

test("unknown ids fall back to all", () => {
  const r = run(fixture({ mode: "series", series: ["gone"] }));
  assert.ok(r.quote);
  assert.equal(r.fallback, true);
});

test("empty selection falls back", () => {
  const r = run(fixture({ mode: "series" }));
  assert.ok(r.quote);
  assert.equal(r.fallback, true);
  const f = filterQuotes(fixture({}).quotes, { mode: "games", games: [] });
  assert.equal(f.pool.length, 3);
  assert.equal(f.fallback, true);
});

test("missing settings defaults to random with art", () => {
  const r = run({ quotes: [q("1", "g1", "a")], art: { flask: "ART" } });
  assert.equal(r.quote.id, "1");
  assert.equal(r.art_text, "ART");
  assert.equal(r.fallback, false);
  assert.equal(r.attribution, "Quotes from Wikiquote, CC BY-SA 4.0");
});

test("no quotes returns error object", () => {
  for (const input of [{}, { quotes: [] }]) {
    const r = run(input);
    assert.equal(r.quote, null);
    assert.equal(r.art_text, null);
    assert.equal(r.fallback, false);
    assert.equal(r.error, "No quotes available");
  }
});

test("random mode leaves out quotes marked random: false", () => {
  const data = fixture({ mode: "random" });
  data.quotes[2].random = false;
  for (const v of [0, 0.5, 0.99]) {
    assert.notEqual(run(data, () => v).quote.id, "3");
  }
});

test("a chosen series or game keeps quotes marked random: false", () => {
  const data = fixture({ mode: "series", series: ["b"] });
  data.quotes[2].random = false;
  assert.equal(run(data, () => 0).quote.id, "3");
  data.trmnl.plugin_settings.custom_fields_values = { mode: "games", games: ["g3"] };
  assert.equal(run(data, () => 0).quote.id, "3");
});

test("fallback picks from the random pool", () => {
  const quotes = fixture({}).quotes;
  quotes[2].random = false;
  const f = filterQuotes(quotes, { mode: "series", series: ["gone"] });
  assert.equal(f.fallback, true);
  assert.deepEqual(f.pool.map((x) => x.id), ["1", "2"]);
});

test("random mode uses every quote if none are in the random pool", () => {
  const quotes = fixture({}).quotes.map((x) => ({ ...x, random: false }));
  assert.equal(filterQuotes(quotes, {}).pool.length, 3);
});

function strongFixture(settings) {
  const data = fixture(settings);
  data.quotes[0].strong = true;
  data.quotes[2].strong = true;
  return data;
}

function picks(data) {
  return [...new Set([0, 0.4, 0.99].map((v) => run(data, () => v).quote.id))];
}

test("strong language is hidden by default in every mode", () => {
  assert.deepEqual(picks(strongFixture({})), ["2"]);
  assert.deepEqual(picks(strongFixture({ mode: "series", series: ["a"] })), ["2"]);
  assert.deepEqual(picks(strongFixture({ mode: "games", games: ["g1", "g2"] })), ["2"]);
  for (const v of [true, "true", "", null]) {
    assert.deepEqual(picks(strongFixture({ hide_strong_language: v })), ["2"]);
  }
});

test("turning the filter off shows strong language", () => {
  for (const v of [false, "false"]) {
    assert.deepEqual(picks(strongFixture({ hide_strong_language: v })), ["1", "2", "3"]);
  }
});

test("a choice with only strong language falls back to clean quotes", () => {
  const r = run(strongFixture({ mode: "games", games: ["g3"] }), () => 0.99);
  assert.equal(r.quote.id, "2");
  assert.equal(r.fallback, true);
});

test("strong language is never shown because nothing else is left", () => {
  const data = fixture({});
  data.quotes.forEach((x) => { x.strong = true; });
  const r = run(data);
  assert.equal(r.quote, null);
  assert.equal(r.error, "No quotes available");
  // Clean quotes outside the random pool come before strong ones inside it.
  data.quotes[1].strong = false;
  data.quotes[1].random = false;
  assert.deepEqual(picks(data), ["2"]);
});
