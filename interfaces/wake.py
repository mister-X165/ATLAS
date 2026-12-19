import asyncio
import re
import time

from interfaces.voice import lock, stt


def recognize(samples):
    with lock:
        parts, _ = stt().transcribe(
            samples, language="ru", beam_size=1, vad_filter=True
        )
        return "".join(part.text for part in parts).strip()


async def listen(send):
    import numpy as np
    import sounddevice as sd

    loop = asyncio.get_running_loop()
    frames = asyncio.Queue(80)

    def enqueue(samples):
        if not frames.full():
            frames.put_nowait(samples)

    def receive(data, count, timing, status):
        loop.call_soon_threadsafe(enqueue, data[:, 0].copy())

    awake = 0
    chunks = []
    silence = 0
    with sd.InputStream(
        samplerate=16000, channels=1, dtype="float32", blocksize=1600, callback=receive
    ):
        await send(dict(wakeState="Скажите «Атлас»"))
        while True:
            samples = await frames.get()
            now = time.monotonic()
            if awake and now > awake:
                awake = 0
                await send(dict(wakeState="Скажите «Атлас»"))
            if np.mean(samples**2) > 0.00012:
                if not chunks:
                    await send(dict(interrupt=True))
                silence = 0
            elif not chunks:
                continue
            else:
                silence += 1
            chunks.append(samples)
            if silence < 7 and len(chunks) < 180:
                continue
            text = await asyncio.to_thread(recognize, np.concatenate(chunks))
            chunks = []
            match = re.search(r"\b(атлас|atlas)\b[,.! ]*", text, re.I)
            if match:
                text = text[match.end() :]
            if match or awake and text:
                awake = time.monotonic() + 120
                await send(dict(wakeState="Слушаю", spoken=text))
