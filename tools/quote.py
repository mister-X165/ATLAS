import os
import re
from datetime import datetime, timezone

import httpx

TOOL = dict(
    name="quote",
    risk="execute_cmd",
    keys="котировк тикер цен акци",
    help="биржевой символ Yahoo Finance, например AAPL или SBER.ME",
)


async def run(args):
    symbol = args.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^=-]{1,20}", symbol):
        raise ValueError(TOOL["help"])
    async with httpx.AsyncClient(
        timeout=15, headers={"User-Agent": "Mozilla/5.0 ATLAS personal research"}
    ) as client:
        try:
            response = await client.get(
                "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol,
                params={"interval": "1d", "range": "1d"},
            )
            response.raise_for_status()
            result = response.json()["chart"]["result"][0]
            meta = result["meta"]
            price = meta["regularMarketPrice"]
            stamp = datetime.fromtimestamp(
                meta["regularMarketTime"], timezone.utc
            ).isoformat()
            return f"{meta['symbol']} · {price} {meta.get('currency', 'валюта неизвестна')} · {stamp} · {meta.get('exchangeName', '')}\nИсточник Yahoo Finance https://finance.yahoo.com/quote/{symbol}/\nДанные могут поступать с задержкой. Это последняя доступная цена, не обязательно текущая сделка."
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            key = os.getenv("FINNHUB_KEY")
            if not key:
                return "Котировка недоступна. Провайдер не ответил. Для резервного канала можно указать FINNHUB_KEY."
            try:
                response = await client.get(
                    "https://finnhub.io/api/v1/quote",
                    params={"symbol": symbol, "token": key},
                )
                response.raise_for_status()
                data = response.json()
                if not data.get("t") or not data.get("c"):
                    return "Котировка недоступна. Проверьте тикер и биржу."
                stamp = datetime.fromtimestamp(data["t"], timezone.utc).isoformat()
                return f"{symbol} · {data['c']} · {stamp}\nИсточник Finnhub https://finnhub.io/quote/{symbol}\nВалюту и задержку проверьте у провайдера."
            except (httpx.HTTPError, ValueError, KeyError):
                return "Котировка недоступна у обоих провайдеров."
