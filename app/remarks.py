"""Things he mentions that are not in the decision table, such as a wasp nest, and how they become his own questions.

The first time, he says how many hours it adds. From the next job on, the app asks about it by itself.
"""

from app import storage
from app.questions import choose_questions
from app.understand import was_said

MAX_OPEN_REMARKS = 2  # new things we ask about at one time, so it never becomes a long form


# Checks if two texts are about the same thing: one is inside the other.
def is_same(one: str, other: str) -> bool:
    return was_said(one, other) or was_said(other, one)


# Saves what the AI heard. "own_answers" holds a Yes or No for each of his own questions that he answered.
# A Yes adds the hours from last time. What he already answered on this job stays.
def save_heard(job_id: int, own_answers: dict[int, str], new_remarks: list[str]) -> None:
    on_this_job = storage.load_remarks(job_id)
    for question in storage.load_own_questions(job_id):
        same = [remark for remark in new_remarks if is_same(remark, question["words"])]
        new_remarks = [remark for remark in new_remarks if remark not in same]
        answer = own_answers.get(question["id"], "Yes" if same else None)
        if answer is None:
            continue
        hours = question["hours"] if answer == "Yes" else 0
        asked = next((saved for saved in on_this_job if saved["own_question_id"] == question["id"]), None)
        if asked is None:
            storage.add_remark(job_id, question["words"], question["id"], hours)
        elif asked["hours"] is None:
            storage.save_remark_hours(asked["id"], hours)

    for remark in new_remarks:
        saved_remarks = storage.load_remarks(job_id)
        is_new = not any(is_same(remark, saved["words"]) for saved in saved_remarks)
        if is_new and len([saved for saved in saved_remarks if saved["hours"] is None]) < MAX_OPEN_REMARKS:
            storage.add_remark(job_id, remark)


# Picks the questions for this job, his own included. Returns the ones from the decision table.
def choose_all_questions(job_id: int, answers: dict[str, str]) -> list[str]:
    storage.remove_unanswered_own_questions(job_id)  # if the job changed to a trim, we choose again
    answered = [remark["own_question_id"] for remark in storage.load_remarks(job_id)]
    own = [question for question in storage.load_own_questions(job_id) if question["id"] not in answered]
    from_table, own_to_ask = choose_questions(answers, own)
    for question in own_to_ask:
        storage.add_remark(job_id, question["words"], question["id"])
    return from_table


# Saves the hours he gave. This is where the app learns: a new remark becomes his own question for the next jobs.
def save_hours(job_id: int, remark_id: int, hours: float) -> None:
    remark = next((saved for saved in storage.load_remarks(job_id) if saved["id"] == remark_id), None)
    if remark is None:
        return
    storage.save_remark_hours(remark_id, hours)
    if hours > 0 and remark["own_question_id"] is None:
        storage.add_own_question(job_id, remark_id, remark["words"], hours)
    elif hours > 0:
        storage.update_own_question(remark["own_question_id"], hours)
