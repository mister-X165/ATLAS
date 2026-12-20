import asyncio
import json
from uuid import uuid4

import httpx

from core.ontology import active_case, current_mode, pack, pinned_case, store

TOOL = {
    "name": "tasks",
    "risk": "write_workspace",
    "keys": "очередь задан задач tasks мониторинг",
    "help": "список | add verify_claims|find_sources|update_graph запрос | run [ID]",
}
COMMANDS = {
    "verify_claims": "verifytext",
    "find_sources": "investigate",
    "update_graph": "graph",
}


async def run(args):
    op, _, payload = args.strip().partition(" ")
    with store(op in {"add", "run"}) as db:
        case = active_case(db)
        if not case:
            return "Сначала откройте кейс"
        if not op:
            return (
                "\n".join(
                    f"{r['id']} · {r['task_type']} · {r['status']} · {r['result'] or ''}"
                    for r in db.execute(
                        "select * from task_queue where case_id=? order by created_at desc limit 25",
                        (case,),
                    )
                )
                or "Задач нет"
            )
        if op == "add":
            task, _, request = payload.partition(" ")
            if task not in COMMANDS or not request.strip():
                raise ValueError(TOOL["help"])
            ident = uuid4().hex
            db.execute(
                "insert into task_queue(id,case_id,task_type,payload) values(?,?,?,?)",
                (ident, case, task, pack({"request": request.strip()})),
            )
            return "Добавлено: " + ident
        if op != "run":
            raise ValueError(TOOL["help"])
        if current_mode.get() == "private":
            return "В Private сетевое выполнение очереди отключено"
        row = db.execute(
            """select * from task_queue where case_id=? and status in ('pending','failed','interrupted')
            and (?='' or id=?) order by created_at limit 1""",
            (case, payload, payload),
        ).fetchone()
        if not row:
            return "Нет доступной задачи"
        db.execute(
            "update task_queue set status='running',attempts=attempts+1 where id=?",
            (row["id"],),
        )
    from tools.registry import tools

    token = pinned_case.set(case)
    status = "failed"
    result = "Задача прервана"
    try:
        result = await tools[COMMANDS[row["task_type"]]]["run"](
            json.loads(row["payload"])["request"]
        )
        status = "done"
    except asyncio.CancelledError:
        status = "interrupted"
        raise
    except (
        TimeoutError,
        ValueError,
        OSError,
        KeyError,
        TypeError,
        httpx.HTTPError,
    ) as error:
        result = "Ошибка: " + type(error).__name__
    finally:
        pinned_case.reset(token)
        with store(True) as db:
            db.execute(
                "update task_queue set status=?,result=? where id=?",
                (status, result[:16000], row["id"]),
            )
    return result
