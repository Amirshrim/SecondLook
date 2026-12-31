"""The web server. Every address the phone calls is here; the work itself is in the other files."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Cookie, Depends, FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import storage
from app.price import price_options, wires_are_cleared
from app.questions import FACTORS, TABLE, choose_questions, keep_valid, next_question, warnings
from app.quote import write_quote
from app.understand import SAVED_RESPONSES, AIFailed, has_key, transcribe, understand

MAX_AUDIO_BYTES = 10_000_000  # a safety net: the phone already stops recording after two minutes
ONE_YEAR = 365 * 24 * 60 * 60

load_dotenv()  # reads the AI key from the .env file, if there is one


@asynccontextmanager
async def prepare_database(_: FastAPI) -> AsyncIterator[None]:
    storage.create_tables()
    yield


app = FastAPI(title="Second Look", lifespan=prepare_database)


# --- What the phone may send. Anything else is refused before our code runs. ---


class Rates(BaseModel):
    crew_hour: int = Field(gt=0, le=10_000)
    crane: int = Field(ge=0, le=100_000)
    stump: int = Field(ge=0, le=100_000)
    haul: int = Field(ge=0, le=100_000)


class TappedAnswers(BaseModel):
    answers: dict[str, str] = {}
    utility_called: bool | None = None


class AgreedPrice(BaseModel):
    price: int = Field(gt=0, le=1_000_000)
    with_crane: bool
    tree: str = Field(max_length=60)
    customer: str = Field(max_length=100)


class Result(BaseModel):
    actual_hours: float = Field(gt=0, le=1_000)
    right_price: int = Field(gt=0, le=1_000_000)


# --- Who is asking, and for which job ---


# Recognizes the phone by its cookie. A new phone gets a new cookie, so there is no sign-up.
def current_owner(
    request: Request, response: Response, owner_id: Annotated[str | None, Cookie()] = None
) -> str:
    if owner_id and storage.owner_exists(owner_id):
        return owner_id
    new_id = uuid4().hex
    storage.add_owner(new_id)
    is_https = request.url.scheme == "https"
    response.set_cookie("owner_id", new_id, max_age=ONE_YEAR, httponly=True, samesite="lax", secure=is_https)
    return new_id


Owner = Annotated[str, Depends(current_owner)]


# Loads the job from the address, such as /api/jobs/7.
def current_job(owner_id: Owner, job_id: int) -> dict[str, Any]:
    job = storage.load_job(owner_id, job_id)
    if job is None:
        raise HTTPException(404, "This job was not found on this phone.")
    return job


Job = Annotated[dict[str, Any], Depends(current_job)]


def refuse_if_finished(job: dict[str, Any]) -> None:
    if job["actual_hours"] is not None:
        raise HTTPException(409, "This job is finished, so it can't be changed.")


def rates_of(owner_id: str) -> dict[str, int]:
    return storage.load_rates(owner_id) or TABLE["starting_rates"]


# --- The steps of one job ---


# Saves new answers. If the job had an agreed price, it becomes a draft again, because the price may be wrong now.
def save_answers(job: dict[str, Any], new_answers: dict[str, str], new_words: dict[str, str]) -> None:
    refuse_if_finished(job)
    answers = keep_valid({**job["answers"], **new_answers})
    chosen = job["chosen_questions"]
    if "job" in answers and answers["job"] != job["answers"].get("job"):
        chosen = choose_questions(answers)
    old_words = {name: words for name, words in job["heard_words"].items() if name not in new_answers}
    job.update(answers=answers, chosen_questions=chosen, heard_words={**old_words, **new_words}, price=None)
    columns = ("answers", "chosen_questions", "heard_words", "price")
    storage.update_job(job["id"], **{column: job[column] for column in columns})


# Checks if he tapped this answer. A tapped answer has no words behind it, and it wins over what the AI heard.
def was_tapped(job: dict[str, Any], name: str) -> bool:
    return name in job["answers"] and name not in job["heard_words"]


# Reads everything the AI hasn't read yet. If the AI fails, the recording stays saved and the problem is returned.
def read_recordings(job: dict[str, Any]) -> str | None:
    try:
        for recording in storage.load_unread_recordings(job["id"]):
            text = recording["text"]
            if text is None:
                text = transcribe(recording["audio"], recording["file_name"])
                storage.save_transcript(recording["id"], text)
            tree, heard, words = understand(text, recording["question"])
            heard = {name: answer for name, answer in heard.items() if not was_tapped(job, name)}
            save_answers(job, heard, {name: words[name] for name in heard})
            if tree:
                job["tree"] = tree
                storage.update_job(job["id"], tree=tree)
            storage.mark_as_read(recording["id"])
    except AIFailed as failure:
        return f"{failure} What you said is saved."
    return None


# Saves what he said or typed, then lets the AI read it.
def add_words(job: dict[str, Any], text: str, audio: UploadFile | None, question: str | None) -> str | None:
    refuse_if_finished(job)
    sound = audio.file.read() if audio else None
    storage.add_recording(job["id"], text or None, sound, audio.filename if audio else None, question)
    return read_recordings(job)


# Stops empty or huge input before a job is created for it.
def check_words(text: Annotated[str, Form(max_length=2_000)] = "", audio: UploadFile | None = None) -> None:
    if not text.strip() and not (audio and audio.size):
        raise HTTPException(422, "Nothing was recorded. Try again or type it.")
    if audio and (audio.size or 0) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "This recording is too long. Keep it under two minutes.")


# Builds everything the phone shows about one job.
def describe_job(job: dict[str, Any], owner_id: str, problem: str | None = None) -> dict[str, Any]:
    answers, chosen = job["answers"], job["chosen_questions"]
    name = next_question(chosen, answers)
    question = None
    if name:
        number = len([asked for asked in chosen if asked in answers]) + 1
        question = {**FACTORS[name], "number": number, "total": len(chosen)}

    ready = question is None and wires_are_cleared(answers, job["utility_called"])
    # Only his own finished jobs count. The made-up samples must never change his price.
    own_jobs = [saved for saved in storage.load_jobs(owner_id) if not saved["is_sample"]]
    past_jobs = [saved for saved in own_jobs if saved["actual_hours"] is not None]
    return {
        **job,
        "problem": problem,
        "has_unread": bool(storage.load_unread_recordings(job["id"])),
        "question": question,
        "warnings": warnings(answers, job["utility_called"]),
        "options": price_options(answers, rates_of(owner_id), past_jobs) if ready else [],
    }


# --- The addresses ---


# Everything the phone needs when the page opens.
@app.get("/api/start")
def start(owner_id: Owner) -> dict[str, Any]:
    return {
        "rates": rates_of(owner_id),
        "rates_are_set": storage.load_rates(owner_id) is not None,
        "factors": TABLE["factors"],
        "examples": [] if has_key() else SAVED_RESPONSES,
    }


@app.put("/api/rates")
def set_rates(owner_id: Owner, rates: Rates) -> dict[str, int]:
    storage.save_rates(owner_id, rates.model_dump())
    return rates.model_dump()


@app.get("/api/jobs")
def list_jobs(owner_id: Owner) -> list[dict[str, Any]]:
    return storage.load_jobs(owner_id)


# Step 1: he describes the job.
@app.post("/api/jobs", dependencies=[Depends(check_words)])
def create_job(
    owner_id: Owner, text: Annotated[str, Form()] = "", audio: UploadFile | None = None
) -> dict[str, Any]:
    job = current_job(owner_id, storage.add_job(owner_id))
    return describe_job(job, owner_id, add_words(job, text, audio, question=None))


@app.get("/api/jobs/{job_id}")
def show_job(owner_id: Owner, job: Job) -> dict[str, Any]:
    return describe_job(job, owner_id)


# Step 2, by voice: he answers one question or several at once.
@app.post("/api/jobs/{job_id}/words", dependencies=[Depends(check_words)])
def answer_by_voice(
    owner_id: Owner,
    job: Job,
    text: Annotated[str, Form()] = "",
    audio: UploadFile | None = None,
    question: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    return describe_job(job, owner_id, add_words(job, text, audio, question))


# Step 2, by tapping. Also used to correct an answer, or to say the utility was called.
@app.put("/api/jobs/{job_id}/answers")
def answer_by_tapping(owner_id: Owner, job: Job, tapped: TappedAnswers) -> dict[str, Any]:
    save_answers(job, tapped.answers, {})
    if tapped.utility_called is not None:
        job["utility_called"] = tapped.utility_called
        storage.update_job(job["id"], utility_called=tapped.utility_called)
    return describe_job(job, owner_id)


# Tries again to read what the AI couldn't read before.
@app.post("/api/jobs/{job_id}/read")
def read_again(owner_id: Owner, job: Job) -> dict[str, Any]:
    return describe_job(job, owner_id, read_recordings(job))


# Step 3: he agrees to a price, ours or his own, and gets the text for the customer.
@app.post("/api/jobs/{job_id}/agree")
def agree_on_price(owner_id: Owner, job: Job, agreed: AgreedPrice) -> dict[str, Any]:
    refuse_if_finished(job)
    options = describe_job(job, owner_id)["options"]
    option = next((option for option in options if option["with_crane"] == agreed.with_crane), None)
    if option is None:
        raise HTTPException(409, "Answer the questions first, then agree to a price.")
    saved = {
        "price": agreed.price,
        "tree": agreed.tree.strip(),
        "customer": agreed.customer.strip(),
        "quote": write_quote(job["answers"], agreed.tree.strip(), agreed.price, agreed.with_crane),
        **{column: option[column] for column in ("hours", "hours_before_learning", "extras_cost")},
    }
    storage.update_job(job["id"], **saved)
    return describe_job({**job, **saved}, owner_id)


# Step 4, after the job: how long it really took and what the right price was. The next prices learn from it.
@app.post("/api/jobs/{job_id}/result")
def save_result(owner_id: Owner, job: Job, result: Result) -> dict[str, Any]:
    refuse_if_finished(job)
    if job["price"] is None:
        raise HTTPException(409, "Agree to a price first.")
    storage.update_job(job["id"], **result.model_dump())
    return describe_job({**job, **result.model_dump()}, owner_id)


# Serves the page itself. This stays last, so it doesn't hide the addresses above.
app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "web", html=True))
