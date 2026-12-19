import httpx

from core.guard import wrap

TOOL = dict(
    name="papers",
    risk="execute_cmd",
    keys="литератур статей статьи apa doi",
    help="тема для поиска пяти публикаций Crossref",
)


def citation(item):
    authors = []
    for a in item.get("author", [])[:20]:
        initials = " ".join(
            part[0].upper() + "." for part in a.get("given", "").split()
        )
        authors.append(
            (a.get("family") or a.get("name", ""))
            + (", " + initials if initials else "")
        )
    date = item.get("published", {}).get("date-parts", [[None]])[0]
    title = (item.get("title") or [""])[0]
    journal = (item.get("container-title") or [""])[0]
    volume = item.get("volume", "")
    if item.get("issue"):
        volume += "(" + item["issue"] + ")"
    publication = ", ".join(v for v in [journal, volume, item.get("page")] if v)
    return f"{', '.join(authors)} ({date[0] or 'n.d.'}). {title.rstrip('.')}. {publication}. https://doi.org/{item['DOI']}"


async def run(args):
    from datetime import date

    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        response = await client.get(
            "https://api.crossref.org/works",
            params={
                "query.title": args,
                "rows": 5,
                "filter": f"type:journal-article,from-pub-date:{date.today().year - 3}-01-01",
            },
        )
        response.raise_for_status()
        return wrap(
            "\n\n".join(
                citation(entry) for entry in response.json()["message"]["items"]
            )
            or "Нет результатов"
        )
