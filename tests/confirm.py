import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import sync_playwright

target = Path(os.environ["ATLAS_WORKSPACE"]) / (uuid4().hex + ".txt")
target.write_text("ORIGINAL", encoding="utf8")
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto("http://127.0.0.1:" + os.environ["ATLAS_PORT"])
    page.wait_for_function("ws.readyState===1")
    page.locator("textarea").fill("/write " + target.name + "\nATLAS_TEST_CONTENT")
    page.locator("#submit").click()
    button = page.get_by_text("Подтвердить", exact=True)
    button.wait_for(timeout=9000)
    assert target.read_text("utf8") == "ORIGINAL"
    button.click()
    page.wait_for_selector("#submit:enabled")
    assert target.read_text("utf8") == "ATLAS_TEST_CONTENT"
    target.unlink()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    print("OK", page.evaluate("document.documentElement.scrollWidth"), target.name)
    page.evaluate("ws.close()")
    page.wait_for_timeout(180)
    browser.close()
