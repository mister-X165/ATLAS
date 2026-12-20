"""Parallel public image discovery. Source pages retain attribution and licence information."""

import asyncio
import re
import os
import ipaddress
from itertools import zip_longest
from urllib.parse import quote, urlsplit

import httpx

from core import photo_sources

TOOL = dict(
    name="photos",
    risk="execute_cmd",
    keys="фото фотографи изображения новост",
    help="тема поиска изображений по открытым источникам",
)
HEADERS = {"User-Agent": "ATLAS-Research/1.0 (personal image search)"}


def safe(url):
    try:
        parsed = urlsplit(url or "")
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and not (parsed.username or parsed.password)
            and parsed.port in (None, 443)
        ):
            host = parsed.hostname.lower().rstrip(".")
            if "." not in host or host.endswith((".localhost", ".local", ".internal")):
                return ""
            try:
                if not ipaddress.ip_address(host).is_global:
                    return ""
            except ValueError:
                pass
            return url
    except (ValueError, TypeError, AttributeError):
        pass
    return ""


async def commons(client, term):
    response = await client.get(
        "https://api.wikimedia.org/core/v1/commons/search/page",
        params={"q": term + " filetype:bitmap", "limit": 20},
        headers={"User-Agent": "curl/8.0"},
    )
    response.raise_for_status()
    rows = []
    for item in response.json().get("pages", []):
        if not item.get("key", "").startswith("File:"):
            continue
        thumb = safe((item.get("thumbnail") or {}).get("url", ""))
        rows.append(
            dict(
                title=item["title"],
                url="https://commons.wikimedia.org/wiki/"
                + quote(item["key"], safe=":"),
                image=thumb,
                thumbnail=thumb,
                provider="Wikimedia Commons",
                creator="",
                license="Условия на странице файла",
                license_url="",
            )
        )
    return rows


async def openverse(client, term):
    response = await client.get(
        "https://api.openverse.org/v1/images/", params={"q": term, "page_size": 20}
    )
    response.raise_for_status()
    rows = []
    for item in response.json().get("results", []):
        url = safe(item.get("foreign_landing_url"))
        image = safe(item.get("url"))
        if not url:
            continue
        license_name = str(item.get("license") or "").upper()
        rows.append(
            dict(
                title=str(item.get("title") or "Изображение")[:250],
                url=url,
                image=image,
                thumbnail=safe(item.get("thumbnail")),
                provider="Openverse · "
                + str(item.get("provider") or item.get("source") or ""),
                creator=str(item.get("creator") or "")[:150],
                license=(
                    license_name + " " + str(item.get("license_version") or "")
                ).strip(),
                license_url=safe(item.get("license_url")),
            )
        )
    return rows


async def nasa(client, term):
    response = await client.get(
        "https://images-api.nasa.gov/search",
        params={"q": term, "media_type": "image", "page_size": 20},
    )
    response.raise_for_status()
    rows = []
    for item in response.json().get("collection", {}).get("items", []):
        data = (item.get("data") or [{}])[0]
        identifier = str(data.get("nasa_id") or "")
        if not re.fullmatch(r"[\w.-]{1,100}", identifier):
            continue
        previews = [
            safe(link.get("href"))
            for link in item.get("links", [])
            if link.get("render") == "image"
        ]
        thumb = next((v for v in previews if v), "")
        rows.append(
            dict(
                title=str(data.get("title") or identifier)[:250],
                url="https://images.nasa.gov/details/" + quote(identifier),
                image=thumb,
                thumbnail=thumb,
                provider="NASA Image and Video Library",
                creator=str(data.get("secondary_creator") or data.get("center") or "")[
                    :150
                ],
                license="Проверьте условия использования NASA",
                license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",
            )
        )
    return rows


