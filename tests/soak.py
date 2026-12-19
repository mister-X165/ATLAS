"""Mixed local workload in a disposable ATLAS instance. Run with python -m tests.soak."""
import asyncio,json,os,time,sys,tempfile,socket,statistics
from pathlib import Path
import psutil,uvicorn,httpx
from websockets.asyncio.client import connect

async def run(folder,seconds):
 with socket.socket() as probe:
  probe.bind(("127.0.0.1",0))
  port=probe.getsockname()[1]
 os.environ.update(ATLAS_TEST="1",ATLAS_PORT=str(port),ATLAS_WORKSPACE=folder,ATLAS_DB=str(Path(folder)/"test.db"))
 Path(folder,"sample.txt").write_text("ATLAS test data "*400,encoding="utf8")
 for key in ("CLOUD_KEY","X_BEARER","X_USER_TOKEN","TELEGRAM_TOKEN"):os.environ.pop(key,None)
 server=uvicorn.Server(uvicorn.Config("interfaces.web_api:app",host="127.0.0.1",port=port,log_level="warning"))
 service=asyncio.create_task(server.serve())
 while not server.started:
  if service.done():service.result();raise RuntimeError("server")
  await asyncio.sleep(.1)
 origin=f"http://127.0.0.1:{port}"
 start=time.monotonic()
 end=start+seconds
 timings={}
 errors=[]
 samples=[]
 def record(label,before):
  timings.setdefault(label,[]).append(round((time.monotonic()-before)*1000,2))
 async def client(i):
  requests=[("status","/status"),("docs","/read sample.txt"),("history",None),("time","/time"),("memory","/recall sample"),("llm","Ответь одним числом: сколько будет 17+25?")]
  label,prompt=requests[i]
  while time.monotonic()<end:
   try:
    async with connect(origin.replace("http","ws")+"/ws",origin=origin,ping_timeout=90) as ws:
     while time.monotonic()<end:
      before=time.monotonic()
      data=dict(mode="private",role="atlas" if i!=5 else "coder")
      if prompt:data["text"]=prompt
      else:data["history"]=True
      await ws.send(json.dumps(data))
      while True:
       reply=json.loads(await asyncio.wait_for(ws.recv(),140))
       if "error" in reply:raise RuntimeError(str(reply)[:200])
       if "text" in reply or "history" in reply:break
      text=reply.get("text","")
      if text.startswith(("Ошибка","Нет ответа")) or i==5 and "42" not in text:raise ValueError(text[:130])
      record(label,before)
      await asyncio.sleep([.5,.5,.7,.4,.75,20][i])
   except Exception as exc:
    errors.append((label,repr(exc)[:160]))
    await asyncio.sleep(3)
 async def files():
  async with httpx.AsyncClient(trust_env=False) as client:
   while time.monotonic()<end:
    before=time.monotonic()
    try:
     response=await client.get(origin+"/")
     assert "ATLAS" in response.text
     record("http",before)
    except Exception as exc:errors.append(("http",repr(exc)[:120]))
    await asyncio.sleep(.35)
 def report(done):
  stats={}
  for key,values in timings.items():
   stats[key]=dict(n=len(values),p95_ms=sorted(values)[int(.95*len(values))],max_ms=max(values))
  result=dict(complete=done,seconds=round(time.monotonic()-start),target=seconds,stats=stats,errors=len(errors),examples=errors[:8],samples=samples)
  Path("load.tmp").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
  os.replace("load.tmp","load.json")
  print(result['seconds'],sum(len(v) for v in timings.values()),len(errors),flush=True)
 process=psutil.Process()
 tasks=[asyncio.create_task(client(i)) for i in range(6)]+[asyncio.create_task(files())]
 try:
  while time.monotonic()<end:
   ram=sum(p.info["memory_info"].rss for p in psutil.process_iter(["name","memory_info"]) if p.info["name"]=="llama-server.exe" and p.info["memory_info"])
   samples.append(dict(t=round(time.monotonic()-start),rss=round(process.memory_info().rss/2**20,1),llama=round(ram/2**20),cpu=psutil.cpu_percent(),available=round(psutil.virtual_memory().available/2**20),handles=process.num_handles()))
   report(False)
   await asyncio.sleep(min(15,max(0,end-time.monotonic())))
  await asyncio.gather(*tasks)
  report(True)
 finally:
  server.should_exit=True
  await service
if __name__=="__main__":
 with tempfile.TemporaryDirectory() as folder:asyncio.run(run(folder,int(sys.argv[1]) if len(sys.argv)>1 else 900))
