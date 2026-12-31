"""Decides what to ask before the price. All the content comes from decision_table.json.

"answers" is always a dictionary of factor id to answer, such as {"wires": "None"}.
"""

import json
from pathlib import Path

TABLE = json.loads(Path(__file__).with_name("decision_table.json").read_text())
FACTORS = {factor["id"]: factor for factor in TABLE["factors"]}  # the order in the file is the asking order
CHECKS = [name for name, factor in FACTORS.items() if factor["step"] == "check"]
INCLUDED = [name for name, factor in FACTORS.items() if factor["step"] == "included"]
MAX_CHECKS = 5  # "Not a huge form. Five questions." (T2 06:39)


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


# Picks the questions: up to five checks he didn't mention, then what the price includes.
# Runs once per job and the list is saved. Running it again would bring back the checks that were left out.
def choose_questions(answers: dict[str, str]) -> list[str]:
    def should_ask(name: str) -> bool:
        return name not in answers and (answers["job"] == "Removal" or FACTORS[name]["on_a_trim"] == "ask")

    checks = [name for name in CHECKS if should_ask(name)]
    return checks[:MAX_CHECKS] + [name for name in INCLUDED if should_ask(name)]


# Finds the next question to show, or None when everything was answered.
def next_question(chosen: list[str], answers: dict[str, str]) -> str | None:
    if "job" not in answers:
        return "job"
    return next((name for name in chosen if name not in answers), None)


# Collects the warning that belongs to each risky answer. The one about wires ends when the utility was called.
def warnings(answers: dict[str, str], utility_called: bool) -> list[str]:
    all_warnings = [
        FACTORS[name].get("warn", {}).get(answer)
        for name, answer in answers.items()
        if not (name == "wires" and utility_called)
    ]
    return [warning for warning in all_warnings if warning]
