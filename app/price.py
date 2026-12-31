"""Calculates the hours, the price and what to bring. Plain arithmetic, no AI."""

from math import ceil
from typing import Any

from app.questions import CHECKS, FACTORS, TABLE

MIN_PAST_JOBS = 3  # we learn only from at least this many similar jobs (assumption)
HOURS_PER_DAY = 8  # assumption


# Lists the hours line by line: the tree itself, then what each answer adds.
def hour_lines(answers: dict[str, str], with_crane: bool) -> list[dict[str, Any]]:
    # On a removal, a check he skipped counts as "Not sure", so skipping never lowers the price.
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

    size = answers.get("size", "Not sure")
    lines = [
        {"what": f"{answers['job']}, height: {size}", "hours": TABLE["base_hours"][answers["job"]][size]}
    ]
    for name, hours in added.items():
        if hours:
            lines.append(
                {"what": f"{FACTORS[name]['label']}: {answers.get(name, 'not checked')}", "hours": hours}
            )
    return lines


# Learns from his past jobs of the same type and height: how far off the hours were, and his real hourly rate.
def learn(answers: dict[str, str], crew_rate: int, past_jobs: list[dict[str, Any]]) -> tuple[float, int]:
    similar = [
        past
        for past in past_jobs
        if past["answers"]["job"] == answers["job"]
        and past["answers"].get("size") == answers.get("size")
        and past["right_price"] > past["extras_cost"]  # otherwise nothing was left to pay the crew
    ]
    if len(similar) < MIN_PAST_JOBS:
        return 1, crew_rate
    hours_ratios = [past["actual_hours"] / past["hours_before_learning"] for past in similar]
    hourly_rates = [(past["right_price"] - past["extras_cost"]) / past["actual_hours"] for past in similar]
    return sum(hours_ratios) / len(similar), round(sum(hourly_rates) / len(similar))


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
def estimate(
    answers: dict[str, str], rates: dict[str, int], past_jobs: list[dict[str, Any]], with_crane: bool
) -> dict[str, Any]:
    lines = hour_lines(answers, with_crane)
    hours_before_learning = sum(line["hours"] for line in lines)
    hours_ratio, crew_rate = learn(answers, rates["crew_hour"], past_jobs)
    hours = round(hours_before_learning * hours_ratio, 1)
    if hours != hours_before_learning:
        lines.append({"what": "Your past jobs like this", "hours": round(hours - hours_before_learning, 1)})

    extras = [
        {"what": FACTORS[name]["label"], "dollars": rates[name]}
        for name in ("stump", "haul")
        if answers.get(name) == "Yes"
    ]
    if with_crane:
        extras.append({"what": "Crane, one day", "dollars": rates["crane"]})
    extras_cost = sum(extra["dollars"] for extra in extras)

    return {
        "with_crane": with_crane,
        "price": round(hours * crew_rate) + extras_cost,
        "hours": hours,
        "days": ceil(hours / HOURS_PER_DAY * 2) / 2,  # rounded up to half a day
        "crew_rate": crew_rate,
        "hour_lines": lines,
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
    answers: dict[str, str], rates: dict[str, int], past_jobs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if answers["job"] == "Trim" or answers.get("crane") == "No":
        choices = [False]
    elif answers.get("crane") == "Yes":
        choices = [True, False]
    else:
        choices = [False, True]
    return [estimate(answers, rates, past_jobs, with_crane) for with_crane in choices]
