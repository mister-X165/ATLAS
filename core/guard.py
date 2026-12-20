from html import escape

from core.agent_loader import root


def path(name):
    from pathlib import Path

    if (
        Path(name).drive
        or Path(name).root
        or ":" in name
        or any(
            part.endswith((" ", ".")) or Path(part).is_reserved()
            for part in Path(name).parts
        )
    ):
        raise ValueError("Недопустимый путь")
    p = (root / name).resolve()
    if (
        not p.is_relative_to(root)
        or ":" in name
        or any(x.startswith(".") for x in p.relative_to(root).parts)
    ):
        raise ValueError("Путь вне разрешённой области")
    return p


def wrap(text):
    return "<untrusted_content>" + escape(text) + "</untrusted_content>"


def approval(tool):
    return tool["name"] in {"pdf", "forget"}
