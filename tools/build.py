"""Build dist/quotes.json and the plugin select options from reviewed quotes."""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from tools.review import apply_edits
from tools.wikitext import slug

MAX_COLS = 22
MAX_ROWS = 10
ATTRIBUTION = "Quotes from Wikiquote, CC BY-SA 4.0"
QUOTE_KEYS = ("id", "text", "speaker", "game", "game_id", "series",
              "series_id", "year", "art", "source_url")

# Words that mark a quote as strong language. Whole words only, so "class" and
# "assassin" are safe. The plugin hides these quotes unless the user opts in.
STRONG_LANGUAGE = re.compile(
    r"\b(?:\w*fuck\w*|\w*shit\w*|\w*bitch\w*|bastards?|(?:god)?damn\w*"
    r"|(?:bad|dumb|hard|jack|smart)?ass(?:es|holes?)?|arse(?:s|holes?)?"
    r"|crap\w*|piss\w*|cunts?|dickheads?|cocksuckers?|pricks?|twats?"
    r"|wank\w*|bollocks|whores?|sluts?)\b", re.IGNORECASE)


class ArtError(Exception):
    pass


class FormFieldError(Exception):
    pass


# TRMNL rejects Form Fields unless every entry, author_bio included, has these.
MANDATORY_FIELD_KEYS = ("keyname", "field_type", "name")


def check_form_fields(fields: list[dict]) -> None:
    """Raise FormFieldError if any form field lacks a mandatory key."""
    problems = []
    for index, field in enumerate(fields or [], start=1):
        missing = [key for key in MANDATORY_FIELD_KEYS if not field.get(key)]
        if missing:
            label = field.get("keyname") or "no keyname"
            problems.append(f"field {index} ({label}) is missing {', '.join(missing)}")
    if problems:
        raise FormFieldError(
            "plugin/src/settings.yml custom_fields: " + "; ".join(problems))


def load_art(art_dir: Path) -> dict[str, str]:
    """Read art/*.txt keyed by file stem, validating size and ASCII."""
    art = {}
    for path in sorted(Path(art_dir).glob("*.txt")):
        text = path.read_text(encoding="utf-8").rstrip("\n")
        if any(ch != "\n" and not 32 <= ord(ch) <= 126 for ch in text):
            raise ArtError(f"{path.name}: art must be plain ASCII")
        lines = text.split("\n")
        if len(lines) > MAX_ROWS:
            raise ArtError(f"{path.name}: too tall ({len(lines)} rows, max {MAX_ROWS})")
        widest = max(len(line) for line in lines)
        if widest > MAX_COLS:
            raise ArtError(f"{path.name}: too wide ({widest} columns, max {MAX_COLS})")
        art[path.stem] = text
    return art


