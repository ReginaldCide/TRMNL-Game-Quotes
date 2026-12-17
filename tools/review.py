"""Interactive review of candidate quotes.

Reads review/candidates.json, writes review/decisions.json after every decision.
"""

import json
from pathlib import Path

from tools.extract import MAX_LEN

WARNING = "Needs a speaker and a year before approval"
MAX_TEXT = MAX_LEN
LENGTH_WARNING = f"Text is over {MAX_TEXT} characters"


def pending(candidates: dict, decisions: dict) -> list[dict]:
    """Candidates without a decision, sorted by (game, id)."""
    todo = [c for cid, c in candidates.items() if cid not in decisions]
    return sorted(todo, key=lambda c: (c["game"], c["id"]))


def apply_edits(candidate: dict, decision: dict) -> dict:
    """Return a copy of the candidate with edits applied and flags recomputed."""
    out = dict(candidate)
    out.update(decision.get("edits") or {})
    flags = []
    if not out.get("speaker"):
        flags.append("no_speaker")
    if out.get("year") is None:
        flags.append("no_year")
    out["flags"] = flags
    return out


def _show(candidate: dict, print_fn) -> None:
    print_fn("")
    print_fn(f"Text:    {candidate['text']}")
    print_fn(f"Speaker: {candidate['speaker'] or '(none)'}")
    print_fn(f"Game:    {candidate['game']}")
    print_fn(f"Year:    {candidate['year'] if candidate['year'] is not None else '(none)'}")
    print_fn(f"Source:  {candidate['source_url']}")
    print_fn(f"Flags:   {', '.join(candidate['flags']) or 'none'}")


def _edit(candidate: dict, edits: dict, input_fn, print_fn) -> dict:
    """Prompt for speaker, text and year. Empty answer keeps the current value."""
    edits = dict(edits)
    for key in ("speaker", "text"):
        current = apply_edits(candidate, {"edits": edits})[key]
        print_fn(f"{key.capitalize()} [{current or ''}]:")
        answer = input_fn().strip()
        if answer and answer != current:
            if answer == candidate[key]:
                edits.pop(key, None)
            else:
                edits[key] = answer
    while True:
        current = apply_edits(candidate, {"edits": edits})["year"]
        print_fn(f"Year [{'' if current is None else current}]:")
        answer = input_fn().strip()
        if not answer:
            break
        try:
            year = int(answer)
        except ValueError:
            print_fn("Please enter a whole number for the year.")
            continue
        if year != current:
            if year == candidate["year"]:
                edits.pop("year", None)
            else:
                edits["year"] = year
        break
    return edits


def _save(decisions: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(decisions, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def run(candidates_path: Path, decisions_path: Path, input_fn=input, print_fn=print) -> int:
    candidates = json.loads(Path(candidates_path).read_text(encoding="utf-8"))
    decisions_path = Path(decisions_path)
    if decisions_path.exists():
        decisions = json.loads(decisions_path.read_text(encoding="utf-8"))
    else:
        decisions = {}

    made = 0
    for candidate in pending(candidates, decisions):
        edits: dict = {}
        _show(candidate, print_fn)
        while True:
            print_fn("[a]pprove, [r]eject, [e]dit, [s]kip, [q]uit:")
            try:
                answer = input_fn().strip().lower()
            except EOFError:
                return made
            if answer == "q":
                return made
            if answer == "s":
                break
            if answer == "e":
                edits = _edit(candidate, edits, input_fn, print_fn)
                _show(apply_edits(candidate, {"edits": edits}), print_fn)
                continue
            if answer == "a":
                merged = apply_edits(candidate, {"edits": edits})
                if merged["flags"]:
                    print_fn(WARNING)
                    continue
                if len(merged["text"]) > MAX_TEXT:
                    print_fn(LENGTH_WARNING)
                    continue
                status = "approved"
            elif answer == "r":
                status = "rejected"
            else:
                print_fn("Please answer a, r, e, s or q.")
                continue
            decisions[candidate["id"]] = {"status": status, "edits": edits}
            _save(decisions, decisions_path)
            made += 1
            break
    return made


def main() -> None:
    made = run(Path("review/candidates.json"), Path("review/decisions.json"))
    print(f"{made} decisions made.")


if __name__ == "__main__":
    main()
