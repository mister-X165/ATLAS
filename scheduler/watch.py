import re

from tools.browser_web import run as read
from tools.x_client import run as search


async def monitor(job):
    if "topic" in job:
        value = await search(job["topic"])
        if value == job.get("previous"):
            return
        job["previous"] = value
        return "X · " + job["topic"] + "\n" + value
    body = await read(job["url"])
    match = re.search(
        re.escape(job["after"]) + r"\s*([0-9][0-9 \u00a0]*(?:[.,]\d+)?)", body
    )
    if not match:
        return
    price = float("".join(match[1].split()).replace(",", "."))
    below = price < job["below"]
    notify = below and not job.get("below_last", False)
    job["below_last"] = below
    if notify:
        return f"{job['text']} · {price:g}\n" + job["url"]
