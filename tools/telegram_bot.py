import os

import httpx

TOOL = dict(
    name="telegram",
    risk="external_send",
    keys="телеграм telegram",
    help="текст владельцу",
)


async def api(method, **data):
    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(
            "https://api.telegram.org/bot"
            + os.environ["TELEGRAM_TOKEN"]
            + "/"
            + method,
            json=data,
        )
        res.raise_for_status()
        return res.json()["result"]


async def run(args):
    await api("sendMessage", chat_id=os.environ["TELEGRAM_OWNER"], text=args)
    return "Отправлено"
