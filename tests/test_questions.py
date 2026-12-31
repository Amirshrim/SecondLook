from app.questions import CHECKS, FACTORS, TABLE, choose_questions, keep_valid, next_question, warnings


def test_oak_asks_what_he_left_out():  # T1 02:56
    assert choose_questions({"job": "Removal", "under": "House, pool or fence"}, []) == (
        ["size", "wires", "crane", "drag", "access", "stump", "haul"], [],
    )  # fmt: skip


def test_never_more_than_five_checks():
    chosen, _ = choose_questions({"job": "Removal"}, [])
    assert len([name for name in chosen if name in CHECKS]) == 5
    everything_answered = {"job": "Removal", **{name: "Not sure" for name in chosen}}
    assert next_question(chosen, everything_answered) is None


def test_trim_gets_a_short_list():
    assert choose_questions({"job": "Trim"}, []) == (["size", "wires", "haul"], [])


def test_his_own_questions_share_the_five_places():
    own = [{"id": number, "words": "a wasp nest", "hours": 1} for number in range(6)]
    from_table, own_to_ask = choose_questions({"job": "Removal"}, own)
    assert from_table[:4] == ["size", "wires", "under", "crane"] and len(own_to_ask) == 1
    from_table, own_to_ask = choose_questions({"job": "Trim"}, own)  # a trim leaves more places
    assert from_table == ["size", "wires", "haul"] and len(own_to_ask) == 3


def test_the_kind_of_job_is_asked_first():
    assert next_question([], {"under": "Nothing"}) == "job"


def test_only_listed_answers_are_kept():
    assert keep_valid({"job": "Removal", "size": "tall", "bees": "Yes", "wires": "None"}) == {
        "job": "Removal",
        "wires": "None",
    }
    assert keep_valid({"job": "Trim", "stump": "Yes", "crane": "Yes"}) == {"job": "Trim"}


def test_long_sloped_drag_warns():
    answers = {"drag": "Long and sloped", "wires": "None"}
    assert warnings(answers, utility_called=False) == {"drag": "This can turn one day into two."}


def test_the_wire_warning_ends_when_the_utility_was_called():
    assert "call the utility" in warnings({"wires": "Near or touching"}, utility_called=False)["wires"]
    assert warnings({"wires": "Near or touching"}, utility_called=True) == {}


def test_the_table_only_uses_listed_answers():
    for factor in FACTORS.values():
        used = [*factor.get("warn", {}), *factor.get("add_hours", {}), *factor.get("bring", {})]
        assert set(used) <= set(factor["answers"])
    for hours_by_size in TABLE["base_hours"].values():
        assert list(hours_by_size) == FACTORS["size"]["answers"]
