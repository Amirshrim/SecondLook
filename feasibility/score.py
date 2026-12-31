"""Compares the saved answers with the true ones and prints the numbers for PASS_MARK.md. Calls no model."""

import json
from pathlib import Path
from statistics import median, quantiles

HERE = Path(__file__).parent


def score(cases, rows):
    """A failed or refused answer counts as "not_sure": not correct, but not a confident mistake."""
    answers = {row["picture"]: row.get("answer", {}) for row in rows}
    wires, clear, right, wrong, others, mistakes = [], [], 0, 0, 0, []
    for case in cases:
        for item, truth in case["truth"].items():
            said = answers.get(case["photo"], {}).get(item, "not_sure")
            if said not in (truth, "not_sure"):
                mistakes.append(f"{case['photo']} {item}: said {said}, it is {truth} ({case['shows']})")
            if item == "wires":
                (wires if truth == "seen" else clear).append(said)
            else:
                others += 1
                right += said == truth
                wrong += said not in (truth, "not_sure")
    return {
        "wires found": wires.count("seen") / len(wires),
        "wires imagined": clear.count("seen") / len(clear),
        "others correct": right / others,
        "others confidently wrong": wrong / others,
        "usable answers": sum("answer" in row for row in rows) / len(rows),
        "mistakes": mistakes,
    }


def speed(rows):
    seconds = [row["seconds"] for row in rows if "seconds" in row]
    return {"typical seconds": median(seconds), "slowest 5% seconds": quantiles(seconds, n=20)[-1]} if len(seconds) > 1 else {}


if __name__ == "__main__":
    cases = json.loads((HERE / "cases.json").read_text())
    for file in sorted((HERE / "results").glob("photos-*.json")):
        rows = json.loads(file.read_text())
        numbers = {**score(cases, rows), **speed(rows)}
        print(f"\n{file.stem}")
        for name, value in numbers.items():
            if name == "mistakes":
                print("  mistakes:", *value, sep="\n    ")
            elif "seconds" in name:
                print(f"  {name}: {value:.1f}")
            else:
                print(f"  {name}: {value:.0%}")
