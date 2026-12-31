"""The live demo: serves the page and passes each camera picture to OpenAI's live model.

Run: uv run --env-file <your .env> server.py        then open http://localhost:8100
Try: uv run --env-file <your .env> server.py some-photo.jpg   (one picture, prints the answer)
The key stays here. The page never sees it.
"""

import asyncio
import base64
import json
import pathlib
import sys
import time

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from openai import AsyncOpenAI

HERE = pathlib.Path(__file__).parent
MODEL = "gpt-realtime-2.1-mini"
PORT = 8100
ORIGINS = [f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"]  # no other website may use this connection
HINTS = ["up", "down", "left", "right", "closer", "wider", "hold", "dark", "lost", "none"]


def report(ids):
    """The form the model must fill. It can only name items that are still missing."""
    text = {"type": "string"}
    found = {
        "type": "object",
        "properties": {
            "id": {"type": "string", "enum": ids},
            "state": {"type": "string", "enum": ["ok", "half"]},
            "label": text,
            "note": text,
        },
        "required": ["id", "state", "label", "note"],
    }
    return {
        "type": "function",
        "name": "report",
        "description": "Report what the newest picture shows.",
        "parameters": {
            "type": "object",
            "properties": {"found": {"type": "array", "items": found}, "hint": {"type": "string", "enum": HINTS}},
            "required": ["found", "hint"],
        },
    }


async def look(connection, prompt, ids, picture):
    """Shows the model one picture and returns its report. Old pictures are removed, so the cost doesn't grow."""
    content = [{"type": "input_text", "text": prompt}, {"type": "input_image", "image_url": picture}]
    await connection.conversation.item.create(item={"type": "message", "role": "user", "content": content})
    await connection.response.create(response={"output_modalities": ["text"], "tools": [report(ids)], "tool_choice": "required"})
    items = []
    async for event in connection:
        if event.type == "error":
            raise RuntimeError(event.error.message)
        if event.type == "conversation.item.added":
            items.append(event.item.id)
        if event.type == "response.done":
            break
    for item in items:
        await connection.conversation.item.delete(item_id=item)
    if event.response.status != "completed":
        raise RuntimeError(f"the answer is {event.response.status}")
    calls = [item for item in event.response.output if item.type == "function_call"]
    if not calls:
        raise RuntimeError("the model did not report")
    return json.loads(calls[0].arguments)


app = FastAPI()


@app.websocket("/live")
async def live(page: WebSocket):
    if page.headers.get("origin") not in ORIGINS:
        await page.close()
        return
    await page.accept()
    try:
        async with AsyncOpenAI().realtime.connect(model=MODEL) as connection:
            while True:
                ask = await page.receive_json()
                began = time.monotonic()
                answer = await look(connection, ask["prompt"], ask["ids"], ask["picture"])
                print(f"{time.monotonic() - began:.1f}s", json.dumps(answer, ensure_ascii=False), flush=True)
                await page.send_json(answer)
    except WebSocketDisconnect:
        pass
    except Exception as error:  # noqa: BLE001 - the page reconnects by itself; the reason is shown here
        print("Stopped:", type(error).__name__, error, flush=True)
        await page.close()


async def try_one(photo):
    picture = "data:image/jpeg;base64," + base64.b64encode(pathlib.Path(photo).read_bytes()).decode()
    prompt = "Report items this picture clearly shows. Items: size (a whole plant or tree); trunk (its stem or trunk)."
    async with AsyncOpenAI().realtime.connect(model=MODEL) as connection:
        for _ in range(2):  # twice, to check that removing the old picture works
            began = time.monotonic()
            print(await look(connection, prompt, ["size", "trunk"], picture), f"{time.monotonic() - began:.1f}s")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        asyncio.run(try_one(sys.argv[1]))
    else:
        voice = HERE.parent / "voice-test" / "voice"
        voice.mkdir(parents=True, exist_ok=True)
        app.mount("/voice", StaticFiles(directory=voice))
        app.mount("/", StaticFiles(directory=HERE / "page", html=True))
        uvicorn.run(app, host="127.0.0.1", port=PORT)
