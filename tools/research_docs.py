from core.agent_loader import root
from core.guard import path, wrap

TOOL = dict(
    name="read",
    risk="read",
    keys="прочит файл документ pdf",
    help="имя файла в workspace",
)


def extract(name):
    p = path(name)
    if p.stat().st_size > 30000000:
        raise ValueError("Лимит 30 МБ")
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(p).pages)
    if ext == ".docx":
        from docx import Document

        return "\n".join(x.text for x in Document(p).paragraphs)
    if ext not in [
        ".txt",
        ".py",
        ".md",
        ".json",
        ".csv",
        ".js",
        ".html",
        ".css",
        ".yaml",
    ]:
        raise ValueError("Формат не поддерживается")
    return p.read_text("utf-8-sig")


def run(args):
    if not args:
        return (
            "\n".join(p.name for p in root.iterdir() if not p.name.startswith("."))
            or "Папка workspace пуста"
        )
    return wrap(extract(args)[:10000])
