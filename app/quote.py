"""Writes the quote the customer receives. Fixed sentences, so the AI never writes to a customer."""

from app.questions import FACTORS, INCLUDED

SOUND_WOOD = (
    "Price assumes sound wood. If we find rot or a hollow we couldn't see from the ground, "
    "we stop and talk to you before going on."
)
DAMAGED_WOOD = (
    "We can see damage in this tree. If we find more once we start, we stop and talk to you before going on."
)


# Builds the text message, line by line.
def write_quote(answers: dict[str, str], tree: str, price: int, with_crane: bool) -> str:
    is_removal = answers["job"] == "Removal"
    lines = [f"{'Remove' if is_removal else 'Trim'} the {tree or 'tree'}: ${price:,}"]
    if with_crane:
        lines.append("Crane: included")
    for name in INCLUDED:
        if name in answers:
            lines.append(
                f"{FACTORS[name]['label']}: {'included' if answers[name] == 'Yes' else 'not included'}"
            )
    if is_removal:
        lines.append(DAMAGED_WOOD if answers.get("trunk") == "Rot, hollow or dead" else SOUND_WOOD)
    return "\n".join(lines)
