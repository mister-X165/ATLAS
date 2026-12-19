"""A single explicit Chrome reading session for gestures, closed on emergency."""

import asyncio
import os
from urllib.parse import urlsplit

from core.guard import wrap

TOOL = dict(
    name="reader",
    risk="execute_cmd",
    keys="листаю жестами читалка",
    help="https://страница или off. Свайпы листают это окно Chrome",
)
browser = None
driver = None
tab = None
lock = asyncio.Lock()


async def close():
    global driver, browser, tab
    tab = None
    old_browser, old_driver = browser, driver
    browser = driver = None
    try:
        if old_browser:
            await old_browser.close()
    finally:
        if old_driver:
            await old_driver.stop()


async def scroll(direction):
    if tab is None or tab.is_closed():
        return False
    if direction not in ("swipe_left", "swipe_right"):
        return False
    await tab.mouse.wheel(0, 550 if direction == "swipe_left" else -550)
    return True


async def run(args):
    global browser, driver, tab
    from playwright.async_api import async_playwright

    async with lock:
        await close()
        if args == "off":
            return "Читалка закрыта"
        if urlsplit(args).scheme != "https":
            raise ValueError(TOOL["help"])
        driver = await async_playwright().start()
        try:
            browser = await driver.chromium.launch(
                channel="chrome", headless=bool(os.getenv("ATLAS_TEST"))
            )
            tab = await browser.new_page(accept_downloads=False)
            await tab.goto(args, wait_until="domcontentloaded", timeout=20000)
            return "Свайпы включены для " + wrap(await tab.title())
        except BaseException:
            await close()
            raise
