from core.feeds import snapshot
from core.guard import wrap

TOOL=dict(name="news",risk="execute_cmd",keys="новости новостей сводка землетрясен",help="слово для фильтра или пустая строка")
async def run(args):
    feeds=await snapshot()
    rows=[]
    for feed in feeds:
        selected=[x for x in feed["items"] if args.casefold() in x["title"].casefold()]
        for item in selected[:5]:
            label=feed["source"]+(" · архив" if feed["stale"] else "")
            rows.append(f"{label} — {item['title']}\n{item['url']}")
    return wrap("\n\n".join(rows)) if rows else "Нет совпадений или источники недоступны"
