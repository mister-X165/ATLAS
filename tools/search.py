from core.guard import wrap
from core.public_search import CATEGORIES, search

TOOL = {
    "name": "search",
    "risk": "execute_cmd",
    "keys": "найди поиск новости форум соцсети публикации",
    "help": "запрос или web/news/forums/social/research | запрос",
}


async def run(args):
    scope, sep, term = args.partition("|")
    category = (
        scope.strip().casefold()
        if sep and scope.strip().casefold() in CATEGORIES
        else "all"
    )
    data = await search(
        term if sep and scope.strip().casefold() in CATEGORIES else args, category
    )
    rows = [
        f"{item['title']} · {item['publisher']} · {item['provider']}"
        + (f" · {item['date']}" if item["date"] else "")
        + f"\n{item['url']}"
        + (f"\n{item['snippet']}" if item["snippet"] else "")
        for item in data["items"][:18]
    ]
    labels = {
        "needs_key": "нужен ключ",
        "quota": "лимит запросов",
        "access": "нет доступа",
        "unavailable": "недоступен",
    }
    statuses = ", ".join(
        f"{name}: {row['count'] if row['ok'] else labels.get(row['state'], 'недоступен')}"
        for name, row in data["sources"].items()
    )
    return wrap(
        ("\n\n".join(rows) or "Совпадений нет")[:12500] + "\n\nИсточники: " + statuses
    )