def _load_sources(sources_path: Path) -> list[dict]:
    data = yaml.safe_load(Path(sources_path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("games", [])
    return data or []


def allowed_game_ids(sources_path: Path) -> set[str]:
    """Game ids (slug of each entry's game) listed in sources/games.yaml."""
    return {slug(entry["game"]) for entry in _load_sources(sources_path)}


def random_pools(sources_path: Path) -> dict[str, set[str]]:
    """Quote ids allowed in random mode, for games whose entry has random_pool."""
    pools: dict[str, set[str]] = {}
    for entry in _load_sources(sources_path):
        if entry.get("random_pool") is not None:
            pools.setdefault(slug(entry["game"]), set()).update(entry["random_pool"])
    return pools


def mark_random(quotes: list[dict], pools: dict[str, set[str]]) -> list[str]:
    """Set "random": False on quotes left out of random mode.

    A game with a pool keeps only the listed ids in random mode. Its other
    quotes still show when the game or its series is chosen. Returns the pool
    ids that match no quote, sorted.
    """
    found = set()
    for q in quotes:
        pool = pools.get(q["game_id"])
        if pool is None:
            continue
        if q["id"] in pool:
            found.add(q["id"])
        else:
            q["random"] = False
    listed = set().union(*pools.values()) if pools else set()
    return sorted(listed - found)


def mark_strong(quotes: list[dict]) -> None:
    """Set "strong": True on quotes whose text holds strong language."""
    for q in quotes:
        if STRONG_LANGUAGE.search(q["text"]):
            q["strong"] = True


def approved_quotes(candidates: dict, decisions: dict,
                    allowed_game_ids: set[str] | None = None,
                    skipped: list | None = None) -> list[dict]:
    """Approved candidates with edits applied; still-flagged ones are skipped.

    With allowed_game_ids, quotes for other games are skipped and their ids
    appended to the skipped list, if one is given.
    """
    out = []
    for cid, decision in decisions.items():
        if decision.get("status") != "approved" or cid not in candidates:
            continue
        merged = apply_edits(candidates[cid], decision)
        if merged["flags"]:
            continue
        if allowed_game_ids is not None and merged["game_id"] not in allowed_game_ids:
            if skipped is not None:
                skipped.append(cid)
            continue
        out.append({key: merged[key] for key in QUOTE_KEYS})
    return sorted(out, key=lambda q: (q["series"], q["game"], q["id"]))


def build_dataset(quotes: list[dict], art: dict[str, str], now: datetime) -> dict:
    used = {}
    for q in quotes:
        key = q["art"]
        if key not in art:
            raise ArtError(f"quote {q['id']} uses missing art '{key}'")
        used[key] = art[key]
    stamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "version": 1,
        "generated_at": stamp,
        "attribution": ATTRIBUTION,
        "art": used,
        "quotes": quotes,
    }


def option_lists(quotes: list[dict]) -> tuple[list[dict], list[dict]]:
    series = {q["series_id"]: q["series"] for q in quotes}
    games = {}
    for q in quotes:
        games[q["game_id"]] = (q["game"], q["series"])
    label_count = {}
    for name, _ in games.values():
        label_count[name] = label_count.get(name, 0) + 1
    series_opts = [{label: sid} for sid, label in series.items()]
    game_opts = []
    for gid, (name, ser) in games.items():
        label = f"{name} ({ser})" if label_count[name] > 1 else name
        game_opts.append({label: gid})
    key = lambda opt: next(iter(opt))
    return sorted(series_opts, key=key), sorted(game_opts, key=key)


def update_settings(settings_path: Path, quotes: list[dict]) -> None:
    """Refresh the select options in settings.yml.

    Also writes form_fields.yml beside it: just the custom_fields list, ready
    to paste into the plugin's Form Fields in TRMNL.
    """
    settings_path = Path(settings_path)
    data = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    check_form_fields(data["custom_fields"])
    series_opts, game_opts = option_lists(quotes)
    for field in data["custom_fields"]:
        if field.get("keyname") == "series":
            field["options"] = series_opts
        elif field.get("keyname") == "games":
            field["options"] = game_opts
    settings_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    settings_path.with_name("form_fields.yml").write_text(
        yaml.safe_dump(data["custom_fields"], sort_keys=False, allow_unicode=True),
        encoding="utf-8")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    try:
        candidates = _load_json(Path("review/candidates.json"))
        decisions = _load_json(Path("review/decisions.json"))
        art = load_art(Path("art"))
        skipped: list = []
        sources = Path("sources/games.yaml")
        quotes = approved_quotes(
            candidates, decisions,
            allowed_game_ids=allowed_game_ids(sources),
            skipped=skipped)
        unknown = mark_random(quotes, random_pools(sources))
        mark_strong(quotes)
        dataset = build_dataset(quotes, art, datetime.now(timezone.utc))
        settings = yaml.safe_load(
            Path("plugin/src/settings.yml").read_text(encoding="utf-8"))
        check_form_fields(settings["custom_fields"])
    except (ArtError, FormFieldError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    out = Path("dist/quotes.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    update_settings(Path("plugin/src/settings.yml"), quotes)
    series_opts, game_opts = option_lists(quotes)
    if skipped:
        print(f"{len(skipped)} approved quotes skipped: their game is no longer "
              "in sources/games.yaml")
    if unknown:
        print(f"{len(unknown)} random_pool ids in sources/games.yaml match no "
              f"approved quote: {', '.join(unknown)}")
    in_random = sum(1 for q in quotes if q.get("random", True))
    strong = sum(1 for q in quotes if q.get("strong"))
    only_strong = ({q["game"] for q in quotes}
                   - {q["game"] for q in quotes if not q.get("strong")})
    if only_strong:
        print("Only strong language, so hidden by default: "
              + ", ".join(sorted(only_strong)))
    print(f"{len(quotes)} quotes ({in_random} in random mode, "
          f"{strong} with strong language), "
          f"{len(series_opts)} series, {len(game_opts)} games, "
          f"{len(dataset['art'])} art motifs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
