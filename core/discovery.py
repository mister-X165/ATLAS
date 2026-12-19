"""Bounded discovery of company pages with explicit source attribution."""

import asyncio
import re
import xml.etree.ElementTree as ET
from urllib import robotparser
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from core.evidence import page, public_url, relevance, sentences

FINANCE_TERMS = (
    "annual",
    "revenue",
    "earnings",
    "financial",
    "shareholder",
    "investor",
    "report",
    "quarter",
    "income",
    "выруч",
    "отчёт",
    "отчет",
    "прибыл",
    "акцион",
)
EXCLUDED = re.compile(
    r"/(?:login|signin|sign-in|account|support|store|shop)(?:/|$)", re.I
)
HEADERS = {"User-Agent": "Mozilla/5.0 ATLAS research"}
CRAWLER = HEADERS["User-Agent"]


def clean_host(url):
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def first_party(url, website):
    host = clean_host(url)
    base = clean_host(website)
    return bool(base and (host == base or host.endswith("." + base)))


def subject_terms(name, symbol):
    words = re.findall(r"[^\W_]{3,}", name.casefold())
    words = [
        w
        for w in words
        if w
        not in {
            "inc",
            "incorporated",
            "corp",
            "corporation",
            "company",
            "ltd",
            "limited",
            "group",
        }
    ]
    if symbol:
        words.append(symbol.casefold())
    return list(dict.fromkeys(words))


def candidate(title, url, subject, year=None):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or EXCLUDED.search(parsed.path)
    ):
        return False
    if parsed.path in ("", "/"):
        return False
    combined = (title + " " + url).casefold()
    if not any(
        re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", combined)
        for word in subject
        if len(word) >= 3
    ):
        return False
    return any(term in combined for term in FINANCE_TERMS) and (
        year is None or str(year) in combined
    )


def best_passage(source, company, year):
    subjects = subject_terms(company, "")
    scored = []
    for paragraph in source.get("paragraphs", []):
        parts = sentences(paragraph)
        candidates = parts + [a + " " + b for a, b in zip(parts, parts[1:])]
        for item in candidates:
            if item not in paragraph or len(item) > 650:
                continue
            lowered = item.casefold()
            subject_match = any(
                re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", lowered)
                for term in subjects
            )
            if not subject_match or not any(term in lowered for term in FINANCE_TERMS):
                continue
            score = (
                3
                + 2 * bool(year and str(year) in item)
                + bool(re.search(r"\d", item))
                + 2 * bool(re.search(r"(?:revenue|income|выруч|прибыл)", lowered))
                + bool(re.search(r"(?:\$|USD|billion|million|млрд|млн)", item, re.I))
            )
            scored.append((score, -len(item), item))
    return max(scored)[2] if scored else ""


async def site_candidates(website, company, symbol, year):
    """Use the site's declared sitemaps and respect its robots.txt rules."""
    if not website:
        return []
    parsed = urlsplit(website)
    robots_url = f"https://{parsed.netloc}/robots.txt"
    try:
        await public_url(robots_url)
        async with httpx.AsyncClient(
            timeout=12, follow_redirects=False, headers={"User-Agent": CRAWLER}
        ) as client:
            response = await client.get(robots_url)
            if response.is_redirect and response.headers.get("location"):
                redirected = urljoin(robots_url, response.headers["location"])
                if not first_party(redirected, website):
                    return []
                await public_url(redirected)
                response = await client.get(redirected)
            response.raise_for_status()
            if len(response.content) > 500_000:
                return []
            rules = robotparser.RobotFileParser()
            rules.parse(response.text.splitlines())
            maps = [
                line.split(":", 1)[1].strip()
                for line in response.text.splitlines()
                if line.lower().startswith("sitemap:")
            ]
            maps = [
                url
                for url in maps
                if first_party(url, website) and urlsplit(url).scheme == "https"
            ]
            maps.sort(
                key=lambda url: (
                    not bool(re.search(r"news|invest|press|financ", url, re.I))
                )
            )
            urls = []
            for sitemap in maps[:3]:
                if not rules.can_fetch(CRAWLER, sitemap):
                    continue
                await public_url(sitemap)
                try:
                    async with client.stream("GET", sitemap) as result:
                        result.raise_for_status()
                        raw = bytearray()
                        async for chunk in result.aiter_bytes(65536):
                            raw.extend(chunk)
                            if len(raw) > 4_000_000:
                                raise ValueError("sitemap limit")
                    if b"<!ENTITY" in raw.upper():
                        continue
                    root = ET.fromstring(raw)
                    for node in root.findall("{*}url/{*}loc"):
                        if (
                            node.text
                            and first_party(node.text, website)
                            and rules.can_fetch(CRAWLER, node.text)
                        ):
                            urls.append(node.text)
                except (httpx.HTTPError, ET.ParseError, ValueError):
                    continue
            subjects = subject_terms(company, symbol)
            found = []
            for url in urls:
                title = unquote(urlsplit(url).path.rsplit("/", 2)[-2]).replace("-", " ")
                if candidate(title, url, subjects, year):
                    found.append({"title": title, "url": url, "primary": True})

            def rank(item):
                years = re.findall(r"/(20\d{2})/", item["url"])
                date_rank = -int(years[0]) if years else 0
                annual = not bool(
                    re.search(
                        r"annual|fourth.quarter|year.end|full.year", item["url"], re.I
                    )
                )
                return date_rank, annual, item["url"]

            found.sort(key=rank)
            return found[:8]
    except (httpx.HTTPError, ValueError, OSError):
        return []


