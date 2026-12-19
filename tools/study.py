from html import unescape

from tools.browser_web import run as fetch
from tools.research import investigate

TOOL = dict(
    name="study",
    risk="execute_cmd",
    keys="исследуй источники сайты",
    help="тема | https://источник | https://источник",
)


async def run(args):
    topic, *urls = map(str.strip, args.split("|"))
    if not 1 <= len(urls) <= 5:
        raise ValueError(TOOL["help"])
    sources = {}
    for i, url in enumerate(urls, 1):
        result = await fetch(url)
        sources[str(i)] = (
            url,
            unescape(
                result.removeprefix("<untrusted_content>").removesuffix(
                    "</untrusted_content>"
                )
            ),
        )
    return await investigate(topic, sources)
