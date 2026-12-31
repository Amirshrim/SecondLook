"""Chooses the questions, then estimates hours, price and equipment. The owner approves or changes all of it."""
import json
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("factors-v2.json").read_text())
FACTORS = {f["id"]: f for f in DATA["factors"]}
CHECKS = [i for i, f in FACTORS.items() if f["step"] == "check"]  # file order = asking order
STARTING_RATES = {name: r["dollars"] for name, r in DATA["rates"].items()}  # he confirms these before his first price
MAX_QUESTIONS = 5  # "Not a huge form. Five questions." (T2 06:39)
MIN_JOBS = 3  # we learn from past jobs only when there are at least this many similar ones (assumption)

SOUND_WOOD = ("Price assumes sound wood. If we find rot or a hollow we couldn't see "
              "from the ground, we stop and talk to you before going on.")
DAMAGED_WOOD = ("We can see damage in this tree. If we find more once we start, "
                "we stop and talk to you before going on.")


# 1. Before the price: what to ask

def keep_valid(heard):
    """Turns yes/no into a listed answer. Drops anything else, so the question is asked instead of closed."""
    known = {}
    for i, a in heard.items():
        f = FACTORS.get(i, {"answers": []})
        a = f.get(str(a).lower(), a)
        if a in f["answers"]:
            known[i] = a
    return known


def questions(job, known):
    """known: {factor id: answer}, already through keep_valid. Call it once per job and save the list:
    calling it again after five answers would bring up the checks that were left out."""
    checks = ["size", "wires"] if job == "trim" else CHECKS
    return [i for i in checks if i not in known][:MAX_QUESTIONS]


def still_open(asked, known):
    """What is left to answer from the list we saved."""
    return [i for i in asked if i not in known]


def not_checked(known):
    """Removal checks nobody answered. Shown to the owner, never hidden."""
    return [i for i in CHECKS if i not in known]


def warnings(known):
    """Warns on every risky answer, whether he said it or tapped it."""
    return {i: FACTORS[i]["warn"][a] for i, a in known.items() if a in FACTORS[i]["warn"]}


# 2. The estimate: hours, price, what to bring

def hour_lines(job, known, crane=False):
    """Lines of (what, hours): the tree itself, then what each answer adds."""
    if job == "removal":  # skipping a check must not make the job cheaper
        known = {**{i: "Not sure" for i in CHECKS}, **known}
    add = {i: FACTORS[i].get("add_hours", {}).get(a, 0) for i, a in known.items()}
    if "drag" in add and "access" in add:  # the same hauling, so only the larger counts
        add["access" if add["drag"] >= add["access"] else "drag"] = 0
    if crane:
        add["under"] = 0  # the crane lifts pieces out, so no lowering time
    base = DATA["base_hours"][job][known.get("size", "Not sure")]
    return [("the tree", base)] + [(i, h) for i, h in add.items() if h]


def learned(job, known, rates, past):
    """(hours ratio, crew rate) from his similar past jobs: same type and size, with real hours and the price he
    says was right. Both come from the same jobs, or neither changes."""
    similar = [p for p in past if (p["job"], p["size"]) == (job, known.get("size"))
               and p.get("hours_actual") and p.get("right_price")]
    if len(similar) < MIN_JOBS:
        return 1, rates["crew_hour"]
    ratio = sum(p["hours_actual"] / p["hours_estimated"] for p in similar) / len(similar)
    rate = sum((p["right_price"] - p["items"]) / p["hours_actual"] for p in similar) / len(similar)
    return ratio, rate


def estimate(job, known, rates, past=(), crane=False):
    """One option. 'hours_before_learning' is what we save as hours_estimated, so learning never feeds on itself."""
    lines = hour_lines(job, known, crane)
    before = sum(h for _, h in lines)
    ratio, rate = learned(job, known, rates, past)
    hours = round(before * ratio, 1)
    if hours != before:
        lines.append(("your past jobs", round(hours - before, 1)))
    paid_extras = ("haul",) if job == "trim" else ("stump", "haul")  # a trim leaves no stump
    items = {i: rates[i] for i in paid_extras if known.get(i) == "Yes"}
    if crane:
        items["crane"] = rates["crane"]
    bring = [FACTORS[i]["bring"][a] for i, a in known.items() if a in FACTORS[i].get("bring", {})]
    return {"hour_lines": lines, "hours_before_learning": before, "hours": hours, "items": items,
            "price": round(hours * rate + sum(items.values())),
            "bring": bring + ["Crane"] * crane}


def options(job, known, rates, past=(), utility_called=False):
    """What he sees, the main option first. No price until he says there are no wires, or that the utility was called."""
    if known.get("wires") != "None" and not utility_called:
        return []
    if job == "trim" or known.get("crane") == "No":
        cranes = [False]
    else:
        cranes = [True, False] if known.get("crane") == "Yes" else [False, True]
    return [estimate(job, known, rates, past, c) for c in cranes]


# 3. The quote

def message_lines(job, known):
    """Lines the customer gets. If stump or hauling was not answered, nothing is claimed about it."""
    lines = []
    if job != "trim":
        lines.append(DAMAGED_WOOD if known.get("trunk") == "Rot, hollow or dead" else SOUND_WOOD)
        if "stump" in known:
            lines.append("Stump grinding: " + ("included" if known["stump"] == "Yes" else "not included"))
    if "haul" in known:
        lines.append("Hauling wood and chips: " + ("included" if known["haul"] == "Yes" else "not included"))
    return lines
