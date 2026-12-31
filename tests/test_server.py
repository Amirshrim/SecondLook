"""Runs the whole workflow through the server, on saved AI responses."""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import remarks, server, storage, understand
from app.questions import CHECKS
from app.understand import SAVED_RESPONSES, AIFailed, Reading

OAK, PINE, MAPLE, OAK_ANSWERS, PINE_ANSWERS = [saved["text"] for saved in SAVED_RESPONSES]


BUSINESS = {
    "name": "Tall Oak Tree Care",
    "phone": "555-0100",
    "valid_days": 30,
    "tax_percent": 0,
    "terms": "Payment is due when the job is done.",
}


# A phone that finished the setup, on an empty database, with no AI key.
@pytest.fixture
def phone(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_FILE", str(tmp_path / "test.db"))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with TestClient(server.app) as client:
        client.put("/api/business", json=BUSINESS)
        yield client


def tap(phone, job, answers):
    return phone.put(f"/api/jobs/{job['id']}/answers", json={"answers": answers}).json()


def agree(phone, job, price, with_crane=False, customer="Dana Miller"):
    body = {"price": price, "with_crane": with_crane, "tree": job["tree"], "today": "2026-12-31"}
    body |= {"customer": customer, "customer_address": "12 Maple Street", "customer_phone": ""}
    return phone.post(f"/api/jobs/{job['id']}/agree", json=body)


def quoted_oak(phone):
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    job = phone.post(f"/api/jobs/{job['id']}/words", data={"text": OAK_ANSWERS, "question": "size"}).json()
    job = tap(phone, job, {"stump": "No", "haul": "Yes"})
    return agree(phone, job, job["options"][0]["price"]).json()


def test_oak_from_recording_to_log(phone):
    job = quoted_oak(phone)
    assert job["quote"].startswith("Remove the red oak: $3,560\nStump grinding: not included")
    finished = phone.post(f"/api/jobs/{job['id']}/result", json={"actual_hours": 16, "right_price": 4500})
    assert finished.status_code == 200
    newest = phone.get("/api/jobs").json()[0]
    assert (newest["customer"], newest["actual_hours"], newest["right_price"]) == ("Dana Miller", 16, 4500)
    assert phone.put(f"/api/jobs/{job['id']}/answers", json={}).status_code == 409


def test_the_quote_is_a_pdf_and_keeps_its_number_when_changed(phone):
    job = quoted_oak(phone)
    address = f"/api/jobs/{job['id']}/quote.pdf"
    assert phone.get(address).content.startswith(b"%PDF")
    job = tap(phone, job, {"stump": "Yes"})
    assert job["customer_address"] == "12 Maple Street"  # he doesn't type it again
    assert phone.get(address).status_code == 404  # the old quote can't be sent by mistake
    agree(phone, job, 3800)
    assert storage.load_quote(job["id"])["number"] == 1
    agree(phone, quoted_oak(phone), 3560)
    assert storage.load_quote(job["id"] + 1)["number"] == 2


def test_a_sample_job_has_no_quote_to_send(phone):
    sample = phone.get("/api/jobs").json()[0]
    assert phone.get(f"/api/jobs/{sample['id']}").json()["has_quote"] is False
    assert quoted_oak(phone)["has_quote"] is True


def test_a_quote_with_long_texts_fits_on_one_page(phone):
    long_name = "Tall Oak Tree Care and Land Clearing Company of North Ohio"
    phone.put(
        "/api/business",
        json={**BUSINESS, "name": long_name, "tax_percent": 7.25, "terms": "Long terms. " * 24},
    )
    picture = BytesIO()
    Image.new("RGB", (100, 100)).save(picture, "PNG")
    phone.put("/api/business/logo", files={"logo": picture.getvalue()})
    job = quoted_oak(phone)
    assert b"/Count 1\n" in storage.load_quote(job["id"])["pdf"]


def test_no_quote_without_a_customer_or_a_business(phone):
    job = tap(phone, quoted_oak(phone), {})
    assert agree(phone, job, 3560, customer=" ").status_code == 422
    phone.cookies.clear()
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert "business" in agree(phone, job, 3560).json()["detail"]


def test_a_logo_must_be_a_picture(phone):
    assert phone.put("/api/business/logo", files={"logo": ("logo.png", b"not a picture")}).status_code == 422
    picture = BytesIO()
    Image.new("RGB", (2000, 1000), "green").save(picture, "PNG")
    assert phone.put("/api/business/logo", files={"logo": picture.getvalue()}).json()["logo"] is True
    phone.put("/api/business", json=BUSINESS)  # changing other details keeps the logo
    assert phone.get("/api/start").json()["business"]["logo"] is True
    assert phone.get("/api/business/logo").content.startswith(b"\x89PNG")
    assert phone.get(f"/api/jobs/{quoted_oak(phone)['id']}/quote.pdf").status_code == 200


def test_customer_refusing_a_crane_does_not_close_the_question(phone):
    job = phone.post("/api/jobs", data={"text": PINE}).json()
    assert "crane" in job["chosen_questions"] and "crane" not in job["answers"]


def test_pine_shows_the_price_with_and_without_a_crane(phone):
    job = phone.post("/api/jobs", data={"text": PINE}).json()
    job = phone.post(f"/api/jobs/{job['id']}/words", data={"text": PINE_ANSWERS}).json()
    assert [(option["with_crane"], option["price"]) for option in job["options"]] == [
        (True, 3620),
        (False, 2600),
    ]


def test_something_outside_the_table_adds_only_the_hours_he_gives(phone):
    job = phone.post("/api/jobs", data={"text": MAPLE}).json()
    job = tap(phone, job, {"trunk": "None seen", "stump": "No", "haul": "No"})
    [nest] = job["remarks"]
    assert (nest["words"], nest["hours"]) == ("a wasp nest up top", None)
    hours_without_it = job["options"][0]["hours"]
    assert job["question"] is None and agree(phone, job, 1200).status_code == 409  # he didn't say yet

    address = f"/api/jobs/{job['id']}/answers"
    for refused in (-1, 0.25):
        assert phone.put(address, json={"remark_hours": {nest["id"]: refused}}).status_code == 422
    skipped = phone.put(address, json={"remark_hours": {nest["id"]: 0}}).json()
    assert skipped["options"][0]["hours"] == hours_without_it
    job = phone.put(address, json={"remark_hours": {nest["id"]: 1.5}}).json()
    assert job["options"][0]["hours"] == hours_without_it + 1.5
    agreed = agree(phone, job, job["options"][0]["price"]).json()
    assert agreed["hours"] == hours_without_it + 1.5 and "wasp" not in agreed["quote"]


def set_hours(phone, job, hours):
    body = {"remark_hours": {job["remarks"][0]["id"]: hours}}
    return phone.put(f"/api/jobs/{job['id']}/answers", json=body).json()


# He mentions a wasp nest on one job. On the next one, where he forgets it, the app asks.
def test_mentioned_on_one_job_and_asked_on_the_next(phone):
    set_hours(phone, phone.post("/api/jobs", data={"text": MAPLE}).json(), 1.5)

    job = phone.post("/api/jobs", data={"text": OAK}).json()
    [nest] = job["remarks"]
    assert (nest["words"], nest["hours"], nest["last_hours"]) == ("a wasp nest up top", None, 1.5)
    assert job["chosen_questions"] == [
        "size",
        "wires",
        "crane",
        "drag",
        "stump",
        "haul",
    ]  # five with the nest

    set_hours(phone, job, 3)
    next_job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert next_job["remarks"][0]["last_hours"] == 3  # it remembers his last number

    phone.delete(f"/api/jobs/{next_job['id']}/remarks/{next_job['remarks'][0]['id']}")
    assert phone.post("/api/jobs", data={"text": OAK}).json()["remarks"] == []

    phone.cookies.clear()  # another owner never sees his questions
    assert phone.post("/api/jobs", data={"text": OAK}).json()["remarks"] == []


def test_his_own_question_said_again_opens_once_and_waits_for_him(phone, monkeypatch):
    set_hours(phone, phone.post("/api/jobs", data={"text": MAPLE}).json(), 1.5)
    [nest] = phone.post("/api/jobs", data={"text": MAPLE}).json()["remarks"]
    assert (nest["hours"], nest["last_hours"]) == (None, 1.5)

    own = f"own-{nest['own_question_id']}"

    def hear(answer, words):
        heard = [
            {"question": "job", "answer": "Removal", "his_words": "remove"},
            {"question": own, "answer": answer, "his_words": words},
            {"question": "own-99", "answer": "Yes", "his_words": words},  # he has no such question
        ]
        reading = Reading.model_validate({"tree": None, "answers": heard, "remarks": [words]})
        monkeypatch.setattr(understand, "ask_model", lambda *_: reading)
        job = phone.post("/api/jobs", data={"text": f"Remove it, {words}."}).json()
        return [(remark["words"], remark["hours"]) for remark in job["remarks"]]

    assert hear("Yes", "hornets up there") == [("a wasp nest up top", None)]
    assert hear("No", "no nests this time") == [("a wasp nest up top", 0)]


def learn_question(phone, words, hours):
    job = phone.post("/api/jobs", data={"text": PINE}).json()
    storage.add_remark(job["id"], words)
    [remark] = [saved for saved in storage.load_remarks(job["id"]) if saved["words"] == words]
    phone.put(f"/api/jobs/{job['id']}/answers", json={"remark_hours": {remark["id"]: hours}})


def test_his_own_questions_never_push_out_the_drag(phone):
    learn_question(phone, "a wasp nest", 1)
    learn_question(phone, "a parked boat", 2)
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert "drag" in job["chosen_questions"] and len(job["remarks"]) == 1


def test_the_same_words_on_two_open_jobs_become_one_question(phone):
    drafts = [phone.post("/api/jobs", data={"text": MAPLE}).json() for _ in range(2)]
    for draft in drafts:
        set_hours(phone, draft, 1.5)
    assert len(phone.post("/api/jobs", data={"text": OAK}).json()["remarks"]) == 1
    assert len(storage.load_own_questions(drafts[0]["id"])) == 1


def test_a_trim_and_back_never_asks_more_than_five_checks(phone):
    learn_question(phone, "a wasp nest", 1)
    learn_question(phone, "a parked boat", 2)
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    job = tap(phone, job, {"size": "60 to 80 ft", "wires": "None", "crane": "No", "drag": "Short and flat"})
    job = set_hours(phone, job, 0)
    tap(phone, job, {"job": "Trim"})
    job = tap(phone, job, {"job": "Removal"})
    checks = [name for name in job["chosen_questions"] if name in CHECKS]
    assert len(checks) + len(job["remarks"]) == 5
    assert job["question"]["id"] == "crane"  # a trim has no crane, so that answer is gone


def test_similar_words_only_open_the_question(phone):
    learn_question(phone, "a fence", 3)
    job = phone.post("/api/jobs", data={"text": PINE}).json()
    storage.remove_unanswered_own_questions(job["id"])
    remarks.save_heard(job["id"], {}, ["nails from a fence in the trunk"])
    [fence] = storage.load_remarks(job["id"])
    assert (fence["words"], fence["hours"], fence["last_hours"]) == ("a fence", None, 3)


def test_an_item_that_adds_nothing_is_not_asked_again(phone):
    set_hours(phone, phone.post("/api/jobs", data={"text": MAPLE}).json(), 0)
    assert phone.post("/api/jobs", data={"text": OAK}).json()["remarks"] == []


def test_the_same_remark_is_kept_once_and_only_two_are_asked(phone):
    job_id = phone.post("/api/jobs", data={"text": MAPLE}).json()["id"]
    remarks.save_heard(job_id, {}, ["wasp nest", "old tree house", "a parked boat"])
    words = [remark["words"] for remark in storage.load_remarks(job_id)]
    assert words == ["a wasp nest up top", "old tree house"]


def test_changing_an_answer_cancels_the_agreed_price(phone):
    job = tap(phone, quoted_oak(phone), {"drag": "Short and flat"})
    assert job["price"] is None and job["options"][0]["hours"] == 12


def test_no_price_near_wires_until_the_utility_is_called(phone):
    job = tap(phone, quoted_oak(phone), {"wires": "Near or touching"})
    assert job["options"] == [] and agree(phone, job, 100).status_code == 409
    job = phone.put(f"/api/jobs/{job['id']}/answers", json={"utility_called": True}).json()
    assert job["options"][0]["hours"] == 16


def test_the_early_price_waits_for_the_wires_and_cannot_be_agreed_to(phone):
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert job["options"] == []
    job = tap(phone, job, {"wires": "None"})
    # 8 hours, plus 2 under it and 2 for the drag: what he didn't answer counts as "Not sure".
    assert job["question"] and job["options"][0]["hours"] == 12
    assert agree(phone, job, 3000).status_code == 409


def test_failed_ai_keeps_the_words_and_he_can_go_on(phone, monkeypatch):
    working_ai = understand.ask_model

    def broken_ai(*_):
        raise AIFailed("The AI is not answering right now.")

    monkeypatch.setattr(understand, "ask_model", broken_ai)
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert job["problem"] and job["has_unread"] and job["question"]["id"] == "job"
    job = tap(phone, job, {"job": "Removal", "under": "Nothing"})

    monkeypatch.setattr(understand, "ask_model", working_ai)
    job = phone.post(f"/api/jobs/{job['id']}/read").json()
    assert job["tree"] == "red oak" and not job["has_unread"]
    assert job["answers"]["under"] == "Nothing"  # what he tapped is not replaced


def test_an_unreadable_ai_reply_keeps_the_words(phone, monkeypatch):
    def unreadable_reply(**_):
        raise ValueError("not JSON")

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(understand.openai_client().responses, "parse", unreadable_reply)
    job = phone.post("/api/jobs", data={"text": OAK}).json()
    assert "saved" in job["problem"] and job["has_unread"]


def test_a_recording_without_a_key_is_kept(phone):
    job = phone.post("/api/jobs", files={"audio": ("recording.webm", b"sound")}).json()
    assert "saved" in job["problem"] and job["has_unread"]


def test_a_recording_of_only_noise_makes_no_job(phone, monkeypatch):
    monkeypatch.setattr(server, "transcribe", lambda *_: "")
    wind = {"audio": ("recording.webm", b"wind")}
    answer = phone.post("/api/jobs", files=wind)
    assert answer.status_code == 422 and "didn't hear any words" in answer.json()["detail"]
    assert len(phone.get("/api/jobs").json()) == 3  # only the samples

    job = phone.post("/api/jobs", data={"text": OAK}).json()
    after_noise = phone.post(f"/api/jobs/{job['id']}/words", files=wind).json()
    assert (after_noise["answers"], after_noise["said"]) == (job["answers"], [OAK])


def test_answers_the_ai_made_up_are_dropped(monkeypatch):
    made_up = [
        {"question": "wires", "answer": "None", "his_words": "no wires at all"},  # he never said it
        {"question": "size", "answer": "70 feet", "his_words": "seventy feet"},  # not on the list
        {"question": "job", "answer": "Removal", "his_words": "Take down"},
    ]
    reading = Reading.model_validate({"tree": "white oak", "answers": made_up, "remarks": ["a beehive"]})
    monkeypatch.setattr(understand, "ask_model", lambda *_: reading)
    result = understand.understand("Take down an oak, seventy feet.", None, [])
    assert result == ("", {"job": "Removal"}, {"job": "Take down"}, {}, [])


def test_bad_input_is_refused(phone):
    assert phone.post("/api/jobs", data={"text": "  "}).status_code == 422
    assert phone.post("/api/jobs", data={"text": "a" * 2001}).status_code == 422
    assert (
        phone.put("/api/rates", json={"crew_hour": 0, "crane": 1, "stump": 1, "haul": 1}).status_code == 422
    )
    assert len(phone.get("/api/jobs").json()) == 3  # only the samples, no empty jobs


def test_his_own_rate_sets_the_price(phone):
    phone.put("/api/rates", json={"crew_hour": 350, "crane": 1500, "stump": 260, "haul": 200})
    assert "$5,100" in quoted_oak(phone)["quote"]


def test_sample_jobs_never_change_his_price(phone):
    phone.put("/api/rates", json={"crew_hour": 350, "crane": 1500, "stump": 260, "haul": 200})
    job = tap(phone, quoted_oak(phone), {"size": "30 to 60 ft"})  # the same type and height as the samples
    assert (job["options"][0]["hours"], job["options"][0]["crew_rate"]) == (11, 350)


def test_another_phone_cannot_open_the_job(phone):
    job = quoted_oak(phone)
    phone.cookies.clear()
    assert phone.get(f"/api/jobs/{job['id']}").status_code == 404
