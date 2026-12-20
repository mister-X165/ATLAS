import os
import re
import sqlite3
from contextlib import closing


def query(sql, *params):
    with closing(sqlite3.connect(os.environ.get("ATLAS_DB", "atlas.db"))) as db, db:
        return db.execute(sql, params).fetchall()


query("create virtual table if not exists chat using fts5(session,role,body)")
query(
    "create table if not exists audit(time default current_timestamp, source, tool, args, result)"
)


def history(session):
    return query(
        "select role,body from chat where session=? order by rowid desc limit 40",
        session,
    )[::-1]


def recall(session, text):
    words = re.findall(r"\w{3,}", text)[:8]
    if not words:
        return ""
    return "\n".join(
        row[0][:350]
        for row in query(
            "select body from chat where session=? and chat match ? order by rank limit 4",
            session,
            "body: (" + " OR ".join('"' + w + '"' for w in words) + ")",
        )
    )


def audit(event, call, result):
    query(
        "insert into audit(source,tool,args,result) values(?,?,?,?)",
        event.source,
        call.name,
        call.args[:4000],
        result[:2000],
    )


query("create table if not exists user_facts(id integer primary key, fact text not null, created text default current_timestamp)")

def init_facts(db):
    db.execute("create table if not exists user_facts(id integer primary key, fact text not null, created text default current_timestamp)")
    db.execute("""insert or ignore into memories(id,scope,content,tags,created_at)
        select 'personal:' || id,'personal',fact,'[]',created from user_facts
        where not exists(select 1 from memories where id='personal:' || user_facts.id)""")
    db.execute("""create trigger if not exists sync_fact_insert after insert on user_facts begin
        insert into memories(id,scope,content,tags,created_at)
        values('personal:' || new.id,'personal',new.fact,'[]',new.created);
        end""")
    db.execute("""create trigger if not exists sync_fact_delete after delete on user_facts begin
        delete from memories where id='personal:' || old.id;
        end""")


def facts_for(text):
    from core.ontology import store
    with store(True) as db:
        init_facts(db)
        rows = db.execute("select content from memories where scope='personal' order by created_at desc limit 200").fetchall()
    words = re.findall(r"\w{4,}", text.casefold())[:12]
    return "\n".join(row[0] for row in rows if any(word in row[0].casefold() for word in words))[:1000]


def recall_scoped(session, text):
    from core.ontology import active_case, store
    with store() as db:
        case_id = active_case(db, session)
        rows = db.execute("select content from memories where scope=? order by created_at desc limit 200",
                          ("case:" + case_id if case_id else "",)).fetchall()
    words = re.findall(r"\w{3,}", text.casefold())[:8]
    notes = [r[0][:350] for r in rows if any(word in r[0].casefold() for word in words)][:4]
    return "\n".join(filter(None, [recall(session, text), facts_for(text), *notes]))
