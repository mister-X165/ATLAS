"""Exercise the case through chat and the local browser panel."""

import os

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        channel="chrome", args=["--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto("http://127.0.0.1:" + os.environ["ATLAS_PORT"])
    page.wait_for_function("ws?.readyState === 1")
    for command, expected in (
        ("/case open Тестовый кейс", "Активный кейс"),
        ("/case place Лондон", "Добавлено"),
        ("/case note Проверка панели", "Заметка сохранена"),
    ):
        page.locator("textarea").fill(command)
        page.locator("#submit").click()
        page.get_by_text(expected, exact=False).last.wait_for()
        page.locator("#submit:enabled").wait_for()
    page.locator("#openCase").get_by_text("Тестовый кейс", exact=False).wait_for()
    page.locator("#openCase").click()
    frame = page.frame_locator("#caseFrame")
    frame.get_by_role("heading", name="Тестовый кейс").wait_for()
    frame.get_by_text("Проверка панели", exact=True).wait_for()
    frame.get_by_role("button", name="Граф").click()
    frame.locator("#graph canvas").wait_for()
    frame.get_by_role("button", name="Хронология").click()
    frame.get_by_role("heading", name="События").wait_for()
    frame.get_by_role("button", name="Карта").click()
    frame.locator(".case-point").wait_for()
    assert not errors, errors
    print("Case UI: chat, active case, graph, timeline and map OK")
    browser.close()
