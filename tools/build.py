"""Build dist/quotes.json and the plugin select options from reviewed quotes."""

import json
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


class ArtError(Exception):
    pass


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


def allowed_game_ids(sources_path: Path) -> set[str]:
    """Game ids (slug of each entry's game) listed in sources/games.yaml."""
    data = yaml.safe_load(Path(sources_path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("games", [])
    return {slug(entry["game"]) for entry in data or []}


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
    settings_path = Path(settings_path)
    data = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    series_opts, game_opts = option_lists(quotes)
    for field in data["custom_fields"]:
        if field.get("keyname") == "series":
            field["options"] = series_opts
        elif field.get("keyname") == "games":
            field["options"] = game_opts
    settings_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    try:
        candidates = _load_json(Path("review/candidates.json"))
        decisions = _load_json(Path("review/decisions.json"))
        art = load_art(Path("art"))
        skipped: list = []
        quotes = approved_quotes(
            candidates, decisions,
            allowed_game_ids=allowed_game_ids(Path("sources/games.yaml")),
            skipped=skipped)
        dataset = build_dataset(quotes, art, datetime.now(timezone.utc))
    except ArtError as exc:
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
    print(f"{len(quotes)} quotes, {len(series_opts)} series, "
          f"{len(game_opts)} games, {len(dataset['art'])} art motifs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
