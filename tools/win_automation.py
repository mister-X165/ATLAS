import ctypes
import difflib
import json
import subprocess
from ctypes import wintypes

import psutil

TOOL = dict(
    name="win",
    risk="execute_cmd",
    keys="открой сверни разверни приложение перенеси закрепи",
    help="открой | сверни | разверни | закрепи | открепи | перенеси + имя",
)


def apps():
    raw = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress",
        ],
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return {a["Name"].lower(): a["AppID"] for a in json.loads(raw.decode("utf-8-sig"))}


def run(args):
    action, name = args.lower().split(" ", 1)
    name = name.strip()
    if not name:
        raise ValueError(TOOL["help"])
    if action == "открой":
        catalog = apps()
        if name not in catalog:
            return "Уточните название: " + ", ".join(
                difflib.get_close_matches(name, catalog, 5, 0.25)
            )
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + catalog[name]])
        return "Запрошен запуск " + name
    u = ctypes.windll.user32
    matches = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(h, _):
        hwnd = wintypes.HWND(h)
        title = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(hwnd, title, 512)
        if (
            not u.IsWindowVisible(hwnd)
            or not title.value
            or "atlas" in title.value.lower()
        ):
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            exe = psutil.Process(pid.value).name().lower()
        except psutil.Error:
            return True
        if name in title.value.lower() or name == exe.removesuffix(".exe"):
            matches.append((hwnd, title.value))
        return True

    u.EnumWindows(visit, 0)
    if len(matches) != 1:
        return f"Найдено окон: {len(matches)}. Уточните имя."
    h, title = matches[0]
    if action in ("закрепи", "открепи"):
        ok = u.SetWindowPos(
            h, wintypes.HWND(-1 if action == "закрепи" else -2), 0, 0, 0, 0, 19
        )
    elif action == "перенеси":
        monitors = []

        @ctypes.WINFUNCTYPE(
            wintypes.BOOL,
            wintypes.HANDLE,
            wintypes.HDC,
            ctypes.POINTER(wintypes.RECT),
            wintypes.LPARAM,
        )
        def collect(m, dc, rect, data):
            monitors.append((m, rect.contents.left, rect.contents.top))
            return True

        u.EnumDisplayMonitors(None, None, collect, 0)
        if len(monitors) < 2:
            return "Подключён один монитор"
        u.MonitorFromWindow.restype = wintypes.HANDLE
        current = u.MonitorFromWindow(h, 2)
        _, x, y = next(item for item in monitors if item[0] != current)
        u.ShowWindow(h, 9)
        ok = u.SetWindowPos(h, None, x + 20, y + 20, 0, 0, 21)
    else:
        if action not in ("сверни", "разверни"):
            raise ValueError(TOOL["help"])
        u.ShowWindow(h, 6 if action == "сверни" else 3)
        ok = True
    return title if ok else "Windows отклонила действие"
