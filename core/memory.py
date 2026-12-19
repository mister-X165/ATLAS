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
