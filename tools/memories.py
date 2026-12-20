from core.memory import query

TOOL = dict(name="memories", risk="read", keys="память помнишь предпочтения", help="показать сохранённые факты")

def run(args):
    rows = query("select id,fact from user_facts order by id desc limit 100")
    return "\n".join(f"{ident}. {fact}" for ident,fact in rows) or "Сохранённых фактов нет"
