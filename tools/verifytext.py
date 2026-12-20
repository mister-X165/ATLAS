import uuid

import httpx

from core.claims import assess_claim, save_evaluations
from core.evidence import page
from core.memory import query

TOOL = dict(
    name="verifytext",
    risk="execute_cmd",
    keys="проверь утверждение источник проверка доказательств",
    help="утверждение | HTTPS-адрес источника",
)


async def run(args):
    claim, sep, url = args.partition("|")
    claim = claim.strip()
    url = url.strip()
    if not sep or not claim or len(claim) > 500:
        raise ValueError(TOOL["help"])
    try:
        paragraphs = await page(url)
    except (httpx.HTTPError, ValueError):
        return (
            "Текст источника недоступен или адрес не поддерживается. Проверка не выполнена.\nИсточник: "
            + url
        )
    body = "\n".join(paragraphs)
    run_id = uuid.uuid4().hex
    query("create table if not exists sources(run_id,source_id,name,body)")
    query("insert into sources values(?,?,?,?)", run_id, "1", url, body)
    result = await assess_claim(claim, url, paragraphs)
    if result is None:
        from core.ontology_ingest import save_claims
        save_claims(run_id,[dict(claim=claim,url=url,status="UNKNOWN")])
        return (
            "Не удалось найти точную цитату и сопоставимые числа. Смысл утверждения не установлен.\nИсточник: "
            + url
        )
    save_evaluations(run_id, [result])
    status = {
        "SUPPORTS": "модель оценила как поддержанное цитатой",
        "CONTRADICTS": "модель обнаружила противоречие",
        "UNKNOWN": "модель не смогла установить соответствие",
    }[result["status"]]
    return (
        f"Утверждение: {claim}\nОценка: {status}. Это вероятностная оценка модели, проверьте контекст.\n"
        f"Дословный фрагмент: «{result['quote']}»\nИсточник: {url}\nИсследование: {run_id}"
    )
