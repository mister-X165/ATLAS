from core.memory import query, init_facts
from core.ontology import store

TOOL = dict(name="forget", risk="write_workspace", keys="забудь удалить память", help="номер записи из /memories: удалить после подтверждения")

def preview(args):
    if not args.strip().isdigit():
        raise ValueError("Укажите номер записи из /memories")
    rows = query("select fact from user_facts where id=?", int(args))
    if not rows:
        raise ValueError("Запись не найдена")
    return f"Удалить запись {int(args)}: {rows[0][0]}"

def run(args):
    preview(args)
    with store(True) as db:
        init_facts(db)
        db.execute("delete from user_facts where id=?", (int(args),))
    return "Запись удалена"
