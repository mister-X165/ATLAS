"""Create and manipulate a disposable window owned by the test."""

import ctypes
import subprocess
import sys
import time
import uuid

from tools.dev_vscode import editor
from tools.win_automation import apps, run

title = "Check-" + uuid.uuid4().hex
program = "import tkinter as tk,sys; window=tk.Tk();window.title(sys.argv[1]);window.geometry('280x100');window.after(12000,window.destroy);window.mainloop()"
assert editor().is_file()
print("VS Code", editor(), "Applications", len(apps()))
with subprocess.Popen([sys.executable, "-c", program, title]) as proc:
    try:
        u = ctypes.windll.user32
        for _ in range(50):
            h = u.FindWindowW(None, title)
            if h and u.IsWindowVisible(h):
                break
            time.sleep(0.1)
        assert h
        for action in ("сверни", "разверни", "закрепи", "открепи"):
            assert run(action + " " + title) == title
            time.sleep(0.18)
            if action == "сверни":
                assert u.IsIconic(h)
            if action == "разверни":
                assert u.IsZoomed(h)
            if action in ("закрепи", "открепи"):
                assert bool(u.GetWindowLongW(h, -20) & 8) == (action == "закрепи")
            print(action, "OK")
    finally:
        if proc.poll() is None:
            proc.terminate()
