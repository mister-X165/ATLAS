from urllib.parse import quote

import httpx

TOOL = dict(
    name="photos",
    risk="execute_cmd",
    keys="фото фотографи изображения новост",
    help="тема для поиска Wikimedia Commons",
)


async def find(args):
    if not args.strip():
        raise ValueError(TOOL["help"])
    async with httpx.AsyncClient(
        timeout=20, headers={"User-Agent": "curl/8.0"}
    ) as client:
        r = await client.get(
            "https://api.wikimedia.org/core/v1/commons/search/page",
            params={"q": args + " filetype:bitmap", "limit": 20},
        )
        r.raise_for_status()
        return [
            {
                "title": p["title"],
                "url": "https://commons.wikimedia.org/wiki/"
                + quote(p["key"], safe=":"),
                "thumbnail": (p.get("thumbnail") or {}).get("url", ""),
            }
            for p in r.json().get("pages", [])
            if p["key"].startswith("File:")
        ]


async def run(args):
    rows = await find(args)
    return (
        "\n".join(x["title"] + " — " + x["url"] for x in rows)
        or "Изображения не найдены."
    )
