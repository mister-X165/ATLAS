import base64
from pathlib import Path

from core.agent_loader import root


def save(name, encoded):
    if Path(name).name != name or Path(name).suffix.lower() not in {
        ".pdf",
        ".docx",
        ".txt",
        ".md",
        ".csv",
        ".json",
    }:
        raise ValueError("Поддерживаются PDF, DOCX, TXT, MD, CSV и JSON")
    data = base64.b64decode(encoded, validate=True)
    if len(data) > 8_000_000:
        raise ValueError("Максимум 8 МБ")
    target = root / name
    if target.exists():
        raise ValueError("Файл с таким именем уже существует")
    with target.open("xb") as f:
        f.write(data)
    return name