PROVIDERS = {
    "Wikimedia Commons": (commons, None),
    "Openverse": (openverse, None),
    "NASA": (nasa, None),
    "Library of Congress": (photo_sources.library_of_congress, None),
    "Art Institute of Chicago": (photo_sources.chicago, None),
    "The Metropolitan Museum of Art": (photo_sources.met, None),
    "Europeana": (photo_sources.europeana, "EUROPEANA_API_KEY"),
    "Brave Images": (photo_sources.brave, "BRAVE_SEARCH_API_KEY"),
    "Новости и публичные публикации": (None, None),
}


async def fetch_provider(client, provider, term):
    if provider is None:
        from core.public_search import search

        found = await search(term, image_sources_only=True)
        rows = [
            photo_sources.record(
                safe,
                entry["provider"],
                entry["title"],
                entry["url"],
                thumbnail=entry["image"],
            )
            for entry in found["items"]
        ]
        return {"items": [row for row in rows if row], "sources": found["sources"]}
    if provider in (commons, openverse, nasa):
        return await provider(client, term)
    return [item async for item in provider(client, term, safe) if item]


async def find_detailed(args, provider=""):
    term = " ".join(args.split())[:180]
    if not term:
        raise ValueError(TOOL["help"])
    if provider and provider not in PROVIDERS:
        raise ValueError("Неизвестный источник фотографий")
    status, buckets, public_sources = {}, [], {}
    async with httpx.AsyncClient(
        timeout=10, headers=HEADERS, follow_redirects=False
    ) as client:
        selected = {}
        for name, (fn, key) in PROVIDERS.items():
            if key and not os.getenv(key):
                status[name] = {"ok": False, "count": 0, "state": "needs_key"}
            elif provider and provider != name:
                status[name] = {"ok": False, "count": 0, "state": "skipped"}
            else:
                selected[name] = fn
        responses = await asyncio.gather(
            *(
                asyncio.wait_for(
                    fetch_provider(client, fn, term), 15 if fn is None else 12
                )
                for fn in selected.values()
            ),
            return_exceptions=True,
        )
        for name, result in zip(selected, responses):
            if isinstance(result, Exception):
                code = (
                    result.response.status_code
                    if isinstance(result, httpx.HTTPStatusError)
                    else None
                )
                reason = (
                    "quota"
                    if code == 429
                    else "access"
                    if code in (401, 403)
                    else "unavailable"
                )
                status[name] = {"ok": False, "count": 0, "state": reason}
                continue
            if isinstance(result, dict):
                public_sources = result["sources"]
                result = result["items"]
                available = any(entry["ok"] for entry in public_sources.values())
                status[name] = {
                    "ok": available,
                    "count": len(result),
                    "state": "ok" if available else "unavailable",
                }
            else:
                status[name] = {"ok": True, "count": len(result), "state": "ok"}
            buckets.append(result)
    items, seen_pages, seen_images = [], set(), set()
    for group in zip_longest(*buckets):
        for item in group:
            if not item:
                continue
            page = item["url"].rstrip("/")
            asset = (item.get("image") or item.get("thumbnail") or "").split("?")[0]
            if page in seen_pages or asset and asset in seen_images:
                continue
            seen_pages.add(page)
            if asset:
                seen_images.add(asset)
            items.append(item)
    return {
        "items": items[:80],
        "sources": {name: status[name] for name in PROVIDERS},
        "query": term,
        "public_sources": public_sources,
    }


async def find(args):
    return (await find_detailed(args))["items"]


async def run(args):
    result = await find_detailed(args)
    lines = [
        f"{item['title']} · {item['provider']} · {item['creator']} · {item['license']}\n{item['url']}"
        for item in result["items"][:20]
    ]
    states = ", ".join(
        f"{name}: {s['count'] if s['ok'] else 'недоступен'}"
        for name, s in result["sources"].items()
        if s.get("state") != "needs_key"
    )
    return (
        "\n\n".join(lines) + "\n\nИсточники: " + states
        if lines
        else "Изображения не найдены. " + states
    )
