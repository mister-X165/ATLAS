"""Run only with explicit consent. Never stores recordings or prints their contents."""

import asyncio
import sys


async def audio():
    import numpy as np
    import sounddevice as sd

    from interfaces.wake import listen

    for i in range(2):
        with sd.InputStream(samplerate=16000, channels=1, dtype="float32") as mic:
            samples, overflow = mic.read(12000)
            print(
                "mic",
                i,
                len(samples),
                "signal",
                bool(np.any(samples)),
                "overflow",
                overflow,
                flush=True,
            )
        del samples
    event = asyncio.Event()

    async def send(data):
        if data.get("wakeState"):
            event.set()

    task = asyncio.create_task(listen(send))
    try:
        await asyncio.wait_for(event.wait(), 4)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    print("wake input released", flush=True)


async def video():
    import multiprocessing as mp

    from interfaces.web_api import camera

    for mode in ("ar_hud", "gestures"):
        event = asyncio.Event()

        async def send(data):
            if "frame" in data:
                assert len(data["frame"]) > 500
                event.set()
            if "error" in data:
                raise RuntimeError(data["error"])

        task = asyncio.create_task(camera(mode, send))
        waiter = asyncio.create_task(event.wait())
        try:
            await asyncio.wait(
                [task, waiter], timeout=35, return_when=asyncio.FIRST_COMPLETED
            )
            if task.done():
                task.result()
            assert event.is_set()
        finally:
            waiter.cancel()
            task.cancel()
            await asyncio.gather(waiter, task, return_exceptions=True)
        print(
            mode,
            "frame",
            event.is_set(),
            "workers left",
            len(mp.active_children()),
            flush=True,
        )
        assert not mp.active_children()


if __name__ == "__main__":
    asyncio.run(audio() if sys.argv[1] == "audio" else video())
