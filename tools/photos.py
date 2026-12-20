"""Parallel public image discovery. Source pages retain attribution and licence information."""
import asyncio
import re
from urllib.parse import quote, urlsplit

import httpx

TOOL = dict(name="photos", risk="execute_cmd", keys="фото фотографи изображения новост",
            help="тема поиска изображений по открытым источникам")
HEADERS={"User-Agent":"ATLAS-Research/1.0 (personal image search)"}

def safe(url):
    try:
        parsed=urlsplit(url or "")
        if parsed.scheme=="https" and parsed.hostname and not parsed.username:return url
    except ValueError:pass
    return ""

async def commons(client, term):
    response=await client.get("https://api.wikimedia.org/core/v1/commons/search/page",
        params={"q":term+" filetype:bitmap","limit":20},headers={"User-Agent":"curl/8.0"})
    response.raise_for_status()
    rows=[]
    for item in response.json().get("pages",[]):
        if not item.get("key","").startswith("File:"):continue
        thumb=safe((item.get("thumbnail") or {}).get("url",""))
        rows.append(dict(title=item["title"],url="https://commons.wikimedia.org/wiki/"+quote(item["key"],safe=":"),
                         image=thumb,thumbnail=thumb,provider="Wikimedia Commons",creator="",license="Условия на странице файла",license_url=""))
    return rows

async def openverse(client,term):
    response=await client.get("https://api.openverse.org/v1/images/",params={"q":term,"page_size":20})
    response.raise_for_status()
    rows=[]
    for item in response.json().get("results",[]):
        url=safe(item.get("foreign_landing_url"))
        image=safe(item.get("url"))
        if not url:continue
        license_name=str(item.get("license") or "").upper()
        rows.append(dict(title=str(item.get("title") or "Изображение")[:250],url=url,image=image,
                         thumbnail=safe(item.get("thumbnail")),provider="Openverse · "+str(item.get("provider") or item.get("source") or ""),
                         creator=str(item.get("creator") or "")[:150],license=(license_name+" "+str(item.get("license_version") or "")).strip(),
                         license_url=safe(item.get("license_url"))))
    return rows

async def nasa(client,term):
    response=await client.get("https://images-api.nasa.gov/search",params={"q":term,"media_type":"image","page_size":20})
    response.raise_for_status()
    rows=[]
    for item in response.json().get("collection",{}).get("items",[]):
        data=(item.get("data") or [{}])[0]
        identifier=str(data.get("nasa_id") or "")
        if not re.fullmatch(r"[\w.-]{1,100}",identifier):continue
        previews=[safe(link.get("href")) for link in item.get("links",[]) if link.get("render")=="image"]
        thumb=next((v for v in previews if v),"")
        rows.append(dict(title=str(data.get("title") or identifier)[:250],
                         url="https://images.nasa.gov/details/"+quote(identifier),image=thumb,thumbnail=thumb,
                         provider="NASA Image and Video Library",creator=str(data.get("secondary_creator") or data.get("center") or "")[:150],
                         license="Проверьте условия использования NASA",license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/"))
    return rows

async def find_detailed(args):
    term=" ".join(args.split()).strip()[:180]
    if not term:raise ValueError(TOOL["help"])
    async with httpx.AsyncClient(timeout=18,headers=HEADERS,follow_redirects=False) as client:
        names=["Wikimedia Commons","Openverse","NASA"]
        results=await asyncio.gather(*(fn(client,term) for fn in (commons,openverse,nasa)),return_exceptions=True)
    all_items=[]
    status={}
    seen=set()
    for name,result in zip(names,results):
        if isinstance(result,Exception):
            status[name]={"ok":False,"count":0}
            continue
        status[name]={"ok":True,"count":len(result)}
        for item in result:
            key=(item.get("image") or item["url"]).split("?")[0].casefold()
            if key in seen:continue
            seen.add(key)
            all_items.append(item)
    return {"items":all_items[:60],"sources":status,"query":term}

async def find(args):
    return (await find_detailed(args))["items"]

async def run(args):
    result=await find_detailed(args)
    lines=[f"{item['title']} · {item['provider']} · {item['creator']} · {item['license']}\n{item['url']}" for item in result["items"]]
    states=", ".join(f"{name}: {s['count'] if s['ok'] else 'недоступен'}" for name,s in result["sources"].items())
    return "\n\n".join(lines) + "\n\nИсточники: "+states if lines else "Изображения не найдены. "+states
