"""The web server. Every address the phone calls is here; the work itself is in the other files."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Cookie, Depends, FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from app import remarks, storage
from app.pdf import clean_logo, draw_quote
from app.price import price_options, wires_are_cleared
from app.questions import FACTORS, TABLE, keep_valid, next_question, warnings
from app.quote import quote_sections, wood_note, write_message
from app.understand import SAVED_RESPONSES, AIFailed, has_key, transcribe, understand

MAX_AUDIO_BYTES = 10_000_000  # a safety net: the phone already stops recording after two minutes
MAX_LOGO_BYTES = 10_000_000  # a photo from a phone fits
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


class Business(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    phone: str = Field(min_length=1, max_length=30)
    valid_days: int = Field(ge=1, le=365)
    tax_percent: float = Field(ge=0, le=30)
    terms: str = Field(max_length=300)


class TappedAnswers(BaseModel):
    answers: dict[str, str] = {}
    utility_called: bool | None = None
    remark_hours: dict[
        int, Annotated[float, Field(ge=0, le=100, multiple_of=0.5)]
    ] = {}  # remark id -> hours it adds


class AgreedPrice(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    price: int = Field(gt=0, le=1_000_000)
    with_crane: bool
    tree: str = Field(max_length=30)
    customer: str = Field(min_length=1, max_length=60)
    customer_address: str = Field(max_length=100)
    customer_phone: str = Field(max_length=30)
    today: date  # from his phone, because on the server it may already be tomorrow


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
        chosen = remarks.choose_all_questions(job, answers)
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
            if not text:  # only noise, so there is nothing for the AI to read
                storage.mark_as_read(recording["id"])
                continue
            heard = understand(text, recording["question"], storage.load_own_questions(job["id"]))
            # First his own questions, so save_answers doesn't choose one that he just answered.
            remarks.save_heard(job["id"], heard.own_answers, heard.remarks)
            answers = {name: answer for name, answer in heard.answers.items() if not was_tapped(job, name)}
            save_answers(job, answers, {name: heard.his_words[name] for name in answers})
            if heard.tree:
                job["tree"] = heard.tree
                storage.update_job(job["id"], tree=heard.tree)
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

    # The price shows while he still answers, but never before the wires are cleared.
    wires_cleared = wires_are_cleared(answers, job["utility_called"])
    can_price = "job" in answers and wires_cleared
    # Only his own finished jobs count. The made-up samples must never change his price.
    own_jobs = [saved for saved in storage.load_jobs(owner_id) if not saved["is_sample"]]
    past_jobs = [saved for saved in own_jobs if saved["actual_hours"] is not None]
    mentioned = storage.load_remarks(job["id"])
    remark_hours = sum(remark["hours"] or 0 for remark in mentioned)
    quote = storage.load_quote(job["id"]) or {}
    return {
        **job,
        "has_quote": bool(quote),
        "customer_address": quote.get("customer_address", ""),
        "customer_phone": quote.get("customer_phone", ""),
        "problem": problem,
        "has_unread": bool(storage.load_unread_recordings(job["id"])),
        "said": storage.load_words(job["id"]),
        "question": question,
        "remarks": mentioned,
        "warnings": warnings(answers, job["utility_called"]),
        "wires_cleared": wires_cleared,
        "options": price_options(answers, rates_of(owner_id), past_jobs, remark_hours) if can_price else [],
    }


# Shows his business without the logo picture itself, only whether there is one.
def describe_business(owner_id: str) -> dict[str, Any] | None:
    business = storage.load_business(owner_id)
    return business and {**business, "logo": business["logo"] is not None}


# --- The addresses ---


# Everything the phone needs when the page opens.
@app.get("/api/start")
def start(owner_id: Owner) -> dict[str, Any]:
    return {
        "rates": rates_of(owner_id),
        "rates_are_set": storage.load_rates(owner_id) is not None,
        "business": describe_business(owner_id),
        "factors": TABLE["factors"],
        "examples": [] if has_key() else SAVED_RESPONSES,
    }


@app.put("/api/business")
def set_business(owner_id: Owner, business: Business) -> dict[str, Any] | None:
    storage.save_business(owner_id, business.model_dump())
    return describe_business(owner_id)


@app.put("/api/business/logo")
def set_logo(owner_id: Owner, logo: UploadFile) -> dict[str, Any] | None:
    if (logo.size or 0) > MAX_LOGO_BYTES:
        raise HTTPException(413, "This picture is too big. Everything else was saved.")
    try:
        storage.save_logo(owner_id, clean_logo(logo.file.read()))
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise HTTPException(
            422, "This logo is not a picture we can read. Everything else was saved."
        ) from error
    return describe_business(owner_id)


# His saved logo, for the top of the quote on the screen.
@app.get("/api/business/logo")
def show_logo(owner_id: Owner) -> Response:
    business = storage.load_business(owner_id)
    if business is None or business["logo"] is None:
        raise HTTPException(404, "There is no logo yet.")
    return Response(business["logo"], media_type="image/png")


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
    problem = add_words(job, text, audio, question=None)
    if not problem and not storage.load_words(job["id"]):  # only noise, so there is no job to keep
        storage.remove_empty_job(job["id"])
        raise HTTPException(422, "I didn't hear any words. Try again, or type it.")
    return describe_job(job, owner_id, problem)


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


# Step 2, by tapping. Also used to correct an answer, to say the utility was called,
# or to say how many hours a remark adds.
@app.put("/api/jobs/{job_id}/answers")
def answer_by_tapping(owner_id: Owner, job: Job, tapped: TappedAnswers) -> dict[str, Any]:
    save_answers(job, tapped.answers, {})
    if tapped.utility_called is not None:
        job["utility_called"] = tapped.utility_called
        storage.update_job(job["id"], utility_called=tapped.utility_called)
    for remark_id, hours in tapped.remark_hours.items():
        remarks.save_hours(job["id"], remark_id, hours)
    return describe_job(job, owner_id)


# Takes something he mentioned off this job, and stops asking about it on the next ones.
@app.delete("/api/jobs/{job_id}/remarks/{remark_id}")
def remove_remark(owner_id: Owner, job: Job, remark_id: int) -> dict[str, Any]:
    save_answers(job, {}, {})  # the price may change, so the job becomes a draft again
    storage.remove_remark(job["id"], remark_id)
    return describe_job(job, owner_id)


# Tries again to read what the AI couldn't read before.
@app.post("/api/jobs/{job_id}/read")
def read_again(owner_id: Owner, job: Job) -> dict[str, Any]:
    return describe_job(job, owner_id, read_recordings(job))


# Step 3: he agrees to a price, ours or his own, and gets the quote for the customer.
@app.post("/api/jobs/{job_id}/agree")
def agree_on_price(owner_id: Owner, job: Job, agreed: AgreedPrice) -> dict[str, Any]:
    refuse_if_finished(job)
    business = storage.load_business(owner_id)
    if business is None:
        raise HTTPException(409, "Tell us about your business first, so the quote has your name on it.")
    described = describe_job(job, owner_id)
    options = described["options"]
    option = next((option for option in options if option["with_crane"] == agreed.with_crane), None)
    has_open_remark = any(remark["hours"] is None for remark in described["remarks"])
    if option is None or described["question"] or has_open_remark:
        raise HTTPException(409, "Answer the questions first, then agree to a price.")
    old_quote = storage.load_quote(job["id"])
    number = old_quote["number"] if old_quote else storage.next_quote_number(owner_id)
    what_he_agreed = (job["answers"], agreed.tree, agreed.price, agreed.with_crane)
    pdf = draw_quote(
        business=business,
        logo=business["logo"],
        number=f"Q-{agreed.today.year}-{number:03}",
        day=agreed.today,
        customer={
            "name": agreed.customer,
            "address": agreed.customer_address,
            "phone": agreed.customer_phone,
        },
        sections=quote_sections(*what_he_agreed, rates_of(owner_id), calculated_price=option["price"]),
        price=agreed.price,
        note=wood_note(job["answers"]),
    )
    storage.save_quote(job["id"], number, agreed.customer_address, agreed.customer_phone, pdf)
    saved = {
        "price": agreed.price,
        "tree": agreed.tree,
        "customer": agreed.customer,
        "quote": write_message(*what_he_agreed, business),
        **{column: option[column] for column in ("hours", "hours_before_learning", "extras_cost")},
    }
    storage.update_job(job["id"], **saved)
    return describe_job({**job, **saved}, owner_id)


# The quote as a PDF file, exactly as it was when he agreed to it.
@app.get("/api/jobs/{job_id}/quote.pdf")
def show_quote(job: Job) -> Response:
    quote = storage.load_quote(job["id"])
    if quote is None or job["price"] is None:
        raise HTTPException(404, "This job has no quote yet.")
    return Response(quote["pdf"], media_type="application/pdf")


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
