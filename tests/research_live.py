import asyncio
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    os.environ["ATLAS_DB"] = str(Path(folder) / "db.sqlite")
    os.environ["ATLAS_WORKSPACE"] = folder
    from tools.research import run

    Path(folder, "first.md").write_text(
        "В выборке было 120 участников. Средний возраст составил 25 лет.", "utf8"
    )
    Path(folder, "second.md").write_text(
        "В выборке было 120 участников. Средний возраст составил 28 лет.", "utf8"
    )
    report = asyncio.run(run("Сравни возраст в двух выборках | first.md | second.md"))
    print(report[:600])
    assert all(
        token in report for token in ["25", "28", "[1] first.md", "[2] second.md"]
    )
