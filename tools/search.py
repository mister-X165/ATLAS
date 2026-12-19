import xml.etree.ElementTree as ET

import httpx

from core.guard import wrap

TOOL = dict(
    name="search", risk="execute_cmd", keys="найди поиск", help="поисковый запрос"
)


async def run(args):
    if not args.strip():
        raise ValueError(TOOL["help"])
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://www.bing.com/search", params={"format": "rss", "q": args}
        )
        response.raise_for_status()
        if len(response.content) > 2_000_000 or b"<!ENTITY" in response.content:
            raise ValueError("Недопустимый ответ поиска")
        items = ET.fromstring(response.content).findall("./channel/item")
        results = []
        for item in items[:6]:
            results.append(
                "\n".join(
                    item.findtext(key, "") for key in ("title", "link", "description")
                )
            )
        return wrap("\n\n".join(results)[:9000] or "Ничего не найдено")
