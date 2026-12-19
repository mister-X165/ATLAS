"""Live check against temporary ATLAS workspace; only public sources are read."""
import asyncio,json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
from websockets.asyncio.client import connect

async def chat(port):
 url=f"ws://127.0.0.1:{port}/ws"
 async with connect(url,origin=f"http://127.0.0.1:{port}") as ws:
  await ws.send(json.dumps({"text":"/verify MSFT | выручка | 2025 | 281.724 млрд","role":"atlas","mode":"fast"}))
  while True:
   value=json.loads(await asyncio.wait_for(ws.recv(),80))
   if value.get("error"):raise RuntimeError(value["error"])
   if "text" in value:
    assert "СОВПАДАЕТ" in value["text"],value
    assert "data.sec.gov" in value["text"]
    print("Chat /verify: SEC match, source URL present",flush=True)
    return

with tempfile.TemporaryDirectory() as folder:
 with socket.socket() as sock:
  sock.bind(("127.0.0.1",0))
  port=sock.getsockname()[1]
 env=dict(os.environ,ATLAS_TEST="1",ATLAS_PORT=str(port),ATLAS_WORKSPACE=folder,ATLAS_DB=str(Path(folder)/"test.db"))
 for key in ("TELEGRAM_TOKEN","X_BEARER","X_USER_TOKEN","CLOUD_KEY"):env.pop(key,None)
 proc=subprocess.Popen([sys.executable,"main.py"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(60):
   if proc.poll() is not None:raise RuntimeError("server stopped")
   try:
    if httpx.get(f"http://127.0.0.1:{port}/",trust_env=False).status_code==200:break
   except httpx.HTTPError:pass
   time.sleep(.25)
  else:raise TimeoutError("server")
  asyncio.run(chat(port))
  with sync_playwright() as browser:
   instance=browser.chromium.launch(channel="chrome")
   page=instance.new_page(viewport={"width":1280,"height":800})
   errors=[]
   page.on("pageerror",lambda e:errors.append(str(e)))
   page.goto(f"http://127.0.0.1:{port}/graph.html")
   page.get_by_placeholder("Apple Inc. или Q312").fill("Q312")
   page.get_by_role("button",name="Найти").click()
   page.get_by_text("Стив Возняк",exact=False).first.wait_for(timeout=140000)
   assert page.locator(".card").count()>0
   assert page.locator(".card").first.locator("a[href^='https://']").count()>0
   print("Graph UI:",page.locator("#status").inner_text(),"errors:",errors,flush=True)
   assert not errors
   instance.close()
 finally:
  proc.terminate()
  try:proc.wait(timeout=8)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
