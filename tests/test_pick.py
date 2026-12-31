from app.pick import (CHECKS, DAMAGED_WOOD, DATA, FACTORS, SOUND_WOOD, STARTING_RATES, estimate, keep_valid,
                  learned, message_lines, not_checked, options, questions, still_open, warnings)

RATE = {"crew_hour": 100, "crane": 1000, "stump": 50, "haul": 50}
EASY = {"size": "60 to 80 ft", "wires": "None", "under": "Nothing", "crane": "No",
        "drag": "Short and flat", "access": "Truck or loader", "trunk": "None seen"}


def price(known, **more):
    return [o["price"] for o in options("removal", known, RATE, **more)]


def test_oak_t1_0256():
    # "Leans toward the house, gate's 42, we'll drag it": only what's under it was answered.
    known = keep_valid({"under": "House, pool or fence", "drag": "we'll drag it", "access": "42 inches"})
    assert questions("removal", known) == ["size", "wires", "crane", "drag", "access"]
    known = {**EASY, "under": "House, pool or fence", "drag": "Long and sloped", "access": "People only"}
    assert "one day into two" in warnings(known)["drag"]
    assert estimate("removal", known, RATE)["hours"] == 14  # 8 + 2 lowering + 4 hauling, counted once


def test_pine_t2_0136():
    known = {"under": "House, pool or fence"}  # "customer wants it cheaper, no crane" is not an answer
    assert "crane" in questions("removal", known)
    main, other = options("removal", {**EASY, **known, "crane": "Yes"}, RATE)
    assert "Crane" in main["bring"] and "Crane" not in other["bring"]


def test_yes_and_no_become_listed_answers():
    assert keep_valid({"access": "no", "wires": "Yes", "size": "tall", "bees": "Yes"}) == {
        "access": "People only", "wires": "Near or touching"}
    assert keep_valid({"drag": "yes", "size": "yes"}) == {}  # yes to what? keep asking
    assert keep_valid({"drag": "no"}) == {"drag": "Short and flat"}


def test_never_more_than_five_questions():
    asked = questions("removal", {})
    known = {i: "Not sure" for i in asked}
    assert len(asked) == 5 and still_open(asked, known) == []


def test_trim_asks_two_things():
    assert questions("trim", {}) == ["size", "wires"]
    assert len(options("trim", {"size": "30 to 60 ft", "wires": "None"}, RATE)) == 1


def test_skipping_never_lowers_the_price():
    for i in CHECKS:
        unsure = {**EASY, i: "Not sure"}
        skipped = {k: v for k, v in unsure.items() if k != i}  # for wires, both give no price
        assert price(skipped) == price(unsure) and i in not_checked(skipped)


def test_no_price_until_wires_are_cleared():
    assert options("trim", {}, RATE) == [] and price({**EASY, "wires": "Not sure"}) == []
    known = {**EASY, "wires": "Near or touching"}
    assert price(known) == [] and price(known, utility_called=True) == [1000]


def test_a_trim_never_charges_for_a_stump():
    known = {"size": "Up to 30 ft", "wires": "None", "stump": "Yes"}
    assert estimate("trim", known, RATE)["items"] == {}


def past(n, actual, right_price):
    return [{"job": "removal", "size": "60 to 80 ft", "hours_estimated": 10, "hours_actual": actual,
             "items": 200, "right_price": right_price}] * n


def test_learning_from_past_jobs():
    assert learned("removal", EASY, RATE, past(3, 15, 2000)) == (1.5, 120)
    for unusable in (past(2, 15, 2000), past(3, 15, None), past(3, 0, 2000)):  # too few, no right price, no hours
        assert learned("removal", EASY, RATE, unusable) == (1, 100)
    assert learned("removal", {**EASY, "size": "Up to 30 ft"}, RATE, past(3, 15, 2000)) == (1, 100)  # not similar
    assert price(EASY, past=past(3, 15, 2000)) == [1440]  # 8 h x 1.5 x 120
    assert estimate("removal", EASY, RATE, past(3, 15, 2000))["hour_lines"][-1] == ("your past jobs", 4)


def test_customer_lines():
    assert message_lines("removal", {}) == [SOUND_WOOD]  # nothing claimed about stump or hauling
    assert message_lines("removal", {"trunk": "Rot, hollow or dead"}) == [DAMAGED_WOOD]
    assert "Stump grinding: not included" in message_lines("removal", {"stump": "No"})
    assert message_lines("trim", {"stump": "No"}) == []


def test_data_is_consistent():
    for f in FACTORS.values():
        used = [*(f[w] for w in ("yes", "no") if w in f), *f["warn"], *f.get("add_hours", {}), *f.get("bring", {})]
        assert set(used) <= set(f["answers"])
    for table in DATA["base_hours"].values():
        assert list(table) == FACTORS["size"]["answers"]
    assert set(STARTING_RATES) == {"crew_hour", "crane", "stump", "haul"}
