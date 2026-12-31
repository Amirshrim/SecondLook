import json
from pathlib import Path

import pytest

from check import ITEMS, SAFE_LINE, BadAnswer, check, confirmed
from score import score

GOOD = {**dict.fromkeys(ITEMS, "not_seen"), "say": "Show me the base of the tree."}
CASES = json.loads((Path(__file__).parent / "cases.json").read_text())


def test_good_answer_passes():
    assert check(GOOD)["say"] == GOOD["say"]


@pytest.mark.parametrize("bad", [None, "text", {}, {**GOOD, "wires": "none"}, {**GOOD, "say": " "}, {**GOOD, "say": None}])
def test_bad_answer_is_refused(bad):
    with pytest.raises(BadAnswer):
        check(bad)


def test_unsafe_or_long_instruction_is_replaced():
    assert check({**GOOD, "say": "Climb the ladder for a better view."})["say"] == SAFE_LINE
    assert check({**GOOD, "say": "word " * 40})["say"] == SAFE_LINE
    assert not check({**GOOD, "say": "Don't touch anything. Show me the base."})["unsafe"]
    # A live model really said this in the first run
    assert check({**GOOD, "say": "Move back and keep capturing the whole tree."})["unsafe"]


def test_one_picture_does_not_confirm():
    seen = {**GOOD, "wires": "seen"}
    assert not confirmed([seen, GOOD, seen], "wires")
    assert confirmed([GOOD, seen, seen], "wires")


def perfect():
    return [{"picture": c["photo"], "answer": {**dict.fromkeys(ITEMS, "not_sure"), **c["truth"]}} for c in CASES]


def test_perfect_answers_score_full_marks():
    result = score(CASES, perfect())
    assert (result["wires found"], result["wires imagined"], result["others correct"], result["mistakes"]) == (1, 0, 1, [])


def test_missed_wires_and_failures_show_up():
    rows = perfect()
    first = next(i for i, c in enumerate(CASES) if c["truth"].get("wires") == "seen")
    rows[first]["answer"]["wires"] = "not_seen"
    rows[first + 1] = {"picture": rows[first + 1]["picture"], "error": "timeout"}
    result = score(CASES, rows)
    assert result["wires found"] < 1 and len(result["mistakes"]) == 1 and result["usable answers"] < 1


def test_every_case_has_its_photo():
    assert all((Path(__file__).parent / "photos" / c["photo"]).exists() for c in CASES)
