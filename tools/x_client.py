import os

import httpx

from core.guard import wrap

TOOL = dict(name="x", risk="execute_cmd", keys="твит хэштег", help="поиск по теме в X")


async def run(args):
    async with httpx.AsyncClient() as client:
        res = await client.get(
            "https://api.x.com/2/tweets/search/recent",
            headers={"Authorization": "Bearer " + os.environ["X_BEARER"]},
            params={"query": args},
        )
        res.raise_for_status()
        return wrap("\n".join(t["text"] for t in res.json().get("data", []))[:6000])
