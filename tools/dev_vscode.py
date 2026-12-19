import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from core.agent_loader import root
from core.guard import path, wrap

TOOL = dict(
    name="dev",
    risk="execute_cmd",
    keys="git тест проект vscode код ветк коммит сборк",
    help="status | diff | log | test | pytest | lint | build | branch имя | commit текст | code путь:строка",
)


def editor():
    cli = shutil.which("code.cmd")
    candidates = [
        Path(os.environ["LOCALAPPDATA"]) / "Programs/Microsoft VS Code/Code.exe",
        Path("C:/Program Files/Microsoft VS Code/Code.exe"),
    ]
    if cli:
        candidates.insert(0, Path(cli).resolve().parents[1] / "Code.exe")
    for exe in candidates:
        if exe.is_file():
            return exe
    raise ValueError("VS Code не найден")


async def process(argv, timeout=45):
    with tempfile.TemporaryFile() as output:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=root,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout)
        finally:
            if proc.returncode is None:
                killer = await asyncio.create_subprocess_exec(
                    "taskkill.exe",
                    "/pid",
                    str(proc.pid),
                    "/t",
                    "/f",
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                await killer.wait()
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()
        output.seek(0)
        return f"Код завершения {proc.returncode}\n" + wrap(
            output.read(8000).decode("utf8", "replace")
        )


async def run(args):
    op, _, name = args.partition(" ")
    if op == "code":
        filename, sep, line = name.rpartition(":")
        target = path(filename if sep else name)
        if not target.exists():
            raise ValueError("Файл не найден")
        params = (
            ["--goto", str(target) + ":" + str(int(line))] if sep else [str(target)]
        )
        subprocess.Popen([editor(), *params], cwd=root)
        return "Открыто в VS Code"
    commands = {
        "status": ["git", "status", "--short"],
        "diff": ["git", "diff"],
        "log": ["git", "log", "-8", "--oneline"],
        "lint": [sys.executable, "-m", "ruff", "check"],
        "test": [sys.executable, "-m", "unittest", "discover"],
        "pytest": [sys.executable, "-m", "pytest", "-q"],
        "build": [sys.executable, "-m", "compileall", "-q", "."],
    }
    if op == "branch" and name and not name.startswith("-"):
        return await process(["git", "switch", "-c", name])
    if op == "commit" and name:
        return await process(["git", "commit", "-m", name])
    if args not in commands:
        raise ValueError(TOOL["help"])
    return await process(commands[args])
