"""Evidence extraction with narrow relationship patterns and explicit uncertainty."""

import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

BLOCKS = {"p", "h1", "h2", "h3", "li", "article", "tr"}
SKIP = {"script", "style", "nav", "footer", "header", "noscript", "form", "svg"}


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []
        self.buffer = []

    def flush(self):
        text = re.sub(r"\s+", " ", " ".join(self.buffer)).strip()
        self.buffer.clear()
        if len(text) >= 25:
            self.parts.append(text[:2500])

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.hidden += 1
        if tag in BLOCKS and not self.hidden:
            self.flush()

    def handle_endtag(self, tag):
        if tag in SKIP and self.hidden:
            self.hidden -= 1
        if tag in BLOCKS and not self.hidden:
            self.flush()

    def handle_data(self, data):
        if not self.hidden:
            self.buffer.append(data)


async def public_url(url):
    parsed = urlsplit(url)
    host = parsed.hostname
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Требуется общедоступный HTTPS-адрес")
    try:
        addresses = await asyncio.get_running_loop().getaddrinfo(
            host, 443, type=socket.SOCK_STREAM
        )
        if not addresses or any(
            not ipaddress.ip_address(row[4][0]).is_global for row in addresses
        ):
            raise ValueError("Локальные адреса недоступны")
    except socket.gaierror as error:
        raise ValueError("Адрес не разрешается") from error


async def page(url):
    async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
        for _ in range(4):
            await public_url(url)
            async with client.stream(
                "GET", url, headers={"User-Agent": "Mozilla/5.0 ATLAS research"}
            ) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Перенаправление без адреса")
                    url = urljoin(url, location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if not any(
                    t in content_type
                    for t in ("text/html", "application/xhtml+xml", "text/plain")
                ):
                    raise ValueError("Нет доступного текстового содержимого")
                body = bytearray()
                async for chunk in response.aiter_bytes(65536):
                    body.extend(chunk)
                    if len(body) > 3_000_000:
                        raise ValueError("Документ превышает лимит")
                encoding = response.encoding or "utf8"
                break
        else:
            raise ValueError("Слишком много перенаправлений")
    parser = Text()
    parser.feed(body.decode(encoding, "replace"))
    parser.flush()
    return parser.parts


def sentences(paragraph):
    return [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+(?=(?:\d+\s+)?[A-ZА-ЯЁ«“])", paragraph)
        if 25 <= len(s.strip()) <= 1000
    ]


def evidence(paragraphs, company_names, person_names, prop):
    # Only narrow directional constructions are accepted as candidate evidence.
    company_names = [n for n in company_names if len(n.strip()) >= 3]
    person_names = [n for n in person_names if len(n.strip()) >= 3]
    if not company_names or not person_names:
        return ""
    company = r"(?<!\w)(?:" + "|".join(re.escape(n) for n in company_names) + r")(?!\w)"
    target = r"(?<!\w)(?:" + "|".join(re.escape(n) for n in person_names) + r")(?!\w)"
    between = r"[^!?]{0,110}?"
    ceo = r"(?:chief executive officer|chief executive|CEO)"
    direction = {
        "P112": [
            company
            + between
            + r"(?:founded|co-founded|established)"
            + between
            + r"\bby\b"
            + between
            + target,
            target
            + between
            + r"(?:founded|co-founded|established)"
            + between
            + company,
        ],
        "P169": [
            target + between + ceo + between + r"\b(?:of|at)\b" + between + company,
            company + r"(?:['’]s)?\s+" + ceo + between + target,
        ],
        "P127": [
            company
            + r"\s+(?:(?:is|was)\s+(?:wholly\s+)?owned by|belongs to)"
            + between
            + target,
            target + r"\s+(?:directly\s+)?owns\b" + between + company,
        ],
        "P355": [
            target
            + r"\s+(?:is|was)\s+(?:a\s+)?(?:wholly owned\s+)?subsidiary of"
            + between
            + company
        ],
        "P749": [
            company
            + r"\s+(?:is|was)\s+(?:a\s+)?(?:wholly owned\s+)?subsidiary of"
            + between
            + target
        ],
        "P1830": [
            company + r"\s+(?:directly\s+)?owns\b" + between + target,
            target
            + r"\s+(?:is|was)\s+(?:a\s+)?(?:wholly owned\s+)?subsidiary of"
            + between
            + company,
        ],
    }
    negative = re.compile(
        r"\b(?:not|never|former|formerly|previously|retired|resigned|alleged|rumou?red|denied|will become|would become|could become|no longer|replaced|succeeded|predecessor)\b|\b(?:не|бывший|ранее|покинул|отрицал|может стать)\b",
        re.I,
    )
    for paragraph in paragraphs:
        for sentence in sentences(paragraph):
            if negative.search(sentence):
                continue
            if any(
                re.search(pattern, sentence, re.I)
                for pattern in direction.get(prop, ())
            ):
                return sentence
    return ""


def relevance(title, paragraphs, issuer, topics):
    text = " ".join([title] + paragraphs[:40]).casefold()
    issuer_words = [
        word
        for word in re.findall(r"[^\W_]{3,}", issuer.casefold())
        if word not in {"inc", "corp", "corporation", "company", "limited", "ltd"}
    ]
    if not issuer_words or not any(
        re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text) for w in issuer_words
    ):
        return False
    terms = [w.casefold() for w in topics if len(w) >= 4]
    if terms and not any(term in text for term in terms):
        return False
    return True
