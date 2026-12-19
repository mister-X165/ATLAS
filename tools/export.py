import csv
import json
import os
import tempfile
from pathlib import Path

from core.guard import path

TOOL = dict(
    name="export",
    risk="write_workspace",
    keys="экспорт отчёт выгрузи",
    help="новый файл.md|.docx|.json|.csv и текст со следующей строки",
)


def run(args):
    name, text = args.split("\n", 1)
    target = path(name.strip())
    if target.exists():
        raise ValueError("Файл уже существует")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        out = Path(folder) / "report"
        if target.suffix == ".docx":
            from docx import Document

            doc = Document()
            for line in text.splitlines():
                doc.add_paragraph(line)
            doc.save(str(out))
        elif target.suffix == ".json":
            out.write_text(json.dumps({"report": text}, ensure_ascii=False), "utf8")
        elif target.suffix == ".csv":
            with out.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                for line in text.splitlines():
                    writer.writerow(
                        [
                            "'" + line
                            if line.lstrip().startswith(("=", "+", "-", "@"))
                            else line
                        ]
                    )
        elif target.suffix == ".md":
            out.write_text(text, "utf8")
        else:
            raise ValueError(TOOL["help"])
        os.rename(out, target)
    return "Сохранено " + str(target)
