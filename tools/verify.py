"""Verification of numerical claims against explicitly scoped SEC XBRL facts."""

import re
from decimal import Decimal, InvalidOperation

import httpx

from core.sec import lookup

TOOL = dict(
    name="verify",
    risk="execute_cmd",
    keys="проверь утверждение выручка прибыль sec",
    help="ТИКЕР | выручка или прибыль | год | значение в USD, например 281.724 млрд",
)


def amount(text):
    value = (
        text.strip()
        .lower()
        .replace(" ", "")
        .replace(",", ".")
        .replace("$", "")
        .replace("usd", "")
    )
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(млрд|млн|тыс|billion|million|b|m)?", value)
    if not match:
        raise ValueError("Формат числа: 281.724 млрд или 281724000000")
    factor = {
        None: 1,
        "млрд": 10**9,
        "billion": 10**9,
        "b": 10**9,
        "млн": 10**6,
        "million": 10**6,
        "m": 10**6,
        "тыс": 1000,
    }[match[2]]
    try:
        return Decimal(match[1]) * factor
    except InvalidOperation as error:
        raise ValueError("Некорректное число") from error


async def run(args):
    try:
        symbol, metric, year, value = [item.strip() for item in args.split("|")]
        if not re.fullmatch(r"[A-Za-z]{1,5}", symbol) or not re.fullmatch(
            r"20\d{2}", year
        ):
            raise ValueError()
        metric_key = metric.casefold()
        if metric_key in ("выручка", "revenue", "доход"):
            prefix = "revenue"
        elif metric_key in ("чистая прибыль", "прибыль", "net income"):
            prefix = "net income"
        else:
            raise ValueError("Поддерживаются выручка и чистая прибыль")
        claimed = amount(value)
    except (ValueError, TypeError) as error:
        raise ValueError(TOOL["help"]) from error
    try:
        record = await lookup(symbol.upper(), symbol.upper(), int(year))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        return "SEC временно недоступна или не вернула данные. Проверка не выполнена."
    if not record:
        return "Эмитент не найден или тикер не подтверждён SEC."
    facts = [
        fact for fact in record["facts"] if fact["metric"].casefold().startswith(prefix)
    ]
    if not facts:
        return f"SEC не вернула сопоставимый годовой показатель за {year}. Вывод сделать нельзя."
    fact = facts[0]
    observed = Decimal(str(fact["value"]))
    status = "СОВПАДАЕТ" if claimed == observed else "НЕ СОВПАДАЕТ"
    from uuid import uuid4
    from core.ontology_ingest import save_claims, save_issuer
    from core.ontology import pack
    run_id = uuid4().hex
    entity_id = save_issuer(run_id,record,facts=False)
    save_claims(run_id,[dict(claim=f"{record['name']} · {metric} · {year} · {claimed} USD",
        status="CONFIRMED" if claimed == observed else "CONTRADICTS",quote=pack(fact),
        url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{record['cik']}.json",kind="sec")],[entity_id])
    return (
        f"{status} · {record['name']} ({symbol.upper()})\n"
        f"Указано: {claimed:,.0f} USD · SEC: {observed:,.0f} USD\n"
        f"Показатель SEC: {fact['metric']} · период {fact['start']} — {fact['end']}\n"
        f"Подано {fact['filed']} · accession {fact['accession']}\n"
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{record['cik']}.json\n"
        "Сравнение выполнено с годовым значением SEC в USD. Номиналы с округлением могут отличаться."
    )
