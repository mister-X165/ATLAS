import os

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width": 1360, "height": 820})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto("http://127.0.0.1:" + os.environ["ATLAS_PORT"])
    page.wait_for_selector("#globe canvas", timeout=10000)
    page.wait_for_timeout(1600)
    page.wait_for_function("ws.readyState===1")
    page.locator("textarea").fill("Напиши только результат 17 плюс 25")
    page.locator("#submit").click()
    page.wait_for_selector("#submit:enabled", timeout=120000)
    assert "42" in page.locator(".msg.assistant").last.inner_text()
    print(page.locator("#log").inner_text()[-250:])
    assert not errors, errors
    page.evaluate("ws.close()")
    page.wait_for_timeout(180)
    browser.close()
