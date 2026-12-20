import asyncio
import os
import shutil
import subprocess
from urllib.parse import urlsplit

import httpx

from core.agent_loader import config
from llm.base import LLMProvider

lock = asyncio.Lock()
local = LLMProvider(config["local"], os.getenv("LOCAL_KEY", ""), config["model"])
cloud = LLMProvider(config["cloud"], os.getenv("CLOUD_KEY", ""), config["cloud_model"])

advanced = LLMProvider(
    config["local"], os.getenv("LOCAL_KEY", ""), config.get("advanced_model") or ""
)
LOCAL_ERRORS = (
    ValueError,
    KeyError,
    httpx.HTTPError,
    IndexError,
    TimeoutError,
    OSError,
)


async def prepare(provider=local):
    strong = provider is advanced
    model = config.get("advanced_model") if strong else config["model"]
    name = config.get("advanced_instance") if strong else config.get("instance")
    context = config.get("advanced_context", 8192) if strong else config["context"]
    ttl = config.get("advanced_ttl", 180) if strong else config["ttl"]
    if not model:
        raise ValueError("Локальная модель не настроена")
    if strong and urlsplit(provider.url).hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ValueError("Аналитическая модель должна использовать локальный LM Studio")
    if not name:
        provider.model = model
        return
    headers = {"Authorization": "Bearer " + provider.key} if provider.key else {}
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        response = await client.get(
            provider.url.removesuffix("/v1") + "/api/v1/models", headers=headers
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
            model,
            "--identifier",
            name,
            "--context-length",
            str(context),
            "--ttl",
            str(ttl),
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
    provider.model = name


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
        providers = (
            [cloud, local]
            if mode == "smart"
            else [advanced]
            if mode == "deep"
            else [local]
        )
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
                if provider is not cloud:
                    await prepare(provider)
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
        if mode == "deep":
            return "Модель Analysis недоступна. Проверьте LM Studio и настройку advanced_model."
        return (
            prefix + "Нет ответа от модели. Проверьте LM Studio и настройки провайдера."
        )


async def structured_analysis(messages, schema, name, max_tokens=1600):
    """Constrained output from the configured advanced local model."""
    async with lock:
        await prepare(advanced)
        return await advanced.structured(messages, schema, name, max_tokens=max_tokens)
