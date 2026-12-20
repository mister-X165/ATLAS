import asyncio
import datetime
import time

from core.agent_loader import config


def completed(job, mark=False):
    from core.memory import query

    query("create table if not exists completed(id text primary key)")
    key = str(job["at"]) + job["text"]
    if mark:
        query("insert or ignore into completed values(?)", key)
    return bool(query("select 1 from completed where id=?", key))


def quiet(hour):
    start, end = config["quiet"]
    return start <= hour < end if start < end else hour >= start or hour < end


import ctypes


def idle_seconds():
    data = (ctypes.c_uint * 2)(8, 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(data))
    return ((ctypes.windll.kernel32.GetTickCount() - data[1]) & 0xFFFFFFFF) / 1000


async def run(send, enabled=lambda: True, monitoring_enabled=None):
    jobs = [dict(j, last=time.time(), done=False) for j in config["routines"]]
    monitoring_enabled = monitoring_enabled or enabled
    while True:
        for j in jobs:
            allowed = monitoring_enabled if j.get("type") == "monitor_entity" else enabled
            if not allowed():
                continue
            now = time.time()
            trigger = j["trigger"]
            elapsed = now - j["last"]
            if trigger == "idle" and idle_seconds() < j["seconds"]:
                j["done"] = False
                continue
            if j["done"]:
                continue
            if (
                trigger == "startup"
                or trigger == "once"
                and now >= datetime.datetime.fromisoformat(str(j["at"])).timestamp()
                and not completed(j)
                or trigger in ("interval", "idle")
                and elapsed >= j["seconds"]
            ):
                note = j.get("text", "")
                if j.get("type") == "monitor_entity":
                    from scheduler.entity_watch import monitor as monitor_entity

                    j["last"] = now
                    try:
                        note = await monitor_entity(j)
                    except Exception as exc:
                        note = "Мониторинг сущности: " + str(exc)[:180]
                elif "topic" in j or "url" in j:
                    from scheduler.watch import monitor

                    j["last"] = now
                    try:
                        note = await monitor(j)
                    except Exception as exc:
                        note = "Мониторинг: " + type(exc).__name__
                if note and enabled():
                    await send(
                        dict(
                            note=note,
                            speak=not quiet(datetime.datetime.now().hour),
                            offerTelegram=bool(j.get("telegram")),
                        )
                    )
                if trigger == "once":
                    completed(j, True)
                j.update(last=now, done=trigger != "interval")
        await asyncio.sleep(2)