async def discover(company, symbol, website, year, query, explicit_urls=()):
    subjects = subject_terms(company, symbol)
    query_year = str(year) if year else ""
    searches = [
        f'"{company}" {query_year} annual report investor relations',
        f'"{company}" {query_year} earnings report filing',
    ]
    if website:
        searches.insert(
            0,
            f'site:{clean_host(website)} "{company}" {query_year} annual report investor',
        )
    async with httpx.AsyncClient(
        timeout=13, headers=HEADERS, follow_redirects=False
    ) as client:
        replies = await asyncio.gather(
            *(
                client.get(
                    "https://www.bing.com/search",
                    params={"format": "rss", "q": q, "setlang": "en-US"},
                )
                for q in searches
            ),
            return_exceptions=True,
        )
    declared = await site_candidates(website, company, symbol, year)
    choices = [
        {
            "title": "Указанный пользователем источник",
            "url": url,
            "primary": first_party(url, website)
            or clean_host(url) == "sec.gov"
            or clean_host(url).endswith(".sec.gov"),
        }
        for url in explicit_urls[:5]
        if urlsplit(url).scheme == "https"
    ]
    choices.extend(
        item for item in declared if item["url"] not in {c["url"] for c in choices}
    )
    seen = {item["url"] for item in choices}
    for reply in replies:
        if (
            isinstance(reply, Exception)
            or reply.status_code != 200
            or b"<!ENTITY" in reply.content.upper()
        ):
            continue
        try:
            items = ET.fromstring(reply.content).findall("./channel/item")
        except ET.ParseError:
            continue
        for item in items:
            title = item.findtext("title", "").strip()[:200]
            url = item.findtext("link", "").strip()
            if url in seen or not candidate(title, url, subjects, year):
                continue
            seen.add(url)
            choices.append(
                {
                    "title": title,
                    "url": url,
                    "primary": first_party(url, website)
                    or clean_host(url) == "sec.gov"
                    or clean_host(url).endswith(".sec.gov"),
                }
            )
    choices.sort(key=lambda item: not item["primary"])

    async def fetch(item):
        try:
            paragraphs = await page(item["url"])
            if not relevance(item["title"], paragraphs, company, FINANCE_TERMS):
                return None
            if (
                year is not None
                and str(year) not in " ".join(paragraphs[:80])
                and str(year) not in item["title"]
            ):
                return None
            relevant = [
                p
                for p in paragraphs
                if relevance("", [p], company, FINANCE_TERMS)
                and any(
                    any(t in s.casefold() for t in FINANCE_TERMS) for s in sentences(p)
                )
            ]
            if not relevant:
                return None
            item["paragraphs"] = relevant[:20]
            item["body"] = "\n".join(item["paragraphs"])[:14000]
            item["paragraphs"] = [p for p in item["paragraphs"] if p in item["body"]]
            return item
        except (httpx.HTTPError, ValueError, UnicodeError):
            return None

    found = await asyncio.gather(*(fetch(item) for item in choices[:12]))
    return [item for item in found if item]
