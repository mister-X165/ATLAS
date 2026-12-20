"""Opt-in monitoring. Compare only successful responses with a stored baseline."""

import json
import re
from uuid import uuid4

import httpx

from core import ontology as o
from core.feeds import snapshot
from core.hypotheses import refresh


async def sec_filings(entity):
    from core.sec import USER_AGENT

    cik = str(entity["properties"].get("cik", "")).zfill(10)
    if not re.fullmatch(r"\d{10}", cik) or int(cik) == 0:
        raise ValueError("Для мониторинга SEC нужен подтверждённый CIK")
    async with httpx.AsyncClient(
        timeout=15, headers={"User-Agent": USER_AGENT}
    ) as client:
        result = await client.get(f"https://data.sec.gov/submissions/CIK{cik}.json")
        result.raise_for_status()
        data = result.json()["filings"]["recent"]
    records = {}
    for accession, form, filed, doc in zip(
        data["accessionNumber"],
        data["form"],
        data["filingDate"],
        data["primaryDocument"],
    ):
        if form not in {"10-K", "10-Q", "8-K", "20-F", "6-K"}:
            continue
        records[accession] = {
            "label": f"{form} · {filed} · {entity['label']}",
            "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}",
            "date": filed,
        }
        if len(records) >= 12:
            break
    return records


async def news(entity):
    feeds = [feed for feed in await snapshot() if feed["source"] != "USGS"]
    if not feeds or any(feed["stale"] for feed in feeds):
        raise ValueError("Некоторые новостные источники недоступны")
    aliases = [
        o.norm(s)
        for s in [entity["label"], entity["label_en"] or "", *entity["aliases"]]
        if len(o.norm(s)) >= 3
    ]
    records = {}
    for feed in feeds:
        for item in feed["items"]:
            title = " " + o.norm(item["title"]) + " "
            if any(" " + alias + " " in title for alias in aliases):
                records[item["url"]] = {"label": item["title"], "url": item["url"]}
    return records


async def ownership(entity):
    from core.graph import get_graph
    from core.ontology_ingest import RELATIONS

    if not entity["wikidata_id"]:
        raise ValueError("Для мониторинга владения требуется ID Wikidata")
    result = await get_graph(entity["wikidata_id"])
    if not result["nodes"]:
        raise ValueError("Wikidata не вернула карточку")
    return {
        o.pack(
            [
                edge["source"],
                edge["target"],
                edge["property"],
                edge.get("qualifiers", {}),
            ]
        ): {
            "label": f"{edge['source_name']} · {edge['relation']} · {edge['target_name']}",
            "url": edge.get("evidence_url") or edge["statement"],
            "quote": edge.get("evidence", ""),
            "status": edge.get("semantic_status", "UNKNOWN"),
        }
        for edge in result["edges"]
        if RELATIONS.get(edge["property"])
        in {"owned_by", "owns", "subsidiary", "subsidiary_of"}
    }


CHECKS = {"sec_filings": sec_filings, "news": news, "ownership": ownership}


async def monitor(job):
    if job.get("profile", "fast") == "private":
        return ""
    ident = job["entity_id"]
    with o.store() as db:
        record = db.execute("select * from entities where id=?", (ident,)).fetchone()
        case = None
        if job.get("case_id"):
            row = db.execute(
                "select id from cases where (id=? or title=? collate nocase) and status='open'",
                (job["case_id"], job["case_id"]),
            ).fetchone()
            if not row:
                raise ValueError("Кейс мониторинга не найден или закрыт")
            case = row[0]
    if not record:
        raise ValueError("Сущность мониторинга не найдена")
    entity = o.decode(record)
    alerts = []
    for check in job.get("checks", []):
        if check not in CHECKS:
            alerts.append("Неизвестная проверка: " + str(check))
            continue
        token = o.pinned_case.set(case or "")
        try:
            observed = await CHECKS[check](entity)
        except (ValueError, httpx.HTTPError, KeyError, IndexError, TypeError) as exc:
            alerts.append(f"{check}: проверка не выполнена ({type(exc).__name__})")
            continue
        finally:
            o.pinned_case.reset(token)
        key = o.pack([ident, case, check])
        with o.store(True) as db:
            previous = db.execute(
                "select body from monitor_snapshots where watch=?", (key,)
            ).fetchone()
            db.execute(
                "insert into monitor_snapshots values(?,?) on conflict(watch) do update set body=excluded.body",
                (key, o.pack(observed)),
            )
            if not previous:
                continue
            older = json.loads(previous[0])
            changes = [
                ("Появилось", observed[k]) for k in observed.keys() - older.keys()
            ]
            if check == "ownership":
                changes.extend(
                    ("Исчезло из выдачи источника", older[k])
                    for k in older.keys() - observed.keys()
                )
            run = uuid4().hex
            for action, item in sorted(changes, key=lambda pair: pair[1]["label"]):
                statement = f"{action}: {item['label']}"
                o.claim(
                    db,
                    run,
                    statement,
                    "UNKNOWN",
                    [ident],
                    item.get("quote", ""),
                    item["url"],
                    check,
                    case_id=case,
                )
                if check == "sec_filings":
                    document = o.entity(
                        db,
                        item["label"],
                        "document",
                        properties={"filed": item["date"], "url": item["url"]},
                        identity="sec-filing:" + item["url"],
                        run_id=run,
                        source_url=item["url"],
                    )
                    o.attach(db, case, [document])
                    o.relation(
                        db,
                        ident,
                        document,
                        "filed",
                        {"point": item["date"]},
                        run_id=run,
                        source_url=item["url"],
                    )
                alerts.append(statement + "\n" + item["url"])
            if case and changes:
                refresh(db, case)
    return "\n\n".join(alerts[:20])
