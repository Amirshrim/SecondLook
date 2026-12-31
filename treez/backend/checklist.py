"""The list of details a quote needs, what was already collected, and the score. No AI here."""

import json
import pathlib

SUBJECTS = json.loads((pathlib.Path(__file__).parent / "subjects.json").read_text())
TRIES = 2  # how many times we come back to an item before leaving it to Dave


class Checklist:
    def __init__(self, subject):
        self.subject = SUBJECTS[subject]
        self.items = {item["id"]: item for item in self.subject["items"]}
        self.found = {}  # item id -> {"state": "ok" or "half", "note": "..."}
        self.tries = dict.fromkeys(self.items, 0)  # how many times each item was given up

    def save(self, item, state, note):
        """Keeps one detail. A clear answer may replace an uncertain one, never the other way round."""
        if item not in self.items or state not in ("ok", "half"):
            return False
        if self.found.get(item, {}).get("state") == "ok":
            return False
        self.found[item] = {"state": state, "note": str(note)[:90]}
        return True

    def next(self):
        """The item to ask for now. One that didn't work waits behind the others. None when there is nothing left to try."""
        missing = [item for item in self.items.values() if item["id"] not in self.found and self.tries[item["id"]] < TRIES]
        return min(missing, key=lambda item: self.tries[item["id"]], default=None)

    def score(self):
        """Out of 100. An uncertain detail is worth half."""
        return sum(self.items[i]["points"] / (1 if f["state"] == "ok" else 2) for i, f in self.found.items())
