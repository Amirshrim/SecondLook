"""Makes answer.wav, the pretend customer: 45 seconds of silence, then the two answers a camera can't show.

Run: uv run --env-file .env tests/live/make_answer.py
"""

import io
import pathlib
import wave

from openai import OpenAI

sound = OpenAI().audio.speech.create(
    model="gpt-4o-mini-tts", voice="cedar", input="השקיתי אותו לפני יומיים. ואין צורך להזיז אותו, הוא נשאר כאן.", response_format="wav"
)
with wave.open(io.BytesIO(sound.content)) as speech, wave.open(str(pathlib.Path(__file__).parent / "answer.wav"), "wb") as out:
    out.setnchannels(speech.getnchannels())
    out.setsampwidth(speech.getsampwidth())
    out.setframerate(speech.getframerate())
    out.writeframes(bytes(45 * speech.getframerate() * speech.getnchannels() * speech.getsampwidth()))
    out.writeframes(speech.readframes(2**31 - 1 if speech.getnframes() > 10**8 else speech.getnframes()))
