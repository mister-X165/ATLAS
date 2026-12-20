import asyncio
import json
import re
import uuid

import httpx

from core.claims import check_evidence, judge, save_evaluations, verify_claims
from core.discovery import best_passage, clean_host, discover
from core.memory import query

TOOL = dict(
    name="investigate",
    risk="execute_cmd",
    keys="ситуация рынок акций компания исследуй связи заинтересован",
    help="название компании, тикер и вопрос, например Microsoft MSFT выручка 2025",
)

IGNORE = {
    "SEC",
    "CEO",
    "CFO",
    "USD",
    "NYSE",
    "NASDAQ",
    "IPO",
    "ETF",
    "LLC",
    "INC",
    "CORP",
    "THE",
    "AND",
    "USA",
}


def parse_request(text):
    symbols = [
        word
        for word in re.findall(r"(?<![A-Za-z])[A-Z]{2,5}(?![A-Za-z])", text)
        if word not in IGNORE
    ]
    symbol = symbols[0] if symbols else ""
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", text)
    year = int(year_match.group()) if year_match else None
    company = text.split(symbol)[0] if symbol else text
    company = re.sub(
        r"(?i)\b(?:ситуация|рынке?|акци[йи]|компании|компания|компанию|по|на|за|для|какая|какова|найди|оцени|исследуй|проверь|показатели|отчетность|отчётность|выручка|прибыль|связи|люди|и|о|об|the|stock|market|share|financial|annual|report|revenue|income|investor|relations|analysis)\b",
        " ",
        company,
    )
    company = re.sub(
        r"\b(?:19|20)\d{2}\b|\b(?:год|года|году|годы)\b", " ", company, flags=re.I
    )
    company = re.sub(r"[?.,:;()]+", " ", company)
    company = " ".join(company.split()).strip()
    return symbol, company or symbol, year


def source_kind(source):
    host = clean_host(source["url"])
    if host == "sec.gov" or host.endswith(".sec.gov"):
        return "SEC"
    if source["primary"]:
        return "домен сайта компании по Wikidata"
    return "внешний источник"


def save_sources(run_id, question, sources):
    query("create table if not exists sources(run_id,source_id,name,body)")
    query(
        "create table if not exists research_runs(run_id text primary key, question text,created text default current_timestamp)"
    )
    query(
        "create table if not exists research_source_metadata(run_id,source_id,title,source_type)"
    )
    query("insert into research_runs(run_id,question) values(?,?)", run_id, question)
    for index, source in enumerate(sources, 1):
        query(
            "insert into sources values(?,?,?,?)",
            run_id,
            str(index),
            source["url"],
            source["body"],
        )
        query(
            "insert into research_source_metadata values(?,?,?,?)",
            run_id,
            str(index),
            source["title"],
            source_kind(source),
        )


