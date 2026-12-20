import os
from pathlib import Path
from tempfile import TemporaryDirectory

from core.graph_analytics import case_view
from core.guard import path
from core.ontology import active_case, pack, store
from tools.case import known_case

TOOL = {
    "name": "export_case",
    "risk": "write_workspace",
    "keys": "экспорт кейса выгрузить кейс",
    "help": "[ID или название] [json|docx]",
}


def run(args):
    words = args.split()
    format = words.pop() if words and words[-1] in {"json", "docx"} else "json"
    selector = " ".join(words)
    with store() as db:
        row = known_case(db, selector) if selector else None
        ident = (row["id"] if row else None) if selector else active_case(db)
        if not ident:
            raise ValueError("Кейс не найден")
        data = case_view(db, ident)
    target = path(f"case-{ident}.{format}")
    with TemporaryDirectory(dir=target.parent) as tmp:
        output = Path(tmp) / target.name
        if format == "json":
            output.write_text(pack(data), encoding="utf8")
        else:
            from docx import Document

            doc = Document()
            doc.add_heading(data["case"]["title"], 0)
            for key, title in (
                ("nodes", "Сущности"),
                ("edges", "Связи"),
                ("claims", "Утверждения"),
                ("hypotheses", "Гипотезы"),
                ("evidence", "Источники и цитаты"),
                ("observations", "История происхождения"),
                ("memories", "Заметки"),
                ("briefings", "Сводки"),
            ):
                doc.add_heading(title, 1)
                for item in data[key]:
                    heading = (
                        item.get("label")
                        or item.get("statement")
                        or item.get("quote")
                        or item.get("content")
                        or item.get("task")
                    )
                    if not heading and key == "edges":
                        heading = f"{item['source_id']} → {item['target_id']} · {item['relation_type']}"
                    paragraph = doc.add_paragraph()
                    paragraph.add_run(heading or item.get("object_id", "")).bold = True
                    if item.get("report"):
                        paragraph.add_run("\n" + item["report"])
                    fields = (
                        "id",
                        "status",
                        "confidence",
                        "source_url",
                        "run_id",
                        "source_run",
                        "evidence_ids",
                        "qualifiers",
                        "for_ids",
                        "against_ids",
                        "observed_at",
                    )
                    for field in fields:
                        if item.get(field) not in (None, "", [], {}):
                            paragraph.add_run(f"\n{field} · {item[field]}")
            doc.save(output)
        os.link(output, target)
    return "Сохранено " + str(target)
