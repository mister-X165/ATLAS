"""Adapters from source-specific research records to validated ontology records."""

from uuid import uuid4

from core import ontology as o

RELATIONS = {
    "P112": "founded_by",
    "P169": "ceo",
    "P127": "owned_by",
    "P355": "subsidiary",
    "P749": "subsidiary_of",
    "P1830": "owns",
}


def save_graph(result, run=None):
    if not result["nodes"]:
        return
    run = run or uuid4().hex
    with o.store(True) as db:
        types = {}
        for edge in result["edges"]:
            prop = edge.get("property")
            if prop == "P169":
                types[edge["target"]] = "person"
            if prop in {"P355", "P749"}:
                types[edge["target"]] = "organization"
        ids = {}
        for i, node in enumerate(result["nodes"]):
            key = node["id"]
            ids[key] = o.entity(
                db,
                node["label"],
                "organization"
                if i == 0
                else node.get("type") or types.get(key, "concept"),
                node.get("aliases"),
                key,
                run_id=run,
                source_url=node.get("url"),
                label_en=node.get("label_en"),
            )
        o.attach(db, o.active_case(db), ids.values())
        for edge in result["edges"]:
            if edge["source"] not in ids or edge["target"] not in ids:
                continue
            verdict = edge.get("semantic_status", "UNKNOWN")
            quote = edge.get("evidence")
            url = edge.get("evidence_url") or edge.get("statement")
            refs = (
                [o.evidence(db, run, quote, url, edge.get("source_kind", "external"))]
                if quote
                else []
            )
            qualifiers = edge.get("qualifiers", {})
            status = (
                "disputed"
                if verdict == "CONTRADICTS"
                else "historical"
                if qualifiers.get("end")
                else "active"
            )
            o.relation(
                db,
                ids[edge["source"]],
                ids[edge["target"]],
                RELATIONS.get(edge.get("property"), edge["relation"]),
                qualifiers,
                refs,
                0.85 if verdict == "SUPPORTS" else 0.5,
                run,
                status,
                url,
            )
    result["run_id"] = run


def issuer_record(db, run, issuer):
    url = f"https://data.sec.gov/submissions/CIK{issuer['cik']}.json"
    key = issuer.get("wikidata")
    ident = o.entity(
        db,
        issuer["name"],
        "organization",
        [issuer["ticker"]] if issuer.get("ticker") else [],
        key,
        {"cik": issuer["cik"], "ticker": issuer.get("ticker", ""), "url": url},
        0.95,
        run,
        url,
        identity="sec:" + issuer["cik"],
    )
    o.attach(db, o.active_case(db), [ident], "primary")
    return ident


def save_issuer(run, issuer, facts=True):
    with o.store(True) as db:
        ident = issuer_record(db, run, issuer)
        case = o.active_case(db)
        for item in issuer.get("filings", []):
            filing = o.entity(
                db,
                item["form"] + " · " + issuer["name"] + " · " + item["date"],
                "document",
                properties={"filed": item["date"], "url": item["url"]},
                confidence=0.95,
                run_id=run,
                source_url=item["url"],
                identity="sec-filing:" + item["url"],
            )
            o.attach(db, case, [filing])
            o.relation(
                db,
                ident,
                filing,
                "filed",
                {"point": item["date"]},
                run_id=run,
                source_url=item["url"],
            )
        if facts:
            for fact in issuer.get("facts", []):
                source = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{issuer['cik']}.json"
                o.claim(
                    db,
                    run,
                    f"{issuer['name']} · {fact['metric']} · {fact['end']} · {fact['value']} USD",
                    "CONFIRMED",
                    [ident],
                    o.pack(fact),
                    source,
                    "sec",
                    title="Структурированная запись SEC XBRL",
                )
        if case and facts:
            from core.hypotheses import refresh

            refresh(db, case)
        return ident


def save_claims(run, items, ids=()):
    from core.hypotheses import refresh

    with o.store(True) as db:
        case_id = o.active_case(db)
        new_ids = [
            o.claim(
                db,
                run,
                item["claim"],
                item["status"],
                ids,
                item.get("quote", ""),
                item.get("url", ""),
                item.get("kind", "external"),
                item.get("title", ""),
            )
            for item in items
        ]
        if case_id:
            refresh(db, case_id)
    return new_ids


def save_documents(run, sources, snippets):
    with o.store(True) as db:
        case = o.active_case(db)
        if not case:
            return
        for key, (name, _) in sources.items():
            identity = "document:" + run + ":" + key
            ident = o.entity(
                db,
                name,
                "document",
                properties={"source_name": name},
                run_id=run,
                identity=identity,
            )
            o.attach(db, case, [ident])
            o.observation(db, ident, run, "atlas:document/" + run + "/" + key)
        for key, quote in snippets:
            name = sources[key][0]
            o.claim(
                db,
                run,
                "Фрагмент документа " + name,
                "UNKNOWN",
                ["document:" + run + ":" + key],
                quote,
                "atlas:document/" + run + "/" + key,
                "user",
                title=name,
            )
