// TRMNL Serverless function: picks one quote according to the plugin settings.
// Pastes into TRMNL unchanged. No imports, no async.

var DEFAULT_ATTRIBUTION = "Quotes from Wikiquote, CC BY-SA 4.0";

function toList(value) {
  if (Array.isArray(value)) return value;
  if (typeof value === "string") {
    return value
      .split(",")
      .map(function (s) { return s.trim(); })
      .filter(function (s) { return s !== ""; });
  }
  return [];
}

function toBool(value, dflt) {
  if (value === true || value === "true") return true;
  if (value === false || value === "false") return false;
  return dflt;
}

// Quotes marked "strong": true hold strong language. They are left out of every
// mode, and of the fallback, unless the user turns the setting off.
function allowedQuotes(quotes, settings) {
  if (!toBool(settings.hide_strong_language, true)) return quotes;
  return quotes.filter(function (q) { return q.strong !== true; });
}

// Quotes marked "random": false are left out of random mode and the fallback,
// but still show when their game or series is chosen.
function randomPool(quotes) {
  var pool = quotes.filter(function (q) { return q.random !== false; });
  return pool.length > 0 ? pool : quotes;
}

function filterQuotes(quotes, settings) {
  var s = settings || {};
  var mode = s.mode;
  var key = null;
  var ids = [];
  if (mode === "series") {
    key = "series_id";
    ids = toList(s.series);
  } else if (mode === "games") {
    key = "game_id";
    ids = toList(s.games);
  } else {
    return { pool: randomPool(quotes), fallback: false };
  }
  var pool = quotes.filter(function (q) { return ids.indexOf(q[key]) !== -1; });
  if (pool.length === 0) return { pool: randomPool(quotes), fallback: true };
  return { pool: pool, fallback: false };
}

function run(input, rand) {
  var random = typeof rand === "function" ? rand : Math.random;
  var data = input || {};
  var attribution = data.attribution || DEFAULT_ATTRIBUTION;
  var quotes = data.quotes;
  var settings =
    (data.trmnl && data.trmnl.plugin_settings && data.trmnl.plugin_settings.custom_fields_values) || {};
  quotes = Array.isArray(quotes) ? allowedQuotes(quotes, settings) : [];
  if (quotes.length === 0) {
    return { quote: null, art_text: null, attribution: attribution, fallback: false, error: "No quotes available" };
  }
  var picked = filterQuotes(quotes, settings);
  var quote = picked.pool[Math.floor(random() * picked.pool.length)];
  var showArt = toBool(settings.show_art, true);
  var art = null;
  if (showArt && data.art && quote.art && typeof data.art[quote.art] === "string") {
    art = data.art[quote.art];
  }
  return { quote: quote, art_text: art, attribution: attribution, fallback: picked.fallback };
}

if (typeof module !== "undefined") { module.exports = { run, toList, toBool, filterQuotes }; }