async def run(args):
    if not args.strip():
        raise ValueError(TOOL["help"])
    urls = re.findall(r"https://[^\s<>]+", args)
    question = re.sub(r"https://[^\s<>]+", " ", args).strip()
    symbol, company, year = parse_request(question)
    quarterly = bool(re.search(r"\bq[1-4]\b|квартал|quarter", question, re.I))
    if not company:
        return "Укажите название компании и, если возможно, биржевой тикер."
    result = []
    from core.sec import lookup

    issuer = None
    try:
        issuer = await lookup(symbol, company, year)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        result.append("SEC недоступна или не вернула сопоставимые сведения.")
    if issuer:
        symbol = issuer["ticker"]
        company = issuer["name"]
        result.append(
            f"Эмитент подтверждён SEC · {company} ({symbol}) · CIK {issuer['cik']}"
        )
        if symbol:
            from tools.quote import run as quote

            result.append(await quote(symbol))
        if issuer["facts"] and not quarterly:
            lines = ["Годовые показатели из первичного набора SEC XBRL (USD)"]
            for fact in issuer["facts"]:
                lines.append(
                    f"• {fact['metric']}: {fact['value']:,} USD · {fact['start']} — {fact['end']} · подано {fact['filed']} · accession {fact['accession']}"
                )
            lines.append(
                f"Источник: https://data.sec.gov/api/xbrl/companyfacts/CIK{issuer['cik']}.json"
            )
            result.append("\n".join(lines))
        elif quarterly:
            result.append(
                "Проверка квартальных показателей пока не поддерживается; годовые суммы не подставлены."
            )
        elif year:
            result.append(f"Сопоставимых годовых показателей SEC за {year} не найдено.")
        if issuer["filings"]:
            result.append(
                "Последние поданные отчёты SEC\n"
                + "\n".join(
                    f"• {item['form']} · {item['date']} · {item['url']}"
                    for item in issuer["filings"][:5]
                )
            )
        if issuer.get("requested_annual"):
            annual = issuer["requested_annual"]
            result.append(
                f"Годовой отчёт, поданный в {year}: {annual['form']} · {annual['date']} · {annual['url']}"
            )
    else:
        result.append(
            "Идентификация эмитента через SEC не подтверждена. Уточните название и тикер."
        )
    relation_question = re.search(
        r"связ|основат|основал|руковод|директор|владел|акцион|founder|shareholder|ownership|leadership",
        args,
        re.I,
    )
    if issuer and relation_question:
        try:
            from core.graph import get_graph

            graph = await get_graph(issuer["wikidata"])
            relations = [edge for edge in graph["edges"] if edge.get("evidence")][:6]
            if relations:
                labels = {
                    "SUPPORTS": "модель сочла фрагмент поддерживающим",
                    "CONTRADICTS": "модель обнаружила противоречие",
                    "UNKNOWN": "соответствие не установлено",
                }
                result.append(
                    "Связи из Wikidata с текстовыми свидетельствами\n"
                    + "\n".join(
                        f"• {edge['relation']} → {edge['target_name']} · {labels.get(edge['semantic_status'], labels['UNKNOWN'])} · {edge['source_kind']}\n"
                        f"  «{edge['evidence']}»\n  {edge['evidence_url']}\n"
                        f"  Период: {edge['qualifiers'] if any(edge['qualifiers'].values()) else 'не указан'}"
                        for edge in relations
                    )
                )
            else:
                result.append("Для связей не найдено доступных текстовых свидетельств.")
        except (httpx.HTTPError, ValueError, KeyError, asyncio.TimeoutError):
            result.append("Проверка связей временно недоступна.")
    try:
        sources = await discover(
            company,
            symbol,
            issuer.get("website", "") if issuer else "",
            year,
            question,
            urls,
        )
    except (httpx.HTTPError, ValueError, KeyError):
        sources = []
    run_id = uuid.uuid4().hex
    save_sources(run_id, args, sources)
    from core.ontology_ingest import save_issuer

    entity_id = save_issuer(run_id, issuer, facts=not quarterly) if issuer else None
    if issuer:
        query(
            "create table if not exists research_primary_facts(run_id,source_url,record)"
        )
        for fact in issuer["facts"]:
            query(
                "insert into research_primary_facts values(?,?,?)",
                run_id,
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{issuer['cik']}.json",
                json.dumps(fact, ensure_ascii=False),
            )
    if not sources:
        result.append(
            "Подходящие текстовые страницы по вопросу не найдены. Для других утверждений доказательств недостаточно."
        )
        result.append(
            f"Исследование {run_id}. Сведения об источниках сохранены в локальной базе."
        )
        return "\n\n".join(result)
    evaluated = await verify_claims(args, sources)
    passages = [(source, best_passage(source, company, year)) for source in sources[:5]]
    if not evaluated and re.search(
        r"выруч|доход|revenue|финанс|financial|отч[её]т|report", question, re.I
    ):
        for index, (source, text) in enumerate(passages, 1):
            period = re.search(
                r"\bfiscal\s+(20\d{2})\s+(first|second|third|fourth)\s+quarter\b",
                text,
                re.I,
            )
            amount = re.search(
                r"\bquarterly revenue of\s+(\$[\d,.]+\s+(?:billion|million))\b",
                text,
                re.I,
            )
            if not period or not amount:
                continue
            claim = f"The company reported {amount.group(1)} in quarterly revenue for its fiscal {period.group(1)} {period.group(2)} quarter."
            item = check_evidence(
                {"claim": claim, "source": index, "quote": text}, sources
            )
            if item:
                item["status"] = await judge(claim, text)
                evaluated.append(item)
                break
    excerpts = [
        f"• {source_kind(source)}\n  «{text}»\n  {source['url']}"
        for source, text in passages
        if text
    ]
    if excerpts:
        result.append("Дословные выдержки из страниц\n" + "\n".join(excerpts))
    lines = []
    for claim in evaluated:
        status = {
            "SUPPORTS": "модель сочла фрагмент поддерживающим",
            "CONTRADICTS": "модель обнаружила противоречие",
            "UNKNOWN": "смысл не установлен",
        }[claim["status"]]
        label = source_kind(sources[claim["source"] - 1])
        lines.append(
            f"• {claim['claim']}\n  Оценка: {status} · {label}\n  «{claim['quote']}»\n  {claim['url']}"
        )
    save_evaluations(run_id, evaluated, [entity_id] if entity_id else [], sources)
    result.append(
        ("Проверка фрагментов\n" + "\n".join(lines))
        if lines
        else "Модель не извлекла утверждений с дословно подтверждёнными фрагментами. Доказательств недостаточно."
    )
    result.append(
        "Источники, прошедшие фильтр релевантности\n"
        + "\n".join(f"• {s['title']} · {source_kind(s)}\n  {s['url']}" for s in sources)
    )
    result.append(
        f"Исследование {run_id}. Вывод модели о смысле является оценкой, а не доказательством. Сверяйте оригинал и период."
    )
    return "\n\n".join(result)
