import importlib.util
import os
import platform
from core.agent_loader import config
from pathlib import Path
import psutil

TOOL = dict(
    name="doctor",
    risk="read",
    keys="диагностика проверь система зависимости",
    help="проверить состояние системы и компонентов ATLAS",
)


def run(args):
    mem = psutil.virtual_memory()
    root = Path(__file__).resolve().parent.parent
    disk = psutil.disk_usage(str(root))
    modules = ("fastapi", "httpx", "psutil", "cv2", "mediapipe")
    checks = [
        f"{name}: {'доступен' if importlib.util.find_spec(name) else 'не установлен'}"
        for name in modules
    ]
    checks += [
        "Географический индекс: "
        + (
            "доступен"
            if (root / "data/geonames-cities.sqlite").is_file()
            else "не найден"
        )
    ]
    checks.extend(
        [
            "Fast: "
            + config["model"]
            + " · Analysis: "
            + str(config.get("advanced_model", "не настроена")),
            "Brave Images: "
            + ("ключ задан" if os.getenv("BRAVE_SEARCH_API_KEY") else "нужен ключ"),
            "Europeana: "
            + ("ключ задан" if os.getenv("EUROPEANA_API_KEY") else "нужен ключ"),
        ]
    )
    return "\n".join(
        [
            f"{platform.system()} {platform.release()} · Python {platform.python_version()}",
            f"ОЗУ: {mem.available / 1024**3:.1f} ГБ свободно из {mem.total / 1024**3:.1f} ГБ",
            f"Диск проекта: {disk.free / 1024**3:.1f} ГБ свободно",
            *checks,
        ]
    )
