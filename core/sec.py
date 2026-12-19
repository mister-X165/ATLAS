import os
import re
from urllib.parse import urlsplit

import httpx

USER_AGENT = os.getenv("SEC_USER_AGENT") or "ATLAS personal research assistant"


async def lookup(symbol, company_name, year=None):
    async with httpx.AsyncClient(
        timeout=20, headers={"User-Agent": "ATLAS/1.0 research"}, follow_redirects=True
    ) as client:
        if company_name.strip().upper() == symbol.upper():
            try:
                quote = await client.get(
                    "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol,
                    params={"interval": "1d", "range": "1d"},
                    headers={"User-Agent": "Mozilla/5.0 ATLAS personal research"},
                )
                quote.raise_for_status()
                metadata = quote.json()["chart"]["result"][0]["meta"]
                company_name = (
                    metadata.get("longName")
                    or metadata.get("shortName")
                    or company_name
                )
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
                pass
        search = await client.get(
            "https://api.wikimedia.org/core/v1/wikidata/search/page",
            params={"q": company_name, "limit": 5},
        )
        search.raise_for_status()
        candidates = search.json().get("pages", [])
        for candidate in candidates:
            key = candidate["key"]
            if not re.fullmatch(r"Q\d+", key):
                continue
            entity = await client.get(
                f"https://www.wikidata.org/wiki/Special:EntityData/{key}.json"
            )
            entity.raise_for_status()
            data = entity.json()["entities"][key]
            if not symbol or company_name.strip().upper() != symbol.upper():

                def normalized(value):
                    return re.sub(
                        r"[^\w]",
                        "",
                        re.sub(
                            r"\b(?:incorporated|inc|corporation|corp|company|co|ltd|limited|plc)\b",
                            "",
                            value.casefold(),
                        ),
                    )

                names = [v.get("value", "") for v in data.get("labels", {}).values()]
                names += [
                    v.get("value", "")
                    for lang in ("ru", "en")
                    for v in data.get("aliases", {}).get(lang, [])
                ]
                if not any(
                    normalized(company_name) == normalized(name) for name in names
                ):
                    continue
            claims = data.get("claims", {}).get("P5531", [])
            if not claims:
                continue
            cik = str(claims[0]["mainsnak"]["datavalue"]["value"]).zfill(10)
            doc = await client.get(
                f"https://data.sec.gov/submissions/CIK{cik}.json",
                headers={"User-Agent": USER_AGENT},
            )
            doc.raise_for_status()
            document = doc.json()
            if symbol and symbol.upper() not in [
                t.upper() for t in document.get("tickers", [])
            ]:
                continue
            recent = document["filings"]["recent"]
            filings = []
            annual = None
            for i, form in enumerate(recent["form"]):
                if form not in ("10-K", "10-Q", "8-K", "20-F", "6-K"):
                    continue
                accession = recent["accessionNumber"][i].replace("-", "")
                path = recent["primaryDocument"][i]
                filing = dict(
                    form=form,
                    date=recent["filingDate"][i],
                    url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{path}",
                )
                if len(filings) < 6:
                    filings.append(filing)
                if (
                    year
                    and form in ("10-K", "20-F")
                    and filing["date"].startswith(str(year))
                ):
                    annual = filing
                if len(filings) >= 6 and (year is None or annual):
                    break
            facts = []
            try:
                response = await client.get(
                    f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                    headers={"User-Agent": USER_AGENT},
                )
                response.raise_for_status()
                metrics = response.json().get("facts", {}).get("us-gaap", {})
                for metric in (
                    "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "Revenues",
                    "NetIncomeLoss",
                ):
                    if metric not in metrics:
                        continue
                    records = [
                        v
                        for v in metrics[metric].get("units", {}).get("USD", [])
                        if v.get("form") == "10-K"
                        and v.get("fp") == "FY"
                        and (year is None or v.get("end", "").startswith(str(year)))
                        and v.get("start")
                        and v.get("end")
                    ]
                    from datetime import date

                    records = [
                        v
                        for v in records
                        if 330
                        <= (
                            date.fromisoformat(v["end"])
                            - date.fromisoformat(v["start"])
                        ).days
                        <= 380
                    ]
                    if records:
                        value = max(
                            records,
                            key=lambda x: (x.get("end", ""), x.get("filed", "")),
                        )
                        facts.append(
                            dict(
                                metric=metrics[metric].get("label", metric),
                                value=value["val"],
                                end=value["end"],
                                start=value["start"],
                                filed=value["filed"],
                                accession=value.get("accn", ""),
                            )
                        )
                        if (
                            metric
                            == "RevenueFromContractWithCustomerExcludingAssessedTax"
                        ):
                            metrics.pop("Revenues", None)
            except (httpx.HTTPError, ValueError, KeyError):
                pass
            return dict(
                website=min(
                    (
                        x.get("mainsnak", {}).get("datavalue", {}).get("value", "")
                        for x in data.get("claims", {}).get("P856", [])
                        if x.get("rank") != "deprecated"
                        and x.get("mainsnak", {})
                        .get("datavalue", {})
                        .get("value", "")
                        .startswith("https://")
                    ),
                    key=lambda url: (len(urlsplit(url).path.strip("/")), len(url)),
                    default="",
                ),
                wikidata=key,
                name=document["name"],
                ticker=symbol or (document.get("tickers") or [""])[0],
                cik=cik,
                filings=filings,
                requested_annual=annual,
                facts=facts,
            )
    return None
