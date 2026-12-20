import asyncio
import base64
import ctypes
import multiprocessing as mp
import os
import queue
import threading
from contextlib import asynccontextmanager

import httpx
import psutil
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import FileResponse
from core import desk
from fastapi.staticfiles import StaticFiles

from core.agent_loader import config
from core.memory import history, query
from core.models import IncomingEvent
from core.orchestrator import handle, pending, session
from core.router import local
from interfaces.telegram import poll
from interfaces.voice import decode, phrases, speak
from scheduler.routines import run
from tools import reader
from vision_ar import face_lock, owner
from vision_ar.camera_worker import worker
from vision_ar.snapshot_vlm import analyze

registered = False
clients = set()
listeners = set()
paused = False
face_busy = asyncio.Lock()


async def notify(obj):
    await asyncio.gather(
        *(send(obj) for send in list(listeners)), return_exceptions=True
    )


locked = face_lock.file.exists()
remote = None
routine = None


def start_remote():
    global remote, routine
    if routine is None or routine.done():
        routine = asyncio.create_task(
            run(
                notify,
                lambda: (
                    not os.getenv("ATLAS_TEST")
                    and bool(listeners)
                    and not locked
                    and not paused
                ),
                lambda: not os.getenv("ATLAS_TEST") and not locked and not paused,
            )
        )
    if (
        not os.getenv("ATLAS_TEST")
        and not locked
        and os.getenv("TELEGRAM_OWNER")
        and os.getenv("TELEGRAM_TOKEN")
    ):
        remote = asyncio.create_task(poll())


def hotkey(loop):
    u = ctypes.windll.user32
    from ctypes.wintypes import MSG

    msg = MSG()
    global registered
    registered = bool(u.RegisterHotKey(None, 1, 6, 0x7B))
    if not registered:
        return
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 786:
            loop.call_soon_threadsafe(emergency)


def emergency():
    global locked, paused, routine
    paused = True
    if routine:
        routine.cancel()
        routine = None
    locked = face_lock.file.exists()
    if remote:
        remote.cancel()
    pending.clear()
    from core.jobs import cancel_all
    cancel_all()
    asyncio.create_task(reader.close())
    for stop in list(clients):
        asyncio.create_task(stop())


@asynccontextmanager
async def lifespan(app):
    if not os.getenv("ATLAS_TEST"):
        threading.Thread(
            target=hotkey, args=(asyncio.get_running_loop(),), daemon=True
        ).start()
    from core.jobs import recover, cancel_all
    recover()
    from core.briefing import recover as recover_briefings

    recover_briefings()
    from core.ontology import store
    with store(True) as db:
        db.execute("update task_queue set status='interrupted' where status='running'")
    start_remote()
    yield
    cancel_all()
    await reader.close()
    if routine:
        routine.cancel()
    if remote:
        remote.cancel()


app = FastAPI(lifespan=lifespan)


