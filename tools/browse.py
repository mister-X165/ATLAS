import os
from pathlib import Path
from urllib.parse import urlsplit

from core.guard import wrap

TOOL = dict(
    name="browse",
    risk="execute_cmd",
    keys="brave chrome нажми браузер",
    help="chrome или brave | https://адрес | click текст | scroll down | read",
)


async def run(args):
    from playwright.async_api import async_playwright

    engine, url, *steps = map(str.strip, args.split("|"))
    if (
        engine not in ("chrome", "brave")
        or urlsplit(url).scheme != "https"
        or len(steps) > 5
    ):
        raise ValueError(TOOL["help"])
    opts = {"channel": "chrome"}
    if engine == "brave":
        exe = next(
            (
                Path(os.environ[d])
                / "BraveSoftware/Brave-Browser/Application/brave.exe"
                for d in ("PROGRAMFILES", "LOCALAPPDATA")
                if (
                    Path(os.environ[d])
                    / "BraveSoftware/Brave-Browser/Application/brave.exe"
                ).exists()
            ),
            None,
        )
        if not exe:
            raise ValueError("Brave не установлен")
        opts = {"executable_path": str(exe)}
    async with async_playwright() as p:
        browser = await p.chromium.launch(**opts)
        try:
            tab = await browser.new_page(accept_downloads=False)
            tab.set_default_timeout(7000)
            await tab.goto(url, wait_until="domcontentloaded", timeout=20000)
            for step in steps:
                if step.startswith("click "):
                    await tab.get_by_text(step[6:], exact=True).click()
                elif step in ("scroll up", "scroll down"):
                    await tab.mouse.wheel(0, 700 if step.endswith("down") else -700)
                elif step != "read":
                    raise ValueError(TOOL["help"])
            return wrap((await tab.locator("body").inner_text())[:9000])
        finally:
            await browser.close()
