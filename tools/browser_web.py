from urllib.parse import urlsplit

from core.guard import wrap

TOOL = dict(
    name="web",
    risk="execute_cmd",
    keys="сайт страниц http браузер",
    help="https://адрес",
)


async def run(args):
    from playwright.async_api import async_playwright

    if urlsplit(args).scheme != "https":
        raise ValueError("Требуется HTTPS")
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        try:
            tab = await browser.new_page(accept_downloads=False)
            await tab.goto(args, timeout=20000, wait_until="domcontentloaded")
            return wrap((await tab.locator("body").inner_text(timeout=5000))[:9000])
        finally:
            await browser.close()