@app.get("/asset/{token}/{name}")
async def media_file(request: Request, token: str, name: str):
    host = "127.0.0.1:" + os.getenv("ATLAS_PORT", "8765")
    if (
        locked
        or request.headers.get("host") != host
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        raise HTTPException(403)
    try:
        file, mime = desk.asset(name, token)
    except (ValueError, OSError):
        raise HTTPException(404)
    return FileResponse(
        file,
        media_type=mime,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


async def camera(mode, send):
    frames = mp.Queue(2)
    flag = mp.Event()
    proc = mp.Process(target=worker, args=(mode, frames, flag), daemon=True)
    proc.start()
    try:
        while proc.is_alive():
            try:
                frame = frames.get_nowait()
                gesture = frame.get("gesture", "")
                if gesture == "palm_stop":
                    emergency()
                    return
                if gesture.startswith("swipe") and await reader.scroll(gesture):
                    frame["gesture"] = "reader"
                    query(
                        "insert into audit(source,tool,args,result) values(?,?,?,?)",
                        "camera",
                        "reader",
                        gesture,
                        "ok",
                    )
                await send(frame)
            except queue.Empty:
                await asyncio.sleep(0.04)
        await send(
            dict(
                error="Камера недоступна. Проверьте разрешения и зависимости.", off=True
            )
        )
    finally:
        flag.set()
        await asyncio.to_thread(proc.join, 1)
        if proc.is_alive():
            proc.terminate()
            await asyncio.to_thread(proc.join, 2)
        frames.close()


@app.websocket("/ws")
async def socket(ws: WebSocket):
    host = "127.0.0.1:" + os.getenv("ATLAS_PORT", "8765")
    if ws.headers.get("origin") != "http://" + host or ws.headers.get("host") != host:
        await ws.close()
        return
    await ws.accept()
    global locked, paused

    async def send(obj):
        if not locked or "stop" in obj or "locked" in obj:
            await ws.send_json(obj)

    await send(dict(locked=locked, paused=paused))
    jobs = {}

    async def stop():
        for task in jobs.values():
            task.cancel()
        jobs.clear()
        await send(dict(stop=True, locked=locked))

    clients.add(stop)

    async def telemetry():
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            while True:
                try:
                    online = (
                        await client.get(
                            config["local"] + "/models",
                            headers={"Authorization": "Bearer " + local.key}
                            if local.key
                            else {},
                        )
                    ).is_success
                except httpx.HTTPError:
                    online = False
                await send(
                    dict(
                        cpu=psutil.cpu_percent(),
                        ram=psutil.virtual_memory().percent,
                        disk=psutil.disk_usage("D:/").percent
                        if os.path.exists("D:/")
                        else psutil.disk_usage(".").percent,
                        online=online,
                        hotkey=registered,
                    )
                )
                await asyncio.sleep(3)

    async def action(data, channel):
        try:
            if "upload" in data:
                from core.uploads import save
                from core.memory import query

                name = await asyncio.to_thread(
                    save, data["upload"]["name"], data["upload"]["data"]
                )
                query(
                    "insert into audit(source,tool,args,result) values(?,?,?,?)",
                    "desktop",
                    "upload",
                    name,
                    "ok",
                )
                await send(dict(uploaded=name))
            elif "wake" in data:
                from interfaces.wake import listen

                await listen(send)
            elif "snapshot" in data:
                result = await analyze(data["snapshot"], data["mode"])
                query(
                    "insert into audit(source,tool,args,result) values(?,?,?,?)",
                    "desktop",
                    "snapshot",
                    data["mode"],
                    result[:500],
                )
                await send(dict(text=result))
            elif "audio" in data:
                await send(
                    dict(
                        transcript=await asyncio.to_thread(
                            decode, base64.b64decode(data["audio"])
                        )
                    )
                )
            elif "speak" in data:
                for phrase in phrases(data["speak"]):
                    wav = await asyncio.to_thread(speak, phrase)
                    await send(
                        dict(
                            sound=base64.b64encode(wav).decode(),
                            sequence=data.get("sequence", 0),
                        )
                    )
            elif "camera" in data:
                await camera(data["camera"], send)
            else:
                e = IncomingEvent(
                    text=data.get("text", " "), mode=data["mode"], role=data["role"]
                )
                if "history" in data:
                    await send(dict(history=history(session(e))))
                else:

                    async def emit(part):
                        await send(dict(delta=part))

                    response = await handle(e, emit)
                    await send(response.model_dump())
        except Exception as exc:
            await send(
                dict(
                    channel=channel,
                    error="Ошибка "
                    + type(exc).__name__
                    + " · "
                    + (
                        str(exc)[:160]
                        if isinstance(exc, (ValueError, ImportError, FileNotFoundError))
                        else "проверьте параметры и доступность модуля"
                    ),
                )
            )

    monitor = asyncio.create_task(telemetry())
    listeners.add(send)
    try:
        while True:
            data = await ws.receive_json()
            if "stop" in data:
                emergency()
                continue
            if locked:
                valid = False
                if (
                    data.get("face")
                    and owner.template.exists()
                    and not face_busy.locked()
                ):
                    async with face_busy:
                        valid = await asyncio.to_thread(owner.capture)
                elif "pin" in data:
                    valid = await asyncio.to_thread(face_lock.verify, data["pin"])
                if valid and locked:
                    locked = paused = False
                    start_remote()
                    await notify(dict(locked=False))
                elif locked:
                    await asyncio.sleep(1)
                await send(dict(locked=locked))
                continue
            if isinstance(data.get("desk"), dict):
                key = ("desk", str(data["desk"].get("op"))[:32])
                if key[1] not in (
                    "locate",
                    "library",
                    "sources",
                    "import",
                    "brief",
                    "graph",
                    "photos",
                    "search",
                    "quote",
                    "case",
                    "case_status",
                ):
                    continue
                if key in jobs and not jobs[key].done():
                    await send(
                        dict(
                            deskId=data.get("id"),
                            error="Предыдущий запрос ещё выполняется",
                        )
                    )
                    continue
                jobs[key] = asyncio.create_task(desk.dispatch(data, send))
                continue
            if data.get("mute"):
                if "speak" in jobs:
                    jobs["speak"].cancel()
                continue
            if data.get("resume"):
                if paused:
                    paused = False
                    start_remote()
                await send(dict(resumed=True))
                continue
            key = next(
                (
                    k
                    for k in ["camera", "audio", "speak", "history", "wake", "upload"]
                    if k in data
                ),
                "chat",
            )
            if key in jobs:
                jobs[key].cancel()
                await asyncio.gather(jobs[key], return_exceptions=True)
            if data.get("camera") != "off" and data.get("wake", True):
                jobs[key] = asyncio.create_task(action(data, key))
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(stop)
        listeners.discard(send)
        for task in [monitor, *jobs.values()]:
            task.cancel()
        await asyncio.gather(monitor, *jobs.values(), return_exceptions=True)
        if not clients:
            await reader.close()


app.mount("/", StaticFiles(directory="web_ar_ui", html=True))
