import json

from tools.review import apply_edits, pending, run

WARNING = "Needs a speaker and a year before approval"


def cand(cid, game="Portal 2", speaker="Wheatley", year=2011, text="Hello there."):
    flags = []
    if not speaker:
        flags.append("no_speaker")
    if year is None:
        flags.append("no_year")
    return {
        "id": cid,
        "text": text,
        "speaker": speaker,
        "game": game,
        "game_id": game.lower().replace(" ", "_"),
        "series": game,
        "series_id": game.lower().replace(" ", "_"),
        "year": year,
        "art": "",
        "source_url": "https://en.wikiquote.org/w/index.php?oldid=1",
        "flags": flags,
    }


def setup(tmp_path, cands, decisions=None):
    cpath = tmp_path / "candidates.json"
    dpath = tmp_path / "decisions.json"
    cpath.write_text(json.dumps({c["id"]: c for c in cands}))
    if decisions is not None:
        dpath.write_text(json.dumps(decisions))
    return cpath, dpath


def drive(cpath, dpath, answers):
    out = []
    n = run(cpath, dpath, input_fn=iter(answers).__next__, print_fn=out.append)
    return n, out


def test_pending_excludes_decided():
    cands = {"b": cand("b", game="B"), "a": cand("a", game="A"), "c": cand("c", game="A")}
    result = pending(cands, {"c": {"status": "approved", "edits": {}}})
    assert [c["id"] for c in result] == ["a", "b"]


def test_approve_and_reject_saved(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a"), cand("b")])
    n, _ = drive(cpath, dpath, ["a", "r"])
    saved = json.loads(dpath.read_text())
    assert n == 2
    assert saved["a"]["status"] == "approved"
    assert saved["b"]["status"] == "rejected"


def test_edit_then_approve(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a", speaker=None)])
    n, _ = drive(cpath, dpath, ["e", "GLaDOS", "", "", "a"])
    saved = json.loads(dpath.read_text())
    assert n == 1
    assert saved["a"] == {"status": "approved", "edits": {"speaker": "GLaDOS"}}


def test_flagged_cannot_be_approved(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a", speaker=None)])
    n, out = drive(cpath, dpath, ["a", "r"])
    saved = json.loads(dpath.read_text())
    assert any(WARNING in str(line) for line in out)
    assert saved["a"]["status"] == "rejected"
    assert n == 1


def test_quit_stops_and_keeps_earlier(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a"), cand("b"), cand("c")])
    n, _ = drive(cpath, dpath, ["a", "q"])
    saved = json.loads(dpath.read_text())
    assert n == 1
    assert list(saved) == ["a"]


def test_year_reprompts_and_skip_not_counted(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a", year=None), cand("b")])
    n, _ = drive(cpath, dpath, ["e", "", "", "abc", "2007", "a", "s"])
    saved = json.loads(dpath.read_text())
    assert saved["a"]["edits"] == {"year": 2007}
    assert "b" not in saved
    assert n == 1


def test_apply_edits_recomputes_flags_and_copies():
    c = cand("a", speaker=None, year=None)
    out = apply_edits(c, {"status": "approved", "edits": {"speaker": "X", "year": 2000}})
    assert out["speaker"] == "X" and out["year"] == 2000 and out["flags"] == []
    assert c["speaker"] is None and c["flags"] == ["no_speaker", "no_year"]
    assert apply_edits(c, {"status": "approved", "edits": {}})["flags"] == ["no_speaker", "no_year"]


def test_long_text_cannot_be_approved(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a")])
    long_text = "x" * 221
    n, out = drive(cpath, dpath, ["e", "", long_text, "", "a", "r"])
    saved = json.loads(dpath.read_text())
    assert any("Text is over 220 characters" in str(line) for line in out)
    assert saved["a"]["status"] == "rejected"


def test_shortened_text_can_be_approved(tmp_path):
    cpath, dpath = setup(tmp_path, [cand("a", text="y" * 200)])
    n, out = drive(cpath, dpath, ["e", "", "short", "", "a"])
    assert json.loads(dpath.read_text())["a"]["status"] == "approved"
