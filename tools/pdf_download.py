import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from core.guard import path

TOOL = dict(
    name="pdf",
    risk="execute_cmd",
    keys="скачай pdf документацию",
    help="https://адрес | новый.pdf",
)


async def run(args):
    url, name = map(str.strip, args.split("|", 1))
    target = path(name)
    if (
        urlsplit(url).scheme != "https"
        or target.suffix.lower() != ".pdf"
        or target.exists()
    ):
        raise ValueError(TOOL["help"])
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        out = Path(folder) / "file.pdf"
        async with (
            httpx.AsyncClient(timeout=25) as client,
            client.stream("GET", url) as response,
        ):
            response.raise_for_status()
            with out.open("wb") as f:
                async for chunk in response.aiter_bytes(65536):
                    if f.tell() + len(chunk) > 30000000:
                        raise ValueError("Превышен лимит 30 МБ")
                    f.write(chunk)
        with out.open("rb") as f:
            if f.read(5) != b"%PDF-":
                raise ValueError("Ответ не является PDF")
        os.rename(out, target)
    return "Сохранено " + str(target)
