"""The finished scans, as the owner sees them: answers with pictures, hours, price, and what is still open."""

import itertools
import time

from price import price_options, wires_are_cleared
from questions import FACTORS, TABLE, keep_valid, warnings

KEEP = 20  # the newest scans. They live in memory and are gone when the backend stops
REMOVAL_NEEDS_A_VISIT = True  # a removal is approved only when nothing is left as "Not sure"; a trim can be approved from the film


class Scans:
    def __init__(self):
        self.all = {}
        self.numbers = itertools.count(1)

    def add(self, checklist):
        """Keeps what one call collected."""
        number = next(self.numbers)
        items = {name: checklist.found.get(name, {"answer": None, "state": "miss", "note": "", "picture": None}) for name in checklist.items}
        names = {name: item["name"] for name, item in checklist.items.items()}
        self.all[number] = {
            "id": number,
            "time": time.strftime("%H:%M"),
            "thing": checklist.subject["thing"],
            "priced": checklist.subject["priced"],
            "score": int(checklist.score() + 0.5),
            "names": names,
            "items": items,
            "answers": checklist.answers(),
            "utility_called": False,
            "approved": None,
        }
        self.all = dict(list(self.all.items())[-KEEP:])

    def change(self, number, answers, utility_called):
        """The owner corrects answers. His word replaces what the film showed."""
        scan = self.all[number]
        scan["answers"] = keep_valid(scan["answers"] | answers)
        scan["utility_called"] = utility_called
        scan["approved"] = None

    def view(self, number):
        """Everything the owner's page shows about one scan."""
        scan = self.all[number]
        if not scan["priced"]:
            return scan | {"options": [], "warnings": {}, "open": []}
        answers = {"job": "Removal"} | scan["answers"]
        kept = [name for name, factor in FACTORS.items() if answers["job"] == "Removal" or factor["on_a_trim"] == "ask" or name in answers]
        # The crane may stay open, because then he sees the price both ways
        unsure = [name for name in kept if name not in ("crane", "wires") and answers.get(name, "Not sure") == "Not sure"]
        needed = unsure if REMOVAL_NEEDS_A_VISIT and answers["job"] == "Removal" else []
        cleared = wires_are_cleared(answers, scan["utility_called"])
        return scan | {
            "options": price_options(answers, TABLE["starting_rates"]),
            "warnings": warnings(answers, scan["utility_called"]),
            "open": ([] if cleared else ["wires"]) + needed,
            "choices": {name: FACTORS[name]["answers"] for name in kept},
            "labels": {name: FACTORS[name]["label"] for name in kept},
        }

    def approve(self, number, price):
        """Only the owner approves a price, and only when nothing dangerous or unknown is left."""
        if self.view(number)["open"] or not self.all[number]["priced"]:
            return False
        self.all[number]["approved"] = price
        return True
