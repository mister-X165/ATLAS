"""Exercise geo import, event selection, media replacement and detached windows."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
import numpy as np
import cv2
import av

root=Path(os.environ["ATLAS_WORKSPACE"])
assert os.environ.get("ATLAS_TEST")=="1"
def media(size):
    frame=np.full((120,size,3),100,np.uint8)
    (root/"sensor.jpg").write_bytes(cv2.imencode(".jpg",frame)[1])
    with av.open(str(root/"sensor.webm"),mode="w") as output:
        stream=output.add_stream("libvpx",rate=5)
        stream.width=size
        stream.height=120
        stream.pix_fmt="yuv420p"
        for i in range(6):
            for packet in stream.encode(av.VideoFrame.from_ndarray(frame+i,format="bgr24")):output.mux(packet)
        for packet in stream.encode():output.mux(packet)
media(160)
(root/"points.csv").write_text("name,lat,lon\nSample,51.5,-0.1","utf8")
with sync_playwright() as p:
    browser=p.chromium.launch(channel="chrome")
    page=browser.new_page(viewport=dict(width=1440,height=880))
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.on("console",lambda msg:print("console",msg.text[:150]) if msg.type=="error" else None)
    page.goto("http://127.0.0.1:"+os.environ["ATLAS_PORT"]+"/desk.html")
    try:
        page.locator("#library .asset").first.wait_for(timeout=18000)
        page.locator(".event").first.wait_for(timeout=30000)
        if os.getenv("ATLAS_NETWORK_TEST"):
            assert page.locator("button.event").count()>1,page.locator("#updated").inner_text()
            page.locator("button.event").first.click()
            page.locator("#mapInfo").wait_for()
            page.locator("#closeInfo").click()
            page.locator("#imageSearch").click()
            page.get_by_label("Запрос для поиска фото").fill("London")
            page.get_by_label("Источник фото").select_option("Openverse")
            page.get_by_role("button",name="Искать",exact=True).click()
            page.locator("#analysis .photoCard").first.wait_for(timeout=30000)
            assert "Openverse" in page.locator("#summary").inner_text()
            page.locator("#dismiss").click()
            page.locator("#publicSearch").click()
            page.get_by_label("Раздел поиска").select_option("news")
            page.get_by_label("Поисковый запрос").fill("Microsoft")
            page.get_by_role("button", name="Найти", exact=True).click()
            page.locator(".publicResult a").first.wait_for(timeout=30000)
            assert "Google News RSS" in page.locator("#summary").inner_text()
            page.locator("#dismiss").click()
        print("events",page.locator("button.event").count())
        page.screenshot(path="desk-test.png")
        page.fill("#query","Лондон")
        page.locator("#query").press("Enter")
        page.get_by_text("Лондон",exact=True).last.wait_for(timeout=8000)
        page.locator("#closeInfo").click()
        page.locator("#fileGeo").set_input_files(root/"points.csv")
        page.locator("#custom .layer").wait_for()
        page.get_by_text("sensor.jpg",exact=True).click()
        page.get_by_text("sensor.webm",exact=True).click()
        page.wait_for_function("document.querySelector('.viewer video')?.videoWidth===160 && document.querySelector('.viewer img')?.naturalWidth===160")
        media(240)
        page.wait_for_function("document.querySelector('.viewer video')?.videoWidth===240 && document.querySelector('.viewer img')?.naturalWidth===240",timeout=19000)
        print("photo and video refreshed")
        with page.expect_popup() as result:
            page.locator(".viewer").last.get_by_title("Отдельное окно").click()
        popup=result.value
        popup.wait_for_function("document.querySelector('video')?.videoWidth===240")
        assert page.locator(".viewer").count()==1
        page.locator("#halt").click()
        page.locator("#block").wait_for()
        assert page.locator(".viewer").count()==0
        assert not errors,errors
        print("desk OK")
    finally:
        print("errors",errors)
        page.screenshot(path="desk-last.png")
        browser.close()
