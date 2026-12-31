"""Decides what to ask before the price. All the content comes from decision_table.json.

"answers" is always a dictionary of factor id to answer, such as {"wires": "None"}.
"""

import json
from pathlib import Path
from typing import Any

TABLE = json.loads(Path(__file__).with_name("decision_table.json").read_text())
FACTORS = {factor["id"]: factor for factor in TABLE["factors"]}  # the order in the file is the asking order
CHECKS = [name for name, factor in FACTORS.items() if factor["step"] == "check"]
INCLUDED = [name for name, factor in FACTORS.items() if factor["step"] == "included"]
MAX_CHECKS = 5  # "Not a huge form. Five questions." (T2 06:39)
PLACES_FOR_OWN = 1  # kept for his own questions. With two, the oak would lose the question about the drag


# Keeps only answers that are on the list and fit this kind of job. A trim has no stump, for example.
def keep_valid(answers: dict[str, str]) -> dict[str, str]:
    is_trim = answers.get("job") == "Trim"
    return {
        name: answer
        for name, answer in answers.items()
        if name in FACTORS
        and answer in FACTORS[name]["answers"]
        and not (is_trim and FACTORS[name]["on_a_trim"] == "never")
    }


# Picks the questions: checks he didn't mention, his own questions included, then what the price includes.
# "places" is how many checks we may still ask. Height and wires come first in the table, so they always fit.
# Returns the ones from the decision table and his own ones separately.
# Runs once per job and the list is saved. Running it again would bring back the checks that were left out.
def choose_questions(
    answers: dict[str, str], own_questions: list[dict[str, Any]], places: int = MAX_CHECKS
) -> tuple[list[str], list[dict[str, Any]]]:
    def should_ask(name: str) -> bool:
        return name not in answers and (answers["job"] == "Removal" or FACTORS[name]["on_a_trim"] == "ask")

    checks = [name for name in CHECKS if should_ask(name)]
    for_own = min(len(own_questions), PLACES_FOR_OWN) if places > 2 else 0
    checks = checks[: places - for_own]
    included = [name for name in INCLUDED if should_ask(name)]
    return checks + included, own_questions[: places - len(checks)]


# Finds the next question to show, or None when everything was answered.
def next_question(chosen: list[str], answers: dict[str, str]) -> str | None:
    if "job" not in answers:
        return "job"
    return next((name for name in chosen if name not in answers), None)


# Finds the warning that belongs to each risky answer. The one about wires ends when the utility was called.
def warnings(answers: dict[str, str], utility_called: bool) -> dict[str, str]:
    return {
        name: FACTORS[name]["warn"][answer]
        for name, answer in answers.items()
        if answer in FACTORS[name].get("warn", {}) and not (name == "wires" and utility_called)
    }
