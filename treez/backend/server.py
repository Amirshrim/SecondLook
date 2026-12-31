"""The backend: login with an invitation code, then one filming call at a time.

Run: uv run --env-file .env backend/server.py
It prints a code for each kind of customer and one for the owner. They are new on every start, so an old one is useless.
"""

import asyncio
import pathlib
import secrets
import time

import uvicorn
from call import Call
from checklist import SUBJECTS
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel
from scans import Scans

PORT = 8100
LOGIN_SECONDS = 30 * 60
MAX_WRONG_CODES = 10  # then nobody can log in until a restart
MAX_CALLS = 6  # with 3 minutes at most for each, a whole run costs about a dollar at most
MAX_PICTURE = 200_000  # letters
OWNER = "owner"
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # without letters that look alike


class Login(BaseModel):
    code: str


class Change(BaseModel):
    answers: dict[str, str] = {}
    utility_called: bool = False


class Approval(BaseModel):
    price: int


class State:
    """Everything the backend remembers. It is gone when it stops."""

    def __init__(self):
        self.codes = {"".join(secrets.choice(LETTERS) for _ in range(6)): subject for subject in [*SUBJECTS, OWNER]}
        self.logins = {}  # login token -> (subject, when it expires)
        self.wrong_codes = 0
        self.calls = 0
        self.busy = False
        self.scans = Scans()


state = State()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def public(subject):
    """What the phone needs for drawing the checklist."""
    if subject == OWNER:
        return {"subject": OWNER}
    items = [
        {key: item[key] for key in ("id", "name", "icon", "points")} | {"spoken": item.get("spoken", False)} for item in SUBJECTS[subject]["items"]
    ]
    return {"subject": subject, "items": items}


def logged_in(cookies):
    subject, expires = state.logins.get(cookies.get("login"), (None, 0))
    return subject if time.time() < expires else None


@app.post("/login")
def login(body: Login, request: Request, response: Response):
    if state.wrong_codes >= MAX_WRONG_CODES:
        raise HTTPException(429, "Too many wrong codes. Ask for a new invitation.")
    subject = state.codes.get(body.code.strip().upper())
    if subject is None:
        state.wrong_codes += 1
        raise HTTPException(401, "That code didn't match.")
    token = secrets.token_urlsafe(32)
    state.logins[token] = (subject, time.time() + LOGIN_SECONDS)
    local = request.url.hostname in ("localhost", "127.0.0.1")
    response.set_cookie("login", token, max_age=LOGIN_SECONDS, httponly=True, samesite="strict", secure=not local)
    return public(subject)


@app.get("/me")
def me(request: Request):
    """Lets the page continue after a reload without typing the code again."""
    subject = logged_in(request.cookies)
    if subject is None:
        raise HTTPException(401, "Not logged in.")
    return public(subject)


def only_owner(request, number=None):
    if logged_in(request.cookies) != OWNER:
        raise HTTPException(401, "Only the owner can see this.")
    if number is not None and number not in state.scans.all:
        raise HTTPException(404, "This scan is gone.")


@app.get("/scans")
def scans(request: Request):
    only_owner(request)
    return [state.scans.view(number) for number in reversed(state.scans.all)]


@app.post("/scans/{number}")
def change_scan(number: int, body: Change, request: Request):
    only_owner(request, number)
    state.scans.change(number, body.answers, body.utility_called)
    return state.scans.view(number)


@app.post("/scans/{number}/approve")
def approve_scan(number: int, body: Approval, request: Request):
    only_owner(request, number)
    if not state.scans.approve(number, body.price):
        raise HTTPException(409, "Some things are still open.")
    return state.scans.view(number)


@app.websocket("/call")
async def call(phone: WebSocket):
    await phone.accept()
    subject = logged_in(phone.cookies)
    same_site = phone.headers.get("origin", "").split("//")[-1] == phone.headers.get("host")
    problem = (
        "Please enter your code again."
        if subject not in SUBJECTS or not same_site
        else "Someone else is filming right now."
        if state.busy
        else "This demo has used all its calls."
        if state.calls >= MAX_CALLS
        else None
    )
    if problem:
        await phone.send_json({"problem": problem})
        await phone.close()
        return
    state.busy = True
    state.calls += 1
    talk = None
    try:
        start = await phone.receive_json()
        talk = Call(subject, start.get("language"), phone.send_json)
        running = asyncio.create_task(talk.run(start["offer"]))
        listening = asyncio.create_task(listen(phone, talk))
        await asyncio.wait([running, listening], return_when=asyncio.FIRST_COMPLETED)
        if not running.done() and hasattr(talk, "model"):
            await talk.close()
            await asyncio.wait([running], timeout=10)
        running.cancel()
        listening.cancel()
        await asyncio.gather(running, listening, return_exceptions=True)
        if not running.cancelled() and running.exception():
            raise running.exception()
        await phone.send_json({"ended": True})
    except (WebSocketDisconnect, RuntimeError):
        print("The phone disconnected", flush=True)
    except OpenAIError as error:
        print("OpenAI refused the call:", error, flush=True)
        await phone.send_json({"problem": "The live model isn't available right now."})
    finally:
        state.busy = False
        if talk and talk.list.found:
            state.scans.add(talk.list)


async def listen(phone, talk):
    """The phone only sends pictures. Anything else means it is done, and so does a lost connection."""
    while True:
        picture = (await phone.receive_json()).get("picture", "")
        if not picture.startswith("data:image/jpeg;base64,") or len(picture) > MAX_PICTURE:
            return
        talk.picture = picture


if __name__ == "__main__":
    for code, subject in state.codes.items():
        print(f"Code for the {subject}: {code}", flush=True)
    app.mount("/", StaticFiles(directory=pathlib.Path(__file__).parent.parent / "page", html=True))
    uvicorn.run(app, host="127.0.0.1", port=PORT, proxy_headers=True)
