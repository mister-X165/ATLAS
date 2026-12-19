import asyncio
import os
import shutil
import subprocess

import httpx

from core.agent_loader import config
from llm.base import LLMProvider

lock = asyncio.Lock()
local = LLMProvider(config["local"], os.getenv("LOCAL_KEY", ""), config["model"])
cloud = LLMProvider(config["cloud"], os.getenv("CLOUD_KEY", ""), config["cloud_model"])


async def prepare():
    name = config.get("instance")
    if not name:
        return
    headers = {"Authorization": "Bearer " + local.key} if local.key else {}
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        response = await client.get(
            local.url.removesuffix("/v1") + "/api/v1/models", headers=headers
        )
        response.raise_for_status()
        models = response.json()["models"]
    if not any(
        instance["id"] == name
        for model in models
        for instance in model.get("loaded_instances", [])
    ):
        lms = shutil.which("lms.exe")
        if not lms:
            raise ValueError("lms.exe")
        process = await asyncio.create_subprocess_exec(
            lms,
            "load",
            config["model"],
            "--identifier",
            name,
            "--context-length",
            str(config["context"]),
            "--ttl",
            str(config["ttl"]),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            if await asyncio.wait_for(process.wait(), 110):
                raise ValueError("load")
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    local.model = name


def hot():
    command = "Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor -ErrorAction SilentlyContinue | Where-Object { $_.SensorType -eq 'Temperature' -and $_.Name -like 'CPU*' } | Select-Object -ExpandProperty Value"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return any(
            float(v.replace(b",", b".")) >= config["cpu_limit"]
            for v in result.stdout.split()
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


async def answer(mode, messages, emit):
    async with lock:
        fallback = mode == "fast" and cloud.key and config.get("cloud_fallback", False)
        providers = [cloud, local] if mode == "smart" else [local]
        prefix = ""
        if fallback:
            providers.append(cloud)
            if await asyncio.to_thread(hot):
                providers = [cloud, local]
                prefix = "Температура CPU выше порога. Запрос направлен в облако.\n"
                await emit(prefix)
        for provider in providers:
            result = ""
            try:
                if provider is local:
                    await prepare()
                elif not cloud.key:
                    raise ValueError("key")
                async for part in provider.stream(messages):
                    result += part
                    await emit(part)
                if result.strip():
                    return prefix + result
            except (
                ValueError,
                KeyError,
                httpx.HTTPError,
                IndexError,
                TimeoutError,
                asyncio.TimeoutError,
                OSError,
            ):
                pass
            if provider != providers[-1]:
                prefix = (
                    "Облако недоступно. Отвечает локальная модель.\n"
                    if provider is cloud
                    else "Локальная модель недоступна. Запрос направлен в облако.\n"
                )
                await emit("\n" + prefix)
        return (
            prefix + "Нет ответа от модели. Проверьте LM Studio и настройки провайдера."
        )
