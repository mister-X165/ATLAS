from collections import Counter
from uuid import uuid4

from core.graph_analytics import case_view
from core.ontology import (
    active_case,
    attach,
    current_session,
    entity,
    pack,
    resolve,
    store,
)

TOOL = {
    "name": "case",
    "risk": "write_workspace",
    "keys": "кейс дело расследование досье case",
    "help": "open название | use ID | summary | graph [глубина] | add сущность | place название | remove ID | close | list | contradictions | note текст",
}


def requires_approval(args):
    return (
        args.split(maxsplit=1)[0].lower() in {"remove", "close"}
        if args.strip()
        else False
    )


def preview(args):
    with store() as db:
        ident = active_case(db)
        if not ident:
            raise ValueError("Сначала откройте кейс")
        title = db.execute("select title from cases where id=?", (ident,)).fetchone()[0]
    return f"{args}\nКейс {title} · {ident}"


def known_case(db, text):
    return db.execute(
        "select * from cases where id=? or title=? collate nocase", (text, text)
    ).fetchone()


def select_case(db, ident):
    db.execute(
        "insert into session_state values(?,?) on conflict(session) do update set case_id=excluded.case_id",
        (current_session.get(), ident),
    )


def render_contradictions(data):
    claims = [c for c in data["claims"] if c["status"] in {"CONTRADICTS", "REJECTED"}]
    lines = []
    for item in claims:
        linked = [
            h["statement"]
            for h in data["hypotheses"]
            if item["id"] in h["for_ids"] + h["against_ids"]
        ]
        lines.append(
            f"{item['id']} · {item['statement']} · Гипотезы: {', '.join(linked) or 'нет'}"
        )
    return "\n".join(lines) or "Противоречия не найдены"


def run(args):
    op, _, text = args.strip().partition(" ")
    op, text = op.lower() or "summary", text.strip()
    with store(op in {"open", "use", "close", "add", "remove", "note", "place"}) as db:
        if op == "list":
            return (
                "\n".join(
                    f"{r['id']} · {r['title']} · {r['status']}"
                    for r in db.execute("select * from cases order by updated_at desc")
                )
                or "Кейсов нет"
            )
        if op in {"open", "use"}:
            if not text or len(text) > 200:
                raise ValueError("Укажите название или ID кейса")
            row = known_case(db, text)
            if row and row["status"] != "open":
                if op == "use":
                    raise ValueError(
                        "Кейс закрыт. Для повторного открытия используйте /case open ID"
                    )
                db.execute(
                    "update cases set status='open',updated_at=current_timestamp where id=?",
                    (row["id"],),
                )
            elif not row and op == "use":
                raise ValueError("Кейс не найден")
            ident = row["id"] if row else uuid4().hex
            if not row:
                db.execute(
                    "insert into cases(id,title,meta) values(?,?,?)",
                    (ident, text, "{}"),
                )
            select_case(db, ident)
            return f"Активный кейс: {row['title'] if row else text} · {ident}"
        ident = active_case(db)
        if not ident:
            return "Сначала откройте кейс: /case open название"
        if op == "close":
            db.execute(
                "update cases set status='closed',updated_at=current_timestamp where id=?",
                (ident,),
            )
            db.execute("delete from session_state where case_id=?", (ident,))
            return "Кейс закрыт"
        if op == "note":
            if not text or len(text) > 4000:
                raise ValueError("Укажите заметку до 4000 символов")
            db.execute(
                "insert into memories(id,scope,content,tags) values(?,?,?,?)",
                (uuid4().hex, "case:" + ident, text, "[]"),
            )
            return "Заметка сохранена"
        if op == "place":
            from core.geoindex import candidates_for, normalize, select

            if not text:
                raise ValueError("Укажите название места")
            alias = normalize(text)
            options = candidates_for([text.title()]).get(alias, [])
            match, ambiguous = select(alias, options, alias)
            if not match:
                return (
                    "Уточните место: "
                    + ", ".join(f"{p['name']}, {p['country']}" for p in ambiguous)
                    if ambiguous
                    else "Место не найдено в локальном справочнике"
                )
            eid = entity(
                db,
                match["name"],
                "place",
                properties={
                    k: match[k] for k in ("lat", "lon", "country", "region", "url")
                },
                identity="geonames:" + str(match["id"]),
                source_url=match["url"],
            )
            attach(db, ident, [eid])
            return f"Добавлено: {match['name']} · {eid}"
        if op in {"add", "remove"}:
            from core.ontology import TYPES

            hint, separator, label = text.partition("|")
            hint = hint.strip()
            typed = bool(separator and hint in TYPES)
            matches = resolve(
                db,
                label.strip() if typed else text,
                hint if typed else None,
                approximate=typed,
            )
            if typed and matches and matches[0]["match"] < 100:
                return "Уточните ID: " + ", ".join(
                    f"{x['label']} · {x['id']}" for x in matches
                )
            if len(matches) != 1:
                return (
                    "Кандидаты: "
                    + ", ".join(f"{x['label']} · {x['id']}" for x in matches)
                    if matches
                    else "Сущность не найдена"
                )
            eid = matches[0]["id"]
            if op == "remove":
                db.execute(
                    "delete from case_members where case_id=? and entity_id=?",
                    (ident, eid),
                )
            else:
                attach(db, ident, [eid])
            return (
                f"{'Удалена из кейса' if op == 'remove' else 'Добавлена в кейс'}: {eid}"
            )
        data = case_view(db, ident, depth=int(text) if text and op == "graph" else 1)
    if op == "graph":
        return pack(
            {"nodes": data["nodes"], "edges": data["edges"], "geojson": data["geojson"]}
        )
    if op == "contradictions":
        return render_contradictions(data)
    if op != "summary":
        raise ValueError(TOOL["help"])
    counts = Counter(c["status"] for c in data["claims"])
    return "\n".join(
        [
            f"{data['case']['title']} · {ident}",
            f"Сущности: {len(data['members'])} · связи: {len(data['edges'])}",
            "Утверждения: " + (", ".join(f"{k} {v}" for k, v in counts.items()) or "0"),
            *[
                f"{h['status']} · {h['confidence']:.2f} · {h['statement']}"
                for h in sorted(data["hypotheses"], key=lambda h: -h["confidence"])[:5]
            ],
        ]
    )
