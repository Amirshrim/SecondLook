"""Records every line in lines.json with OpenAI's voice, then listens back to check the words.
Run: uv run --with openai==3.77.0 --env-file <your .env> make_voice.py [how many lines, to try it first]"""
import json, pathlib, re, sys
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from openai import OpenAI

HERE = pathlib.Path(__file__).parent
client = OpenAI(max_retries=4)
STYLE = {
    "he": "Speak natural, everyday Israeli Hebrew with a native Israeli accent. Warm, friendly and calm, like a helpful person on a video call. Natural pace, not a radio announcer.",
    "en": "Warm, friendly and calm, like a helpful person on a video call. Natural pace, not a radio announcer.",
}
plain = lambda t: re.sub(r"[^\w ]", "", t.lower()).strip()


def record(job):
    line, lang = job
    file = HERE / "voice" / lang / f"{line['id']}.mp3"
    file.parent.mkdir(parents=True, exist_ok=True)
    if not file.exists():
        sound = client.audio.speech.create(model="gpt-4o-mini-tts", voice="marin", input=line[lang], instructions=STYLE[lang], response_format="mp3")
        file.write_bytes(sound.content)
    with file.open("rb") as f:
        heard = client.audio.transcriptions.create(model="gpt-4o-mini-transcribe", file=f, language=lang).text
    return {"id": line["id"], "lang": lang, "same": round(SequenceMatcher(None, plain(line[lang]), plain(heard)).ratio(), 2), "wanted": line[lang], "heard": heard, "bytes": file.stat().st_size}


lines = json.loads((HERE / "lines.json").read_text())
if len(sys.argv) > 1:
    lines = lines[: int(sys.argv[1])]
with ThreadPoolExecutor(6) as pool:
    rows = list(pool.map(record, [(l, lang) for l in lines for lang in ("he", "en")]))
(HERE / "heard.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(len(rows), "clips,", sum(r["bytes"] for r in rows) // 1024, "KB")
for r in sorted(rows, key=lambda r: r["same"]):
    if r["same"] < 0.9:
        print(r["same"], r["lang"], r["id"], "| wanted:", r["wanted"], "| heard:", r["heard"])
