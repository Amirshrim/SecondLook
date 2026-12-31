"""Things he mentions that are not in the decision table, such as a wasp nest, and how they become his own questions.

The first time, he says how many hours it adds. From the next job on, the app asks about it by itself.
"""

from typing import Any

from app import storage
from app.questions import CHECKS, MAX_CHECKS, choose_questions
from app.understand import simplify, was_said

MAX_OPEN_REMARKS = 2  # new things we ask about at one time, so it never becomes a long form


# Checks if two texts may be about the same thing: one is inside the other.
def is_similar(one: str, other: str) -> bool:
    return was_said(one, other) or was_said(other, one)


# Saves what the AI heard about his own questions, and then the new remarks.
# "own_answers" holds a Yes or No for each of his own questions that he answered.
def save_heard(job_id: int, own_answers: dict[int, str], remarks: list[str]) -> None:
    on_this_job = {saved["own_question_id"]: saved for saved in storage.load_remarks(job_id)}
    for question in storage.load_own_questions(job_id):
        similar = [remark for remark in remarks if is_similar(remark, question["words"])]
        remarks = [remark for remark in remarks if remark not in similar]
        said_the_same = simplify(question["words"]) in [simplify(remark) for remark in similar]
        answer = own_answers.get(question["id"], "Yes" if said_the_same else None)

        # Yes adds the hours from last time. If his words are only similar, the hours stay empty and he decides.
        hours = None
        if answer:
            hours = question["hours"] if answer == "Yes" else 0
        saved = on_this_job.get(question["id"])
        if saved is None and (answer or similar):
            storage.add_remark(job_id, question["words"], question["id"], hours)
        # Hours that are already there stay, because he may have typed them. He can change them on the screen.
        elif saved and saved["hours"] is None and hours is not None:
            storage.save_remark_hours(saved["id"], hours)

    for remark in remarks:
        saved_remarks = storage.load_remarks(job_id)
        is_new = not any(is_similar(remark, saved["words"]) for saved in saved_remarks)
        still_open = [saved for saved in saved_remarks if saved["hours"] is None and not saved["is_asked"]]
        if is_new and len(still_open) < MAX_OPEN_REMARKS:
            storage.add_remark(job_id, remark)


# Picks the questions for this job, his own included. Returns the ones from the decision table.
# If he changed a removal to a trim or back, we choose again, and what he already answered uses up places.
def choose_all_questions(job: dict[str, Any], answers: dict[str, str]) -> list[str]:
    storage.remove_unanswered_own_questions(job["id"])
    on_this_job = storage.load_remarks(job["id"])
    known = [remark["own_question_id"] for remark in on_this_job]
    own = [question for question in storage.load_own_questions(job["id"]) if question["id"] not in known]

    answered = [name for name in job["chosen_questions"] if name in answers]
    used = [name for name in answered if name in CHECKS] + [
        saved for saved in on_this_job if saved["is_asked"]
    ]
    from_table, own_to_ask = choose_questions(answers, own, places=MAX_CHECKS - len(used))
    for question in own_to_ask:
        storage.add_remark(job["id"], question["words"], question["id"], is_asked=True)
    return answered + from_table


# Saves the hours he gave. This is where the app learns: a new remark becomes his own question for the next jobs.
def save_hours(job_id: int, remark_id: int, hours: float) -> None:
    remark = next((saved for saved in storage.load_remarks(job_id) if saved["id"] == remark_id), None)
    if remark is None:
        return
    storage.save_remark_hours(remark_id, hours)
    if hours == 0:
        return
    question_id = remark["own_question_id"]
    if question_id is None:  # he may have added the same words on another job since then
        same = [
            question["id"]
            for question in storage.load_own_questions(job_id)
            if simplify(question["words"]) == simplify(remark["words"])
        ]
        if not same:
            storage.add_own_question(job_id, remark_id, remark["words"], hours)
            return
        question_id = same[0]
        storage.link_remark(remark_id, question_id)
    storage.update_own_question(question_id, hours)
