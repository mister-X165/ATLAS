"""Temporary server, temporary workspace and history for the full browser tests."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

with tempfile.TemporaryDirectory() as directory:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(
        os.environ,
        ATLAS_TEST="1",
        ATLAS_PORT=port,
        ATLAS_WORKSPACE=directory,
        ATLAS_DB=str(Path(directory) / "tests.db"),
    )
    for key in ("CLOUD_KEY", "X_BEARER", "X_USER_TOKEN", "TELEGRAM_TOKEN"):
        env.pop(key, None)
    server = subprocess.Popen(
        [sys.executable, "main.py"],
        env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        for i in range(60):
            try:
                if httpx.get(
                    "http://127.0.0.1:" + port + "/", trust_env=False
                ).is_success:
                    break
            except httpx.ConnectError:
                time.sleep(0.25)
            if server.poll() is not None:
                raise RuntimeError("server stopped")
        else:
            raise TimeoutError()
        checks = ("desk_ui",) if "--desk" in sys.argv else (
            ("case_ui",) if "--case" in sys.argv else ("ui","confirm","profiles","case_ui","desk_ui")
        )
        for check in checks:
            subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "tests." + check],
                env=env,
                check=True,
                timeout=180,
            )
    finally:
        if server.poll() is None:
            import signal

            try:
                server.send_signal(signal.CTRL_BREAK_EVENT)
            except OSError:
                server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
