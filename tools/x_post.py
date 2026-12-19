import os

import httpx

TOOL = dict(
    name="publish", risk="external_send", keys="опубликуй", help="текст поста в X"
)


async def run(args):
    if not args.strip():
        raise ValueError("Пустой пост")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://api.x.com/2/tweets",
            headers={"Authorization": "Bearer " + os.environ["X_USER_TOKEN"]},
            json={"text": args},
        )
        response.raise_for_status()
        return "Опубликовано · " + response.json()["data"]["id"]
