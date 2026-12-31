"""One filming call: connects the phone to OpenAI's live model and fills the checklist while they talk.

Picture and sound go straight between the phone and OpenAI. Everything else goes through here:
the phone never sees the key, and it can't send the model any command.
"""

import asyncio
import json
import time

from checklist import Checklist
from openai import AsyncOpenAI
from prompts import CLOSING, GREETING, LANGUAGES, SAFE_LINE, SAVE, UNSAFE, save_tool, talk

LIVE_MODEL = "gpt-live-1.2"  # sees video and speaks
SAVE_MODEL = "gpt-6-luna"  # turns what was said into checklist entries
MAX_SECONDS = 180
QUIET_SECONDS = 9  # after this much silence, ask for the next item


class Call:
    def __init__(self, subject, language, to_phone):
        self.list = Checklist(subject)
        self.language = language if language in LANGUAGES else "en"
        self.to_phone = to_phone  # sends one message to the phone
        self.caption = ""
        self.last_voice = time.monotonic()
        self.waiting_results = False
        self.closing = False

    async def run(self, offer):
        """Runs until the call is closed. `offer` is the phone's WebRTC offer."""
        client = AsyncOpenAI()  # the key comes from OPENAI_API_KEY
        nothing = {"data_channel": {"allowed_client_events": [], "allowed_server_events": []}}
        session = {
            "model": LIVE_MODEL,
            "instructions": talk(self.list.subject, self.language),
            "client": nothing,
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": SAVE_MODEL,
                    "instructions": SAVE.format(language={"he": "Hebrew", "en": "English"}[self.language]),
                    "tools": [save_tool(list(self.list.items))],
                },
            },
        }
        call = await client.live.create(session=session, transport={"type": "webrtc", "sdp": offer})
        await self.to_phone({"answer": call.transport.sdp})
        async with client.live.sideband.connect(session_id=call.session.id) as self.model:
            timer = asyncio.create_task(self.keep_going())
            try:
                async for event in self.model:
                    await self.handle(event)
                    if event.type == "session.closed":
                        print(f"Call ended: {event.reason}, {event.usage.seconds:.0f} seconds", flush=True)
                        break
            finally:
                timer.cancel()

    async def close(self):
        await self.model.send({"type": "session.close"})

    async def speak(self, text):
        """The live model says this in its own words."""
        self.last_voice = time.monotonic()
        await self.model.send({"type": "session.commentary.append", "content": text, "delegation_id": None})

    async def keep_going(self):
        """Greets, breaks long silences by asking for the next item, and ends the call when its time is over."""
        started = time.monotonic()
        await asyncio.sleep(1)
        await self.ask_next(GREETING[self.language] + " ")
        while time.monotonic() - started < MAX_SECONDS:
            await asyncio.sleep(0.5)
            quiet = time.monotonic() - self.last_voice
            if self.closing and quiet > 3:
                break  # everything is collected and the goodbye was said
            if quiet > QUIET_SECONDS:
                await self.ask_next()
        await self.close()

    async def ask_next(self, opening=""):
        item = self.list.next()
        if item is None:
            self.closing = True
            await self.speak(CLOSING[self.language])
            return
        self.list.asked[item["id"]] += 1
        await self.to_phone({"next": item["id"]})
        await self.speak(opening + item["ask"][self.language])

    async def handle(self, event):
        if event.type == "session.output_transcript.delta":
            await self.show_caption(event.delta)
        elif event.type == "session.input_transcript.delta":
            self.last_voice = time.monotonic()
            self.caption = ""
        elif event.type == "response.event":
            await self.handle_saving(event.event)
        elif event.type == "error":
            print("OpenAI:", event.error.message, flush=True)

    async def show_caption(self, words):
        if time.monotonic() - self.last_voice > 1.5:
            self.caption = ""  # a pause: this is a new sentence
        self.last_voice = time.monotonic()
        self.caption += words
        await self.to_phone({"caption": self.caption.strip()})
        if UNSAFE.search(self.caption):
            print("Unsafe instruction corrected:", self.caption, flush=True)
            self.caption = ""
            await self.speak(SAFE_LINE[self.language])

    async def handle_saving(self, event):
        """The saving model asks us to save an item; we save it and answer with what is still missing."""
        if event["type"] == "response.output_item.done" and event["item"]["type"] == "function_call":
            answer = json.loads(event["item"]["arguments"])
            if self.list.save(**answer):
                print("Saved:", json.dumps(answer, ensure_ascii=False), flush=True)
                await self.to_phone({"found": {"id": answer["item"], **self.list.found[answer["item"]]}, "score": self.list.score()})
            following = self.list.next()
            if following:
                await self.to_phone({"next": following["id"]})
            say = following["ask"][self.language] if following else CLOSING[self.language]
            self.closing = following is None
            output = {"type": "function_call_output", "call_id": event["item"]["call_id"], "output": json.dumps({"next": say}, ensure_ascii=False)}
            await self.model.send({"type": "response.item.create", "item": output})
            self.waiting_results = True
        elif event["type"] == "response.completed" and self.waiting_results:
            self.waiting_results = False
            await self.model.send({"type": "response.create"})
