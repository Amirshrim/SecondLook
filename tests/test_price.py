from app.price import estimate, learn, price_options, wires_are_cleared
from app.questions import CHECKS, TABLE
from app.quote import DAMAGED_WOOD, SOUND_WOOD, write_quote

RATES = TABLE["starting_rates"]
EASY = {
    "job": "Removal", "size": "60 to 80 ft", "wires": "None", "under": "Nothing", "crane": "No",
    "drag": "Short and flat", "access": "Truck or loader", "trunk": "None seen",
}  # fmt: skip
OAK = {
    **EASY,
    "under": "House, pool or fence",
    "drag": "Long and sloped",
    "access": "People only",
    "haul": "Yes",
}


def prices(answers, past_jobs=()):
    return [option["price"] for option in price_options(answers, RATES, past_jobs)]


def past_jobs(count, size="60 to 80 ft"):
    job = {"answers": {"job": "Removal", "size": size}, "hours_before_learning": 10, "actual_hours": 15}
    return [{**job, "extras_cost": 200, "right_price": 2000}] * count  # 1.5 times the hours, $120 an hour


def test_oak_t1_0256():
    oak = estimate(OAK, RATES, [], with_crane=False)
    assert (oak["hours"], oak["days"], oak["price"]) == (14, 2, 3560)
    at_his_own_rate = estimate(OAK, {**RATES, "crew_hour": 350}, [], with_crane=False)
    assert at_his_own_rate["price"] == 5100


def test_pine_t2_0136_shows_both_prices():
    pine = {**EASY, "under": "House, pool or fence", "crane": "Yes", "haul": "Yes"}
    with_crane, without_crane = price_options(pine, RATES, [])
    assert (with_crane["price"], without_crane["price"]) == (3620, 2600)
    assert "Crane" in with_crane["bring"] and "Crane" not in without_crane["bring"]


def test_no_loader_where_only_people_fit():
    assert not any("loader" in item for item in estimate(OAK, RATES, [], with_crane=False)["bring"])
    truck_fits = {**OAK, "access": "Truck or loader"}
    assert any("loader" in item for item in estimate(truck_fits, RATES, [], with_crane=False)["bring"])


def test_rotten_tree_gets_a_lift_only_where_it_fits():
    rotten = {**EASY, "trunk": "Rot, hollow or dead"}
    lift = "Lift, so nobody climbs weak wood"
    assert estimate(rotten, RATES, [], with_crane=False)["bring"] == ["Mats for the lawn", lift]
    people_only = estimate({**rotten, "access": "People only"}, RATES, [], with_crane=False)
    assert people_only["bring"] == ["One more ground worker"]


def test_the_lines_add_up_to_the_price():
    result = estimate(OAK, RATES, past_jobs(3), with_crane=True)
    assert round(sum(line["hours"] for line in result["hour_lines"]), 1) == result["hours"]
    assert round(result["hours"] * result["crew_rate"]) + result["extras_cost"] == result["price"]


def test_skipping_a_check_never_lowers_the_price():
    for name in CHECKS:
        skipped = {key: answer for key, answer in EASY.items() if key != name}
        assert prices(skipped) == prices({**EASY, name: "Not sure"})


def test_a_trim_has_one_price():
    assert prices({"job": "Trim", "size": "30 to 60 ft", "wires": "None"}) == [480]


def test_wires_block_the_price_until_the_utility_is_called():
    assert wires_are_cleared({"wires": "None"}, utility_called=False)
    assert not wires_are_cleared({"wires": "Not sure"}, utility_called=False)
    assert wires_are_cleared({"wires": "Near or touching"}, utility_called=True)


def test_learns_from_three_similar_jobs():
    assert learn(EASY, 240, past_jobs(3)) == (1.5, 120)
    assert learn(EASY, 240, past_jobs(2)) == (1, 240)
    assert learn(EASY, 240, past_jobs(3, size="Up to 30 ft")) == (1, 240)
    too_cheap = [{**past, "right_price": 100} for past in past_jobs(3)]  # less than its extras of $200
    assert learn(EASY, 240, too_cheap) == (1, 240)
    assert prices(EASY, past_jobs(3)) == [1440]  # 8 hours x 1.5 x $120


def test_the_quote_says_what_is_included():
    quote = write_quote({**OAK, "stump": "No"}, "red oak", 3560, with_crane=False)
    assert quote.splitlines() == [
        "Remove the red oak: $3,560",
        "Stump grinding: not included",
        "Hauling wood and chips: included",
        SOUND_WOOD,
    ]
    assert DAMAGED_WOOD in write_quote({**OAK, "trunk": "Rot, hollow or dead"}, "", 100, with_crane=True)
    assert write_quote({"job": "Trim", "haul": "No"}, "", 480, with_crane=False).startswith(
        "Trim the tree: $480"
    )
