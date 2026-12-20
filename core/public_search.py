"""Search public indexes and read-only platform APIs. No authenticated page scraping."""

import asyncio
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from itertools import zip_longest
from functools import partial
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from tools.photos import safe

CATEGORIES = {"all", "web", "news", "forums", "social", "research"}


async def get(client, endpoint, *, xml=False, **kwargs):
    async with client.stream("GET", endpoint, **kwargs) as response:
        response.raise_for_status()
        payload = bytearray()
        async for chunk in response.aiter_bytes():
            payload.extend(chunk)
            if len(payload) > 2_000_000:
                raise ValueError("Search response too large")
    if not xml:
        return json.loads(payload)
    if b"<!ENTITY" in payload.upper() or b"<!DOCTYPE" in payload.upper():
        raise ValueError("Unsupported XML")
    return ET.fromstring(payload)


def clean(value, maximum=280):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(value or ""))).split())[
        :maximum
    ]


def timestamp(value):
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc).isoformat()
        if isinstance(value, str) and re.match(r"^\d{4}-\d\d-\d\d", value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
        if isinstance(value, str):
            return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return ""


def result(title, url, *, preview="", image="", date="", publisher="", discussion=""):
    url = safe(url)
    title = clean(title, 240)
    if not url or not title:
        return None
    return {
        "title": title,
        "url": url,
        "snippet": clean(preview),
        "image": safe(image),
        "date": timestamp(date),
        "publisher": clean(publisher, 110) or urlsplit(url).hostname,
        "discussion": safe(discussion),
    }


def canonical(url):
    parts = urlsplit(url)
    query = urlencode(
        [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not key.casefold().startswith("utm_")
            and key.casefold() not in {"fbclid", "gclid"}
        ]
    )
    return urlunsplit(
        (parts.scheme, parts.netloc.lower(), parts.path.rstrip("/") or "/", query, "")
    )


async def bing(client, term):
    root = await get(
        client,
        "https://www.bing.com/search",
        xml=True,
        params={"format": "rss", "q": term},
    )
    return [
        result(
            item.findtext("title"),
            item.findtext("link"),
            preview=item.findtext("description"),
        )
        for item in root.findall("./channel/item")[:14]
    ]


async def brave_search(client, term, category):
    body = await get(
        client,
        f"https://api.search.brave.com/res/v1/{category}/search",
        params={
            "q": term,
            "count": 16,
            "country": "ALL",
            "search_lang": "ru" if re.search(r"[а-яё]", term, re.I) else "en",
            "safesearch": "strict",
        },
        headers={"X-Subscription-Token": os.environ["BRAVE_SEARCH_API_KEY"]},
    )
    items = (
        body.get("web", {}).get("results", [])
        if category == "web"
        else body.get("results", [])
    )
    return [
        result(
            item.get("title"),
            item.get("url"),
            preview=item.get("description"),
            date=item.get("page_age"),
            image=(item.get("thumbnail") or {}).get("src"),
        )
        for item in items[:16]
    ]


async def brave_web(client, term):
    return await brave_search(client, term, "web")


async def brave_news(client, term):
    return await brave_search(client, term, "news")


async def gdelt(client, term):
    items = await get(
        client,
        "https://api.gdeltproject.org/api/v2/doc/doc",
        params={
            "query": term,
            "mode": "ArtList",
            "format": "json",
            "maxrecords": 18,
            "timespan": "30d",
        },
    )
    # GDELT's seendate is its detection timestamp, not the publisher's publication date.
    return [
        result(
            item.get("title"),
            item.get("url"),
            image=item.get("socialimage"),
            publisher=item.get("domain"),
        )
        for item in items.get("articles", [])[:18]
    ]


async def rss(client, term):
    from core.feeds import SOURCES, load

    tokens = re.findall(r"[^\W_]+", term.casefold())
    feeds = await asyncio.gather(*(load(name) for name in SOURCES if name != "USGS"))
    if not feeds or all(feed["stale"] for feed in feeds):
        raise ValueError("News feeds unavailable")
    rows = []
    for feed in feeds:
        if feed["stale"]:
            continue
        for row in feed["items"]:
            text = " ".join((row["title"], row.get("description", ""))).casefold()
            if tokens and all(token in text for token in tokens):
                rows.append(
                    result(
                        row["title"],
                        row["url"],
                        preview=row.get("description"),
                        image=row.get("image"),
                        date=row.get("stamp"),
                        publisher=row["source"],
                    )
                )
    return sorted(
        (row for row in rows if row), key=lambda row: row["date"], reverse=True
    )[:18]


async def hacker_news(client, term):
    data = await get(
        client,
        "https://hn.algolia.com/api/v1/search",
        params={"query": term, "tags": "(story,comment)", "hitsPerPage": 16},
    )
    rows = []
    for item in data.get("hits", []):
        ident = str(item.get("objectID", ""))
        if not ident.isdigit():
            continue
        thread = "https://news.ycombinator.com/item?id=" + ident
        rows.append(
            result(
                item.get("title") or item.get("story_title"),
                thread,
                date=item.get("created_at"),
                publisher="Hacker News",
                discussion=item.get("url") or item.get("story_url"),
            )
        )
    return rows


async def stack(client, term):
    data = await get(
        client,
        "https://api.stackexchange.com/2.3/search/advanced",
        params={
            "q": term,
            "site": "stackoverflow",
            "sort": "relevance",
            "pagesize": 14,
        },
    )
    if data.get("error_id"):
        raise ValueError("Stack Exchange error")
    return [
        result(
            row.get("title"),
            row.get("link"),
            date=row.get("creation_date"),
            publisher="Stack Overflow",
        )
        for row in data.get("items", [])[:14]
    ]


async def bluesky(client, term):
    data = await get(
        client,
        "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts",
        params={"q": term, "sort": "top", "limit": 16},
    )
    rows = []
    for post in data.get("posts", [])[:16]:
        record = post.get("record") or {}
        uri = post.get("uri") or ""
        match = re.fullmatch(
            r"at://(did:[\w.:%-]+)/app\.bsky\.feed\.post/([\w-]+)", uri
        )
        if not match or any(
            label.get("val") in {"porn", "sexual", "nudity", "graphic-media"}
            for label in post.get("labels", [])
        ):
            continue
        embed = post.get("embed") or {}
        images = embed.get("images") or (embed.get("media") or {}).get("images") or []
        pic = next(
            (value for image in images if (value := safe(image.get("thumb")))), ""
        )
        rows.append(
            result(
                clean(record.get("text"), 155) or "Публикация Bluesky",
                f"https://bsky.app/profile/{match[1]}/post/{match[2]}",
                image=pic,
                date=record.get("createdAt"),
                publisher="Bluesky",
            )
        )
    return rows


async def x_recent(client, term):
    data = await get(
        client,
        "https://api.x.com/2/tweets/search/recent",
        params={
            "query": term,
            "max_results": 15,
            "tweet.fields": "created_at,attachments",
            "expansions": "attachments.media_keys",
            "media.fields": "type,url,preview_image_url",
        },
        headers={"Authorization": "Bearer " + os.environ["X_BEARER"]},
    )
    if data.get("errors") and not data.get("data"):
        raise ValueError("X search error")
    media = {
        m["media_key"]: m.get("url")
        for m in data.get("includes", {}).get("media", [])
        if m.get("type") == "photo"
    }
    rows = []
    for value in data.get("data", []):
        ident = str(value.get("id", ""))
        if not ident.isdigit():
            continue
        assets = (value.get("attachments") or {}).get("media_keys", [])
        img = next((media[k] for k in assets if k in media), "")
        rows.append(
            result(
                clean(value.get("text"), 155) or "Публикация X",
                f"https://x.com/i/web/status/{ident}",
                image=img,
                date=value.get("created_at"),
                publisher="X",
            )
        )
    return rows


async def reddit(client, term):
    data = await get(
        client,
        "https://oauth.reddit.com/search",
        params={
            "q": term,
            "sort": "relevance",
            "limit": 16,
            "type": "link",
            "include_over_18": "off",
            "raw_json": 1,
        },
        headers={"Authorization": "Bearer " + os.environ["REDDIT_READ_TOKEN"]},
    )
    rows = []
    for entry in data.get("data", {}).get("children", []):
        item = entry.get("data", {})
        url = item.get("permalink", "")
        if (
            not url.startswith("/r/")
            or item.get("over_18")
            or item.get("subreddit_type") not in {"public", "restricted"}
        ):
            continue
        images = (item.get("preview") or {}).get("images") or []
        image = (images[0].get("source") or {}).get("url") if images else ""
        rows.append(
            result(
                item.get("title"),
                "https://www.reddit.com" + url,
                image=html.unescape(image or ""),
                date=item.get("created_utc"),
                publisher=item.get("subreddit_name_prefixed") or "Reddit",
                discussion=item.get("url"),
            )
        )
    return rows


async def bing_news(client, term):
    feed = await get(
        client,
        "https://www.bing.com/news/search",
        xml=True,
        params={
            "q": term,
            "format": "rss",
            "mkt": "ru-RU" if re.search(r"[а-яё]", term, re.I) else "en-US",
        },
    )
    rows = []
    for entry in feed.findall("./channel/item")[:18]:
        link = safe(entry.findtext("link"))
        if link and urlsplit(link).hostname in {"www.bing.com", "bing.com"}:
            linked = dict(parse_qsl(urlsplit(link).query)).get("url")
            link = safe(linked) or link
        children = {
            child.tag.rsplit("}", 1)[-1].casefold(): child.text for child in entry
        }
        rows.append(
            result(
                entry.findtext("title"),
                link,
                preview=entry.findtext("description"),
                image=children.get("image") or children.get("thumbnail"),
                date=entry.findtext("pubDate"),
                publisher=children.get("source"),
            )
        )
    return rows


async def google_news(client, term):
    russian = bool(re.search(r"[а-яё]", term, re.I))
    locale = (
        {"hl": "ru", "gl": "RU", "ceid": "RU:ru"}
        if russian
        else {"hl": "en-US", "gl": "US", "ceid": "US:en"}
    )
    feed = await get(
        client,
        "https://news.google.com/rss/search",
        xml=True,
        params={"q": term, **locale},
    )
    return [
        result(
            item.findtext("title"),
            item.findtext("link"),
            date=item.findtext("pubDate"),
            publisher=item.findtext("source"),
        )
        for item in feed.findall("./channel/item")[:20]
    ]


async def guardian(client, term):
    data = await get(
        client,
        "https://content.guardianapis.com/search",
        params={
            "q": term,
            "page-size": 15,
            "show-fields": "thumbnail,trailText",
            "api-key": os.environ["GUARDIAN_API_KEY"],
        },
    )
    return [
        result(
            row.get("webTitle"),
            row.get("webUrl"),
            image=(row.get("fields") or {}).get("thumbnail"),
            preview=(row.get("fields") or {}).get("trailText"),
            date=row.get("webPublicationDate"),
            publisher="The Guardian",
        )
        for row in data.get("response", {}).get("results", [])[:15]
    ]


async def crossref(client, term):
    payload = await get(
        client,
        "https://api.crossref.org/works",
        params={
            "query.bibliographic": term,
            "rows": 12,
            "select": "title,DOI,container-title,published",
        },
    )
    rows = []
    for entry in payload.get("message", {}).get("items", [])[:12]:
        doi = entry.get("DOI", "")
        published = (entry.get("published", {}).get("date-parts") or [[]])[0]
        date = ""
        if published:
            year, month, day = (published + [1, 1])[:3]
            date = f"{year:04d}-{month:02d}-{day:02d}"
        if doi.startswith("10.") and "/" in doi:
            rows.append(
                result(
                    (entry.get("title") or [""])[0],
                    "https://doi.org/" + doi,
                    date=date,
                    publisher=(entry.get("container-title") or ["Crossref"])[0],
                )
            )
    return rows


async def mastodon(client, term):
    # Public timeline searches hashtags on one instance, not the whole Fediverse.
    tokens = re.findall(r"[^\W_]+", term.casefold())
    if not tokens:
        return []
    tag = "".join(tokens)[:70]
    data = await get(
        client,
        "https://mastodon.social/api/v1/timelines/tag/" + tag,
        params={"limit": 16},
    )
    rows = []
    for post in data[:16]:
        if (
            post.get("visibility") != "public"
            or post.get("sensitive")
            or post.get("reblog")
        ):
            continue
        image = next(
            (
                a.get("preview_url")
                for a in post.get("media_attachments", [])
                if a.get("type") == "image" and safe(a.get("preview_url"))
            ),
            "",
        )
        rows.append(
            result(
                clean(post.get("content"), 155) or "Публичная запись Mastodon",
                post.get("url") or post.get("uri"),
                image=image,
                date=post.get("created_at"),
                publisher="Mastodon · #" + tag,
            )
        )
    return rows


async def configured_feed(client, term, url, label):
    from core.evidence import public_url

    await public_url(url)
    root = await get(client, url, xml=True)
    atom = "{http://www.w3.org/2005/Atom}"
    media = "{http://search.yahoo.com/mrss/}"
    rows = []
    terms = re.findall(r"[^\W_]+", term.casefold())
    entries = root.findall("./channel/item") or root.findall(atom + "entry")
    for entry in entries[:300]:
        title = entry.findtext("title") or entry.findtext(atom + "title")
        description = entry.findtext("description") or entry.findtext(atom + "summary")
        searchable = clean(f"{title or ''} {description or ''}", 3000).casefold()
        if not terms or not all(word in searchable for word in terms):
            continue
        link = entry.findtext("link") or next(
            (
                item.get("href")
                for item in entry.findall(atom + "link")
                if item.get("rel", "alternate") == "alternate"
            ),
            "",
        )
        image = ""
        for tag in (media + "thumbnail", media + "content", "enclosure", atom + "link"):
            for attachment in entry.findall(".//" + tag):
                if (
                    tag == media + "thumbnail"
                    or attachment.get("type", "").startswith("image/")
                    or attachment.get("medium") == "image"
                ):
                    image = safe(attachment.get("url") or attachment.get("href"))
                    if image:
                        break
            if image:
                break
        rows.append(
            result(
                title,
                link,
                preview=description,
                image=image,
                publisher=label,
                date=entry.findtext("pubDate")
                or entry.findtext(atom + "published")
                or entry.findtext(atom + "updated"),
            )
        )
        if len(rows) >= 18:
            break
    return rows


def extra_sources():
    from core.agent_loader import config

    sources = {}
    subscriptions = config.get("public_search_feeds") or []
    for spec in subscriptions[:20]:
        if not isinstance(spec, dict):
            continue
        label = str(spec.get("name") or "").strip()[:90]
        category = spec.get("kind", "news")
        url = spec.get("url")
        if label and category in CATEGORIES - {"all"} and safe(url):
            name = "RSS · " + label
            sources[name] = (
                category,
                partial(configured_feed, url=url, label=label),
                None,
            )
    return sources


SOURCES = {
    "Bing RSS": ("web", bing, None),
    "Brave Web": ("web", brave_web, "BRAVE_SEARCH_API_KEY"),
    "Brave News": ("news", brave_news, "BRAVE_SEARCH_API_KEY"),
    "Bing News RSS": ("news", bing_news, None),
    "Google News RSS": ("news", google_news, None),
    "The Guardian": ("news", guardian, "GUARDIAN_API_KEY"),
    "GDELT": ("news", gdelt, None),
    "BBC / ТАСС RSS": ("news", rss, None),
    "Hacker News": ("forums", hacker_news, None),
    "Stack Overflow": ("forums", stack, None),
    "Reddit": ("forums", reddit, "REDDIT_READ_TOKEN"),
    "Bluesky": ("social", bluesky, None),
    "Mastodon · хештеги": ("social", mastodon, None),
    "Crossref": ("research", crossref, None),
    "X": ("social", x_recent, "X_BEARER"),
}


async def search(term, category="all", *, image_sources_only=False):
    term = " ".join(term.split()[:50])[:300]
    if not term or category not in CATEGORIES:
        raise ValueError("Укажите запрос и существующий раздел поиска")
    image_sources = {
        "Brave News",
        "Bing News RSS",
        "The Guardian",
        "Mastodon · хештеги",
        "Brave Web",
        "GDELT",
        "BBC / ТАСС RSS",
        "Reddit",
        "Bluesky",
        "X",
    }
    extra = extra_sources()
    selected = {
        name: (kind, fn, key)
        for name, (kind, fn, key) in {**SOURCES, **extra}.items()
        if (category == "all" or category == kind)
        and (not image_sources_only or name in image_sources or name in extra)
    }
    status = {}
    async with httpx.AsyncClient(
        timeout=10,
        follow_redirects=False,
        headers={"User-Agent": "ATLAS/1.0 (public search)"},
    ) as client:

        async def run(name, kind, fn, key):
            state = "ok"
            found = []
            if key and not os.getenv(key):
                state = "needs_key"
            else:
                try:
                    values = await asyncio.wait_for(fn(client, term), 13)
                    found = [
                        {**row, "provider": name, "kind": kind}
                        for row in values
                        if row and (not image_sources_only or row["image"])
                    ]
                except httpx.HTTPStatusError as error:
                    code = error.response.status_code
                    state = (
                        "quota"
                        if code == 429
                        else "access"
                        if code in (401, 402, 403) or key and code == 400
                        else "unavailable"
                    )
                except (
                    httpx.HTTPError,
                    TimeoutError,
                    ET.ParseError,
                    ValueError,
                    TypeError,
                    KeyError,
                    AttributeError,
                ):
                    state = "unavailable"
            return (
                name,
                found,
                {"ok": state == "ok", "count": len(found), "state": state},
            )

        sources = await asyncio.gather(
            *(run(name, *args) for name, args in selected.items())
        )
    seen = set()
    rows = []
    for name, _, summary in sources:
        status[name] = summary
    for group in zip_longest(*(items for _, items, _ in sources)):
        for row in group:
            if row and (key := canonical(row["url"])) not in seen:
                seen.add(key)
                rows.append(row)
    return {"items": rows[:90], "sources": status, "query": term, "category": category}
