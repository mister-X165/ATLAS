from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from core.guard import wrap

TOOL = dict(
    name="http",
    risk="execute_cmd",
    keys="читай сайт статью",
    help="https://адрес для чтения без JavaScript",
)


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "noscript"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script", "noscript"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


async def run(url):
    if urlsplit(url).scheme != "https":
        raise ValueError(TOOL["help"])
    parser = Reader()
    async with (
        httpx.AsyncClient(timeout=12) as client,
        client.stream("GET", url) as response,
    ):
        response.raise_for_status()
        size = 0
        async for chunk in response.aiter_text(32768):
            parser.feed(chunk)
            size += len(chunk)
            if size > 1500000:
                break
    return wrap(" ".join(parser.parts)[:10000])
