import asyncio
import os

import httpx

from core.models import IncomingEvent
from core.orchestrator import handle
from interfaces.voice import decode
from tools.telegram_bot import api


async def poll():
    owner = int(os.environ["TELEGRAM_OWNER"])
    offset = 0
    while True:
        try:
            for item in await api(
                "getUpdates",
                offset=offset,
                timeout=15,
                allowed_updates=["message", "callback_query"],
            ):
                offset = item["update_id"] + 1
                callback = item.get("callback_query")
                msg = callback["message"] if callback else item.get("message", {})
                if (
                    msg.get("chat", {}).get("id") != owner
                    or (callback or msg).get("from", {}).get("id") != owner
                ):
                    continue
                if callback:
                    await api("answerCallbackQuery", callback_query_id=callback["id"])
                    text = callback["data"]
                elif "voice" in msg:
                    if msg["voice"]["duration"] > 60:
                        continue
                    info = await api("getFile", file_id=msg["voice"]["file_id"])
                    async with httpx.AsyncClient() as client:
                        data = await client.get(
                            "https://api.telegram.org/file/bot"
                            + os.environ["TELEGRAM_TOKEN"]
                            + "/"
                            + info["file_path"]
                        )
                        text = await asyncio.to_thread(decode, data.content)
                else:
                    text = msg.get("text", "")
                if not text:
                    continue
                response = await handle(IncomingEvent(source="telegram", text=text))
                params = {}
                if response.confirmation:
                    params["reply_markup"] = {
                        "inline_keyboard": [
                            [
                                dict(
                                    text=label,
                                    callback_data=cmd + response.confirmation,
                                )
                                for label, cmd in [
                                    ("Подтвердить", "/yes "),
                                    ("Отклонить", "/no "),
                                ]
                            ]
                        ]
                    }
                await api(
                    "sendMessage", chat_id=owner, text=response.text[:4000], **params
                )
        except Exception:
            await asyncio.sleep(5)
