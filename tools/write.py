import difflib
import os
import tempfile

from core.guard import path

TOOL = dict(
    name="write",
    risk="write_workspace",
    keys="создай запиши сохрани измени",
    help="файл затем с новой строки текст целиком",
)


def parse(args):
    name, body = args.split("\n", 1)
    p = path(name)
    if p.suffix.lower() not in [
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".py",
        ".js",
        ".css",
        ".html",
        ".yaml",
    ]:
        raise ValueError("Недопустимое расширение")
    return p, body


def preview(args):
    p, body = parse(args)
    old = p.read_text("utf8") if p.exists() else ""
    return (
        str(p)
        + "\n"
        + "\n".join(
            difflib.unified_diff(old.split("\n"), body.split("\n"), lineterm="")
        )
    )


def run(args):
    p, body = parse(args)
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=p.parent, delete=False, mode="w", encoding="utf8"
    ) as f:
        f.write(body)
    try:
        os.replace(f.name, p)
    finally:
        if os.path.exists(f.name):
            os.unlink(f.name)
    return "Сохранено " + str(p)
