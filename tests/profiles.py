import asyncio
import json
import os

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus


async def test():
    host = "127.0.0.1:" + os.environ["ATLAS_PORT"]
    url = "ws://" + host + "/ws"
    try:
        async with connect(url, origin="https://example.org"):
            raise AssertionError("origin")
    except InvalidStatus:
        pass
    async with connect(url, origin="http://" + host) as ws:

        async def request(key="text", mode="fast", **obj):
            await ws.send(json.dumps(dict(role="atlas", mode=mode, **obj)))
            while True:
                data = json.loads(await asyncio.wait_for(ws.recv(), 100))
                if "error" in data:
                    raise AssertionError(data)
                if key in data:
                    return data

        assert (
            "Private"
            in (await request(mode="private", text="/web https://example.org"))["text"]
        )
        await request(text="/remember временный факт")
        token = (await request(text="/forget 1"))["confirmation"]
        assert token
        assert (await request("stop", stop=True))["stop"]
        assert "устарел" in (await request(text="/yes " + token))["text"]
        await request("resumed", resume=True)
        answer = (await request(mode="smart", text="Сколько будет 2+3? Напиши число."))[
            "text"
        ]
        assert "недоступно" in answer and "5" in answer, answer
        await ws.send(
            json.dumps({"speak": "Проверка связи. Второе предложение.", "sequence": 7})
        )
        chunks = 0
        while chunks < 2:
            packet = json.loads(await asyncio.wait_for(ws.recv(), 45))
            if "sound" in packet:
                assert packet["sequence"] == 7 and packet["sound"].startswith("UklG")
                chunks += 1
        print("voice streaming OK")
        if os.environ.get("ATLAS_NETWORK_TEST"):
            opened = await request(text="/reader https://example.org")
            assert "Свайпы" in opened["text"], opened
            await request("stop", stop=True)
            await request("resumed", resume=True)
        print("origin, private, confirm, stop, resume, smart fallback OK")


asyncio.run(test())
