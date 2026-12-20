"""Additional catalog and general web image providers."""

import asyncio
import json
import os
import re

from urllib.parse import quote

RIGHTS = "Проверьте условия на странице источника"


def first(value):
    return (
        value[0]
        if isinstance(value, list) and value
        else value
        if isinstance(value, str)
        else ""
    )


def record(
    safe,
    provider,
    title,
    url,
    image="",
    thumbnail="",
    creator="",
    license=RIGHTS,
    license_url="",
):
    url, image, thumbnail = safe(url), safe(image), safe(thumbnail)
    if not url or not (image or thumbnail):
        return None
    return {
        "title": str(title or "Изображение")[:250],
        "url": url,
        "image": image or thumbnail,
        "thumbnail": thumbnail or image,
        "provider": provider,
        "creator": str(creator or "")[:180],
        "license": str(license or RIGHTS)[:180],
        "license_url": safe(license_url),
    }


async def library_of_congress(client, term, safe):
    response = await client.get(
        "https://www.loc.gov/photos/",
        params={"fo": "json", "q": term, "c": 14, "at": "results"},
    )
    response.raise_for_status()
    for item in response.json().get("results", []):
        if not isinstance(item.get("partof"), list) or item.get("access_restricted"):
            continue
        previews = [
            safe("https:" + v if v.startswith("//") else v)
            for v in item.get("image_url", [])
            if isinstance(v, str)
        ]
        previews = [url for url in previews if url]
        if previews:
            yield record(
                safe,
                "Library of Congress",
                item.get("title"),
                item.get("id") or item.get("url"),
                previews[-1],
                previews[0],
                first(item.get("contributor")),
            )


async def chicago(client, term, safe):
    query = {
        "q": term,
        "query": {"term": {"is_public_domain": True}},
        "limit": 14,
        "fields": ["id", "title", "artist_title", "image_id", "is_public_domain"],
    }
    response = await client.get(
        "https://api.artic.edu/api/v1/artworks/search",
        params={"params": json.dumps(query)},
    )
    response.raise_for_status()
    for item in response.json().get("data", []):
        image = item.get("image_id") or ""
        ident = item.get("id")
        if (
            item.get("is_public_domain") is not True
            or not re.fullmatch(r"[A-Fa-f0-9-]{36}", image)
            or type(ident) is not int
        ):
            continue
        iiif = "https://www.artic.edu/iiif/2/" + image
        yield record(
            safe,
            "Art Institute of Chicago",
            item.get("title"),
            f"https://www.artic.edu/artworks/{ident}",
            iiif + "/full/843,/0/default.jpg",
            iiif + "/full/240,/0/default.jpg",
            item.get("artist_title"),
            "Public domain по данным музея",
            "https://www.artic.edu/open-access/open-access-images",
        )


async def europeana(client, term, safe):
    response = await client.get(
        "https://api.europeana.eu/record/v2/search.json",
        headers={"X-Api-Key": os.environ["EUROPEANA_API_KEY"]},
        params={"query": term, "qf": "TYPE:IMAGE", "thumbnail": "true", "rows": 14},
    )
    response.raise_for_status()
    for item in response.json().get("items", []):
        ident = item.get("id") or ""
        if not ident.startswith("/"):
            continue
        rights = first(item.get("rights"))
        yield record(
            safe,
            "Europeana",
            first(item.get("title")),
            "https://www.europeana.eu/en/item" + quote(ident, safe="/"),
            thumbnail=first(item.get("edmPreview")),
            creator=first(item.get("dcCreator")),
            license=rights or RIGHTS,
            license_url=rights,
        )


async def brave(client, term, safe):
    response = await client.get(
        "https://api.search.brave.com/res/v1/images/search",
        headers={"X-Subscription-Token": os.environ["BRAVE_SEARCH_API_KEY"]},
        params={
            "q": " ".join(term.split()[:50]),
            "count": 18,
            "country": "ALL",
            "safesearch": "strict",
            "search_lang": "ru" if re.search(r"[а-яё]", term, re.I) else "en",
        },
    )
    response.raise_for_status()
    for item in response.json().get("results", []):
        yield record(
            safe,
            "Brave Images",
            item.get("title"),
            item.get("url"),
            thumbnail=(item.get("thumbnail") or {}).get("src"),
        )


async def met(client, term, safe):
    endpoint = "https://collectionapi.metmuseum.org/public/collection/"
    search = await client.get(
        endpoint + "v1.1/search", params={"q": term, "hasImages": "true", "limit": 10}
    )
    search.raise_for_status()
    found = search.json()

    async def object_record(ident):
        response = await client.get(endpoint + f"v1/objects/{ident}")
        response.raise_for_status()
        item = response.json()
        if item.get("isPublicDomain") is not True:
            return None
        return record(
            safe,
            "The Metropolitan Museum of Art",
            item.get("title"),
            item.get("objectURL"),
            item.get("primaryImage"),
            item.get("primaryImageSmall"),
            item.get("artistDisplayName"),
            "CC0 по данным The Met",
            "https://www.metmuseum.org/about-the-met/policies-and-documents/open-access",
        )

    ids = found.get("objectIDs") or []
    records = await asyncio.gather(
        *(object_record(ident) for ident in ids[:10] if type(ident) is int),
        return_exceptions=True,
    )
    if records and all(isinstance(item, Exception) for item in records):
        raise records[0]
    for item in records:
        if isinstance(item, dict):
            yield item
