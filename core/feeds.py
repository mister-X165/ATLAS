"""Read-only public sources with bounded fetches, cache and explicit stale state."""
import asyncio
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

from core.geodata import coordinates
from core.memory import query

SOURCES={"ТАСС":"https://tass.ru/rss/v2.xml","BBC":"https://feeds.bbci.co.uk/news/world/rss.xml","USGS":"https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"}
locks={source:asyncio.Lock() for source in SOURCES}
query("create table if not exists feeds(source text primary key, updated real, body text)")
def secure_url(value):
    try:
        url=urlsplit(value or "")
        if url.scheme=="https" and url.hostname and not url.username:return value
    except ValueError:pass
    return ""

def articles(raw,source):
    if b"<!ENTITY" in raw.upper():raise ValueError("XML")
    result=[]
    seen=set()
    for item in ET.fromstring(raw).findall("./channel/item"):
        title=(item.findtext("title") or "").strip()
        link=secure_url(item.findtext("link"))
        if not link or link in seen or not title:continue
        seen.add(link)
        try:stamp=parsedate_to_datetime(item.findtext("pubDate") or "").timestamp()
        except (TypeError,ValueError,OverflowError):stamp=None
        description = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
        description = re.sub(r"\s+", " ", html.unescape(description)).strip()[:1500]
        photo=item.find("enclosure")
        image=secure_url(photo.get("url")) if photo is not None and photo.get("type","").startswith("image/") else ""
        if not image:
            namespace = {"media":"http://search.yahoo.com/mrss/"}
            for entry in item.findall(".//media:thumbnail",namespace) + item.findall(".//media:content",namespace):
                if entry.tag.endswith("thumbnail") or entry.get("medium")=="image" or entry.get("type","").startswith("image/"):
                    image=secure_url(entry.get("url"))
                    if image:
                        break
        result.append(dict(title=title[:500],url=link,source=source,stamp=stamp,image=image,category=(item.findtext("category") or "")[:70],description=description))
        if len(result)==70:break
    return result

def quakes(raw):
    events=[]
    for feature in json.loads(raw)["features"][:800]:
        data=feature["properties"]
        if data.get("mag") is None:continue
        x,y,z=feature["geometry"]["coordinates"][:3]
        lon,lat=coordinates(x,y)
        events.append(dict(lon=lon,lat=lat,depth=z,mag=data["mag"],title=data["title"],stamp=data["time"]/1000,source="USGS",url=secure_url(data.get("url"))))
    return events

async def load(source,refresh=False,offline=False):
    async with locks[source]:
        cache=query("select updated,body from feeds where source=?",source)
        previous,items=(cache[0][0],json.loads(cache[0][1])) if cache else (0,[])
        if offline or time.time()-previous<(30 if refresh else 240):
            return dict(source=source,updated=previous,items=items,stale=offline or time.time()-previous>600)
        try:
            async with httpx.AsyncClient(timeout=12,follow_redirects=True) as client:
                async with client.stream("GET",SOURCES[source]) as response:
                    response.raise_for_status()
                    raw=bytearray()
                    async for chunk in response.aiter_bytes(65536):
                        raw.extend(chunk)
                        if len(raw)>4000000:raise ValueError("feed size")
            items=quakes(raw) if source=="USGS" else articles(raw,source)
            if not items and source!="USGS":raise ValueError("empty feed")
            stamp=time.time()
            query("insert or replace into feeds values(?,?,?)",source,stamp,json.dumps(items,ensure_ascii=False))
            return dict(source=source,updated=stamp,items=items,stale=False)
        except (httpx.HTTPError,ET.ParseError,KeyError,ValueError,TypeError,IndexError):
            return dict(source=source,updated=previous,items=json.loads(cache[0][1]) if cache else [],stale=True)

async def snapshot(refresh=False,offline=False):
    feeds = await asyncio.gather(*(load(name,refresh,offline) for name in SOURCES))
    from core.geoindex import annotate, DB
    for feed in feeds:
        if feed["source"] != "USGS":
            try:
                await asyncio.to_thread(annotate, feed["items"])
                feed["geotag_status"] = "ready" if DB.is_file() else "missing"
            except (OSError, __import__("sqlite3").Error):
                feed["geotag_status"] = "error"
    return feeds
