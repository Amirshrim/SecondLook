"""Calculates the hours, the price and what to bring. Plain arithmetic, no AI."""

from math import ceil
from typing import Any

from app.questions import CHECKS, FACTORS, TABLE

JOBS_TO_TRUST = 3  # from this many similar jobs on, the price fully follows them (assumption)
HOURS_PER_DAY = 8  # assumption


# Gives the hours behind each question: "size" is the tree itself, the rest is what the other answers add.
def hours_by_question(answers: dict[str, str], with_crane: bool) -> dict[str, float]:
    # On a removal, a check he didn't answer counts as "Not sure", so skipping never lowers the price.
    counted = dict(answers)
    if answers["job"] == "Removal":
        for name in CHECKS:
            if name not in counted:
                counted[name] = "Not sure"
    added = {name: FACTORS[name].get("add_hours", {}).get(answer, 0) for name, answer in counted.items()}

    if "drag" in added and "access" in added:  # both slow the same hauling, so only the larger one counts
        added["access" if added["drag"] >= added["access"] else "drag"] = 0
    if with_crane:  # the crane lifts pieces out, so there is no slow lowering
        added["under"] = 0

    tree_hours = TABLE["base_hours"][answers["job"]][answers.get("size", "Not sure")]
    return {"size": tree_hours, **{name: hours for name, hours in added.items() if hours}}


# Learns from his past jobs of the same type and height: how far off the hours were, and his real hourly rate.
# One job moves us a third of the way to his real numbers, two jobs two thirds, three or more all the way.
def learn(answers: dict[str, str], crew_rate: int, past_jobs: list[dict[str, Any]]) -> tuple[float, int]:
    similar = [
        past
        for past in past_jobs
        if past["answers"]["job"] == answers["job"]
        and past["answers"].get("size") == answers.get("size")
        and past["right_price"] > past["extras_cost"]  # otherwise nothing was left to pay the crew
    ]
    if not similar:
        return 1, crew_rate
    hours_ratios = [past["actual_hours"] / past["hours_before_learning"] for past in similar]
    hourly_rates = [(past["right_price"] - past["extras_cost"]) / past["actual_hours"] for past in similar]
    trust = min(len(similar) / JOBS_TO_TRUST, 1)
    real_ratio = sum(hours_ratios) / len(similar)
    real_rate = sum(hourly_rates) / len(similar)
    return 1 + (real_ratio - 1) * trust, round(crew_rate + (real_rate - crew_rate) * trust)


# Lists the equipment, without anything that another answer rules out.
def what_to_bring(answers: dict[str, str], with_crane: bool) -> list[str]:
    useful = dict(answers)
    # Nobody climbs weak wood, so there is no ladder or climbing gear.
    if answers.get("trunk") == "Rot, hollow or dead":
        useful.pop("size", None)
    # The loader for a long drag and the lift for a weak trunk can't get in.
    if answers.get("access") == "People only":
        useful.pop("drag", None)
        useful.pop("trunk", None)
    items = [FACTORS[name].get("bring", {}).get(answer) for name, answer in useful.items()]
    return [item for item in items if item] + (["Crane"] if with_crane else [])


# Calculates one full estimate, with or without a crane.
# "remark_hours" is what he added himself for things that are not in the decision table.
def estimate(
    answers: dict[str, str],
    rates: dict[str, int],
    past_jobs: list[dict[str, Any]],
    with_crane: bool,
    remark_hours: float = 0,
) -> dict[str, Any]:
    hours_by = hours_by_question(answers, with_crane)
    table_hours = sum(hours_by.values())
    hours_before_learning = table_hours + remark_hours
    hours_ratio, crew_rate = learn(answers, rates["crew_hour"], past_jobs)
    hours = round(table_hours * hours_ratio + remark_hours, 1)  # his own number stays as he gave it
    if hours != hours_before_learning:
        hours_by["past_jobs"] = round(hours - hours_before_learning, 1)

    extras = {name: rates[name] for name in ("stump", "haul") if answers.get(name) == "Yes"}
    if with_crane:
        extras["crane"] = rates["crane"]
    extras_cost = sum(extras.values())

    return {
        "with_crane": with_crane,
        "price": round(hours * crew_rate) + extras_cost,
        "hours": hours,
        "days": ceil(hours / HOURS_PER_DAY * 2) / 2,  # rounded up to half a day
        "crew_rate": crew_rate,
        "hours_by_question": hours_by,
        "extras": extras,
        "extras_cost": extras_cost,
        "hours_before_learning": hours_before_learning,  # saved, so learning never builds on itself
        "bring": what_to_bring(answers, with_crane),
    }


# Checks if a price is allowed: there are no wires, or he called the utility.
def wires_are_cleared(answers: dict[str, str], utility_called: bool) -> bool:
    return answers.get("wires") == "None" or utility_called


# Gives the estimates he can choose from. Unless he ruled out a crane, a removal gets both prices.
def price_options(
    answers: dict[str, str], rates: dict[str, int], past_jobs: list[dict[str, Any]], remark_hours: float = 0
) -> list[dict[str, Any]]:
    if answers["job"] == "Trim" or answers.get("crane") == "No":
        choices = [False]
    elif answers.get("crane") == "Yes":
        choices = [True, False]
    else:
        choices = [False, True]
    return [estimate(answers, rates, past_jobs, with_crane, remark_hours) for with_crane in choices]
