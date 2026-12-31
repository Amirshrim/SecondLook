"""Asks each model about every photo, then about a filmed walk, and saves what it answered.

uv run --env-file .env run.py                 the 30 photos
uv run --env-file .env run.py 3               the first 3 photos only, to try it
uv run --env-file .env run.py my-video.mov    a video, one picture a second
"""

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from check import BadAnswer, check
from models import Live, Still

HERE = Path(__file__).parent
TIMEOUT = 20


async def ask(model, name, jpeg):
    """One picture, one saved row. A failure is saved too, so it counts against the model."""
    try:
        raw, seconds, tokens = await asyncio.wait_for(model.ask(jpeg), TIMEOUT)
    except Exception as error:  # noqa: BLE001 - any failure of the service is a result here
        return {"picture": name, "error": f"{type(error).__name__}: {error}"[:200]}
    row = {"picture": name, "raw": raw, "seconds": round(seconds, 2), "tokens": tokens}
    try:
        row["answer"] = check(raw)
    except BadAnswer as error:
        row["refused"] = str(error)
    return row


async def photos(kind, limit):
    """Every photo gets a fresh connection, so one photo cannot influence the next."""
    rows = []
    for case in json.loads((HERE / "cases.json").read_text())[:limit]:
        async with kind() as model:
            rows.append(await ask(model, case["photo"], (HERE / "photos" / case["photo"]).read_bytes()))
    return rows


async def film(kind, pictures):
    """All pictures on one connection, the way the app would send them."""
    async with kind() as model:
        return [await ask(model, picture.name, picture.read_bytes()) for picture in pictures]


def pictures_from(video, folder):
    """Cuts a video into one picture a second, 768 pixels on the long side."""
    size = "scale=768:768:force_original_aspect_ratio=decrease"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", video, "-vf", f"fps=1,{size}", f"{folder}/%03d.jpg"], check=True)
    return sorted(Path(folder).glob("*.jpg"))


def save(name, rows):
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{name}.json").write_text(json.dumps(rows, indent=1))
    print(name, len(rows), "pictures,", sum("answer" in row for row in rows), "usable answers")


async def main():
    for kind in (Still, Live):
        argument = sys.argv[1] if len(sys.argv) > 1 else ""
        if not argument or argument.isdigit():
            save(f"photos-{kind.name}", await photos(kind, int(argument or 0) or None))
        else:
            source = Path(argument)
            with tempfile.TemporaryDirectory() as folder:
                pictures = sorted(source.glob("*.jpg")) if source.is_dir() else pictures_from(source, folder)
                save(f"{source.stem}-{kind.name}", await film(kind, pictures))


if __name__ == "__main__":
    asyncio.run(main())
