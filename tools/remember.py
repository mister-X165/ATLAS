from core.memory import init_facts
from core.ontology import store

TOOL = dict(name="remember", risk="write_workspace", keys="запомни сохранить память предпочтение", help="текст: сохранить факт или предпочтение")

def run(args):
    fact = args.strip()
    if not fact or len(fact) > 1000:
        raise ValueError("Укажите факт длиной до 1000 символов")
    with store(True) as db:
        init_facts(db)
        db.execute("insert into user_facts(fact) values(?)", (fact,))
    return "Запомнил: " + fact
