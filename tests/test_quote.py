from app.quote import DAMAGED_WOOD, SOUND_WOOD, add_tax, quote_sections, wood_note, write_message

RATES = {"crew_hour": 240, "crane": 1500, "stump": 260, "haul": 200}
OAK = {"job": "Removal", "stump": "No", "haul": "Yes"}
BUSINESS = {"name": "Tall Oak Tree Care", "phone": "555-0100", "tax_percent": 0}


def test_the_lines_add_up_to_the_agreed_price():
    sections = quote_sections(OAK, "red oak", 3560, False, RATES, calculated_price=3560)
    assert sections == {
        "Tree work": [
            {"what": "Remove the red oak", "price": 3360},
            {"what": "Stump grinding", "price": "Not included"},
        ],
        "Cleanup": [{"what": "Hauling wood and chips", "price": 200}],
    }


def test_a_lower_price_shows_the_extras_as_included():
    sections = quote_sections({"job": "Trim", "haul": "Yes"}, "", 210, False, RATES, calculated_price=680)
    assert sections["Tree work"] == [{"what": "Trim the tree", "price": 210}]
    assert sections["Cleanup"] == [{"what": "Hauling wood and chips", "price": "Included"}]


def test_an_extra_he_does_for_free_is_included():
    sections = quote_sections(OAK, "", 3360, False, {**RATES, "haul": 0}, calculated_price=3360)
    assert sections["Cleanup"] == [{"what": "Hauling wood and chips", "price": "Included"}]


def test_the_crane_is_named_but_its_cost_is_not():
    sections = quote_sections({"job": "Removal"}, "pine", 3620, True, RATES, calculated_price=3620)
    assert sections == {"Tree work": [{"what": "Remove the pine, with a crane", "price": 3620}]}


def test_sales_tax_is_added_to_the_total():
    assert add_tax(3560, 7.25) == (258.1, 3818.1)
    assert add_tax(50, 7.25) == (3.63, 53.63)  # exactly 3.625
    message = write_message(OAK, "red oak", 3560, False, {**BUSINESS, "tax_percent": 7.25})
    assert "Sales tax (7.25%): $258.10\nTotal: $3,818.10" in message


def test_the_message_says_what_is_included():
    assert write_message(OAK, "red oak", 3560, False, BUSINESS).splitlines() == [
        "Remove the red oak: $3,560",
        "Stump grinding: not included",
        "Hauling wood and chips: included",
        SOUND_WOOD,
        "Tall Oak Tree Care, 555-0100",
    ]


def test_the_note_about_the_wood():
    assert wood_note({"job": "Removal", "trunk": "Rot, hollow or dead"}) == DAMAGED_WOOD
    assert wood_note({"job": "Trim"}) == ""
