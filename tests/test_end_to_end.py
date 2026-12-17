import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime, timezone

import yaml

from tools.build import approved_quotes, build_dataset, load_art
from tools.extract import extract
from tools.fetch import fetch_page, merge_candidates
from tools.review import pending, run
from tools.wikitext import slug

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


class NoNetworkSession:
    def get(self, *args, **kwargs):
        raise AssertionError("network used although the cache should answer")


def test_pipeline(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    sources = [
        ({"page": "Portal 2", "game": "Portal 2", "series": "Portal", "art": "lab-flask"},
         "character_sections.json"),
        ({"page": "Half-Life", "game": "Game One", "series": "Half-Life",
          "section": "Game One (1998)", "art": "wrench"},
         "speaker_lines.json"),
    ]
    for source, fixture in sources:
        shutil.copy(FIXTURES / fixture, cache / f"{slug(source['page'])}.json")

    merged = {}
    for source, _ in sources:
        page = fetch_page(source["page"], NoNetworkSession(), cache, sleep=lambda s: None)
        merged = merge_candidates(merged, extract(page, source))
    assert merged

    candidates_path = tmp_path / "candidates.json"
    decisions_path = tmp_path / "decisions.json"
    candidates_path.write_text(json.dumps(merged), encoding="utf-8")

    answers = []
    for candidate in pending(merged, {}):
        answers.append("r" if candidate["flags"] else "a")
    scripted = iter(answers)
    run(candidates_path, decisions_path, input_fn=lambda: next(scripted), print_fn=lambda *a: None)

    decisions = json.loads(decisions_path.read_text(encoding="utf-8"))
    quotes = approved_quotes(merged, decisions)
    assert quotes

    art = load_art(ROOT / "art")
    dataset = build_dataset(quotes, art, datetime.now(timezone.utc))
    out = tmp_path / "quotes.json"
    out.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")

    script = (
        "const {run}=require('./plugin/serverless/pick.js');"
        "const d=require(process.argv[1]);"
        "d.trmnl={plugin_settings:{custom_fields_values:{}}};"
        "console.log(JSON.stringify(run(d)))"
    )
    result = subprocess.run(
        ["node", "-e", script, str(out)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    picked = json.loads(result.stdout)
    quote = picked["quote"]
    assert quote["speaker"]
    assert quote["game"]
    assert quote["year"]


def test_games_yaml_valid():
    entries = yaml.safe_load((ROOT / "sources" / "games.yaml").read_text(encoding="utf-8"))
    assert isinstance(entries, list)
    art_keys = {p.stem for p in (ROOT / "art").glob("*.txt")}
    for entry in entries:
        for key in ("page", "game", "series", "art"):
            assert entry.get(key), f"{entry} missing {key}"
        assert entry["art"] in art_keys
    assert len(entries) >= 14
    assert len({e["series"] for e in entries}) >= 8


def test_random_pools_name_approved_quotes():
    from tools.build import approved_quotes, random_pools
    entries = yaml.safe_load((ROOT / "sources" / "games.yaml").read_text(encoding="utf-8"))
    for entry in entries:
        for qid in entry.get("random_pool") or []:
            assert isinstance(qid, str), f"quote the id {qid!r} in games.yaml"
    candidates = json.loads((ROOT / "review" / "candidates.json").read_text(encoding="utf-8"))
    decisions = json.loads((ROOT / "review" / "decisions.json").read_text(encoding="utf-8"))
    by_game = {}
    for q in approved_quotes(candidates, decisions):
        by_game.setdefault(q["game_id"], set()).add(q["id"])
    for game_id, ids in random_pools(ROOT / "sources" / "games.yaml").items():
        assert ids <= by_game.get(game_id, set()), ids - by_game.get(game_id, set())
