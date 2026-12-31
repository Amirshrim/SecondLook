"""The backend: login with an invitation code, then one filming call at a time.

Run: uv run --env-file .env backend/server.py
It prints two invitation codes. They are new on every start, so an old link is useless.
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

PORT = 8100
LOGIN_SECONDS = 30 * 60
MAX_WRONG_CODES = 10  # then nobody can log in until a restart
MAX_CALLS = 6  # with 3 minutes at most for each, a whole run costs about a dollar at most
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # without letters that look alike


class Login(BaseModel):
    code: str


class State:
    """Everything the backend remembers. It is gone when it stops."""

    def __init__(self):
        self.codes = {"".join(secrets.choice(LETTERS) for _ in range(6)): subject for subject in SUBJECTS}
        self.logins = {}  # login token -> (subject, when it expires)
        self.wrong_codes = 0
        self.calls = 0
        self.busy = False


state = State()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def public(subject):
    """What the phone needs for drawing the checklist."""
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


@app.websocket("/call")
async def call(phone: WebSocket):
    await phone.accept()
    subject = logged_in(phone.cookies)
    same_site = phone.headers.get("origin", "").split("//")[-1] == phone.headers.get("host")
    problem = (
        "Please enter your code again."
        if subject is None or not same_site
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
    try:
        start = await phone.receive_json()
        talk = Call(subject, start.get("language"), phone.send_json)
        running = asyncio.create_task(talk.run(start["offer"]))
        leaving = asyncio.create_task(phone.receive_text())  # the phone says it is done, or its connection drops
        await asyncio.wait([running, leaving], return_when=asyncio.FIRST_COMPLETED)
        if not running.done() and hasattr(talk, "model"):
            await talk.close()
            await asyncio.wait([running], timeout=10)
        running.cancel()
        leaving.cancel()
        await asyncio.gather(running, leaving, return_exceptions=True)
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


if __name__ == "__main__":
    for code, subject in state.codes.items():
        print(f"Invitation code for the {subject}: {code}", flush=True)
    app.mount("/", StaticFiles(directory=pathlib.Path(__file__).parent.parent / "page", html=True))
    uvicorn.run(app, host="127.0.0.1", port=PORT, proxy_headers=True)
