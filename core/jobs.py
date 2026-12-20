"""Background requests, scoped to the originating assistant session."""
import asyncio
import secrets
from core import memory

tasks = {}

def init():
    memory.query("create table if not exists assistant_jobs(id text primary key, session text not null, request text not null, status text not null, result text default '', confirmation text default '', created text default current_timestamp)")

def recover():
    init()
    memory.query("update assistant_jobs set status='interrupted', result='Сервер был остановлен; запустите задачу снова.' where status in ('running','queued')")

async def start(event):
    from core.orchestrator import handle, session
    init()
    if len(tasks) >= 3:
        return "Уже выполняются три фоновые задачи. Дождитесь завершения или отмените одну из них."
    ident=secrets.token_hex(4)
    owner=session(event)
    from core.ontology import active_case, pinned_case, store

    with store() as db:
        case_at_start = active_case(db, owner)
    memory.query("insert into assistant_jobs(id,session,request,status) values(?,?,?,?)", ident,owner,event.text,'queued')
    async def work():
        token = pinned_case.set(case_at_start or "")
        try:
            memory.query("update assistant_jobs set status='running' where id=?",ident)
            response=await handle(event)
            memory.query("update assistant_jobs set status=?,result=?,confirmation=? where id=?",'confirmation' if response.confirmation else 'done',response.text[:16000],response.confirmation,ident)
        except asyncio.CancelledError:
            memory.query("update assistant_jobs set status='cancelled' where id=?",ident)
            raise
        except Exception as exc:
            memory.query("update assistant_jobs set status='failed',result=? where id=?",type(exc).__name__,ident)
        finally:
            pinned_case.reset(token)
            tasks.pop(ident,None)
    tasks[ident]=asyncio.create_task(work())
    tasks[ident].add_done_callback(lambda _: tasks.pop(ident,None))
    return f"Фоновая задача {ident} запущена. Результат: /jobs"

def listing(owner):
    init()
    rows=memory.query("select id,request,status,result,confirmation from assistant_jobs where session=? order by rowid desc limit 20",owner)
    if not rows:return "Фоновых задач нет"
    output=[]
    for ident,request,status,result,token in rows:
        value=f"{ident} · {status} · {request[:120]}"
        if result:value+="\n"+result
        if token:value+=f"\nПодтвердить: /yes {token}; отменить: /no {token}"
        output.append(value)
    return "\n\n".join(output)

def cancel(owner,ident):
    init()
    rows=memory.query("select status from assistant_jobs where id=? and session=?",ident,owner)
    if not rows:return "Задача не найдена"
    task=tasks.get(ident)
    if not task:return "Задача уже завершена"
    memory.query("update assistant_jobs set status='cancelled' where id=? and session=?",ident,owner)
    task.cancel()
    return "Отмена запрошена"

def cancel_all():
    for ident,task in list(tasks.items()):
        memory.query("update assistant_jobs set status='cancelled' where id=? and status in ('queued','running')",ident)
        task.cancel()
