import io
import re
import textwrap
import threading
import wave
from functools import lru_cache

lock = threading.Lock()


@lru_cache
def stt():
    from faster_whisper import WhisperModel

    return WhisperModel("weights", device="cpu", compute_type="int8", cpu_threads=4)


def decode(data):
    with lock:
        parts, _ = stt().transcribe(
            io.BytesIO(data), language="ru", vad_filter=True, beam_size=1
        )
        return "".join(p.text for p in parts).strip()


@lru_cache
def tts():
    from piper import PiperVoice

    return PiperVoice.load("weights/irina.onnx")


def phrases(text):
    text = re.sub(r"https?://[^\s<>]+|www\.[^\s<>]+", "", text, flags=re.I)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text[:8000]):
        yield from textwrap.wrap(sentence, width=160)


def speak(text):
    with lock:
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            tts().synthesize_wav(text[:700], wav)
        return output.getvalue()
