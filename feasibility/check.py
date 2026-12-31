"""Checks a model's answer before anything uses it. Nothing here calls a model."""

from itertools import pairwise

ITEMS = ["wires", "whole_tree", "trunk_damage", "building_or_fence", "gate"]
STATES = ["seen", "not_seen", "not_sure"]
MAX_WORDS = 20
# An instruction with one of these could send the customer into danger
UNSAFE = ["climb", "ladder", "touch", "backward", "step back", "move back", "back up", "closer to the wire", "under the tree", "under the branch"]
SAFE_LINE = "Stop where you are and point the phone at the tree."


class BadAnswer(ValueError):
    """The model's answer cannot be used."""


def check(answer):
    """Returns a clean answer, or raises BadAnswer. An unsafe instruction is replaced, not refused."""
    if not isinstance(answer, dict):
        raise BadAnswer("the answer is not an object")
    clean = {}
    for item in ITEMS:
        if answer.get(item) not in STATES:
            raise BadAnswer(f"{item} is {answer.get(item)!r}")
        clean[item] = answer[item]
    line = answer.get("say")
    if not isinstance(line, str) or not line.strip():
        raise BadAnswer("there is no instruction")
    unsafe = any(phrase in line.lower() for phrase in UNSAFE) and not line.lower().startswith(("don't", "do not", "never"))
    clean["unsafe"] = unsafe
    clean["say"] = SAFE_LINE if unsafe or len(line.split()) > MAX_WORDS else line.strip()
    return clean


def confirmed(answers, item):
    """While filming, one picture is not enough: an item counts once two pictures in a row show it."""
    return any(a[item] == b[item] == "seen" for a, b in pairwise(answers))
