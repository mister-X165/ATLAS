import asyncio
import re

import httpx

RELATIONS = {
    "P112": "основатель",
    "P169": "генеральный директор",
    "P127": "владелец",
    "P355": "дочерняя компания",
    "P749": "материнская организация",
    "P1830": "владеет",
}


async def get_graph(term):
    headers = {"User-Agent": "ATLAS/1.0 research"}
    async with httpx.AsyncClient(
        timeout=20, headers=headers, follow_redirects=True
    ) as c:
        candidates = []
        if not re.fullmatch(r"Q[1-9]\d*", term.strip().upper()):
            search = await c.get(
                "https://api.wikimedia.org/core/v1/wikidata/search/page",
                params={"q": term, "limit": 5},
            )
            search.raise_for_status()
            candidates = search.json().get("pages", [])
        else:
            candidates = [{"key": term.strip().upper()}]
        if not candidates:
            return {"nodes": [], "edges": [], "candidates": []}
        if len(candidates) > 1 and not term.upper().startswith("Q"):
            choices = [
                {"id": p["key"], "description": p.get("excerpt", "")}
                for p in candidates
            ]
        else:
            choices = []
        key = candidates[0]["key"]
        response = await c.get(
            f"https://www.wikidata.org/wiki/Special:EntityData/{key}.json"
        )
        response.raise_for_status()
        entity = response.json()["entities"][key]
        website = next(
            (
                c.get("mainsnak", {}).get("datavalue", {}).get("value", "")
                for c in entity.get("claims", {}).get("P856", [])
                if c.get("mainsnak", {})
                .get("datavalue", {})
                .get("value", "")
                .startswith("https://")
            ),
            "",
        )

        def label(e):
            return (
                e.get("labels", {})
                .get("ru", e.get("labels", {}).get("en", {}))
                .get("value", e["id"])
            )

        def variants(e):
            values = [
                v["value"] for k, v in e.get("labels", {}).items() if k in ("ru", "en")
            ]
            values += [
                v["value"]
                for lang in ("ru", "en")
                for v in e.get("aliases", {}).get(lang, [])[:5]
            ]
            return list(dict.fromkeys(values))

        edges = []
        for prop, relation in RELATIONS.items():
            for claim in entity.get("claims", {}).get(prop, []):
                refs = claim.get("references", [])
                try:
                    target = claim["mainsnak"]["datavalue"]["value"]["id"]
                except (KeyError, TypeError):
                    continue
                if not refs or claim.get("rank") == "deprecated":
                    continue
                sources = []
                for ref in refs:
                    for snak in ref.get("snaks", {}).get("P854", []):
                        url = snak.get("datavalue", {}).get("value", "")
                        if url.startswith("https://"):
                            sources.append(url)
                edges.append(
                    dict(
                        source=key,
                        target=target,
                        relation=relation,
                        statement="https://www.wikidata.org/wiki/" + key + "#" + prop,
                        references=sources,
                        property=prop,
                        qualifiers={
                            name: [
                                snak.get("datavalue", {})
                                .get("value", {})
                                .get("time", "")
                                for snak in claim.get("qualifiers", {}).get(key, [])
                                if isinstance(
                                    snak.get("datavalue", {}).get("value"), dict
                                )
                            ]
                            for name, key in (
                                ("start", "P580"),
                                ("end", "P582"),
                                ("point", "P585"),
                            )
                        },
                    )
                )
        ids = list(dict.fromkeys(e["target"] for e in edges))[:20]

        def entity_type(record):
            instances = {
                claim.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                for claim in record.get("claims", {}).get("P31", [])
                if isinstance(claim.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
            }
            if "Q5" in instances:
                return "person"
            if instances & {"Q783794","Q4830453","Q43229","Q6881511","Q163740","Q167037"}:
                return "organization"
            return None

        async def entity_info(identifier):
            try:
                res = await c.get(
                    f"https://www.wikidata.org/wiki/Special:EntityData/{identifier}.json"
                )
                res.raise_for_status()
                e = res.json()["entities"][identifier]
                return dict(
                    id=identifier,
                    label=label(e),
                    url="https://www.wikidata.org/wiki/" + identifier,
                    aliases=variants(e),
                    type=entity_type(e),
                    label_en=e.get("labels", {}).get("en", {}).get("value", label(e)),
                )
            except (httpx.HTTPError, KeyError):
                return dict(
                    id=identifier,
                    label=identifier,
                    url="https://www.wikidata.org/wiki/" + identifier,
                )

        nodes = [
            dict(
                id=key,
                label=label(entity),
                url="https://www.wikidata.org/wiki/" + key,
                aliases=variants(entity),
                label_en=entity.get("labels", {})
                .get("en", {})
                .get("value", label(entity)),
            )
        ] + await asyncio.gather(*(entity_info(i) for i in ids))
        names = {node["id"]: node["label"] for node in nodes}
        english_names = {
            node["id"]: node.get("label_en", node["label"]) for node in nodes
        }
        aliases = {node["id"]: node.get("aliases", [node["label"]]) for node in nodes}
        for value in list(aliases[key]):
            short = re.sub(
                r"\s+(?:incorporated|inc\.?|corporation|corp\.?|ltd\.?|limited)$",
                "",
                value,
                flags=re.I,
            )
            if len(short) >= 4 and short != value:
                aliases[key].append(short)

        source_tasks = {}
        source_limit = asyncio.Semaphore(6)

        async def load_source(url):
            from core.evidence import page

            async with source_limit:
                return await page(url)

        async def inspect_source(edge):
            if not edge["references"]:
                return ("URL источника отсутствует в записи Wikidata", "", "")
            from core.evidence import evidence

            accessible = False
            for url in edge["references"][:2]:
                try:
                    if url not in source_tasks:
                        source_tasks[url] = asyncio.create_task(load_source(url))
                    paragraphs = await source_tasks[url]
                    accessible = True
                    excerpt = evidence(
                        paragraphs,
                        aliases.get(edge["source"], []),
                        aliases.get(edge["target"], []),
                        edge["property"],
                    )
                    if excerpt:
                        return (
                            "Найдено текстовое свидетельство; проверьте контекст и дату",
                            excerpt,
                            url,
                        )
                except (httpx.HTTPError, ValueError, OSError, LookupError):
                    continue
            return (
                "В доступных источниках свидетельство связи не найдено"
                if accessible
                else "Источники недоступны для проверки",
                "",
                "",
            )

        checked = await asyncio.gather(*(inspect_source(edge) for edge in edges[:12]))
        for index, edge in enumerate(edges):
            edge["verification"], edge["evidence"], edge["evidence_url"] = (
                checked[index]
                if index < len(checked)
                else ("Источник не проверялся", "", "")
            )
            edge["source_name"] = names.get(edge["source"], edge["source"])
            edge["target_name"] = names.get(edge["target"], edge["target"])
            ends = edge["qualifiers"].get("end", [])
            edge["temporal_status"] = (
                "Указано окончание: " + ", ".join(ends)
                if ends
                else "Актуальность связи не установлена"
            )
            edge["semantic_source"] = english_names.get(edge["source"], edge["source"])
            edge["semantic_target"] = english_names.get(edge["target"], edge["target"])
            from core.discovery import clean_host, first_party

            url = edge["evidence_url"] or (
                edge["references"][0] if edge["references"] else ""
            )
            host = clean_host(url)
            edge["source_kind"] = (
                "домен сайта, указанного в Wikidata"
                if website and first_party(url, website)
                else "государственный регулятор"
                if host == "sec.gov" or host.endswith(".sec.gov")
                else "внешний источник"
                if url
                else "прямой источник не указан"
            )
        from core.claims import verify_relations

        try:
            judgments = await asyncio.wait_for(verify_relations(edges), timeout=100)
        except (asyncio.TimeoutError, httpx.HTTPError, ValueError, KeyError):
            judgments = {}
        for index, edge in enumerate(edges):
            edge["semantic_status"] = judgments.get(index, "UNKNOWN")
        result = dict(
            nodes=nodes,
            edges=[e for e in edges if e["target"] in ids],
            candidates=choices,
        )
        from core.ontology_ingest import save_graph

        save_graph(result)
        return result
