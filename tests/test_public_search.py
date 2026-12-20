import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from core import public_search
from tools.photos import find_detailed


class PublicSearch(unittest.IsolatedAsyncioTestCase):
    async def test_federation_deduplicates_tracks_quota_and_supports_media(self):
        entry = public_search.result(
            "Article",
            "https://example.org/article?utm_source=feed",
            image="https://example.org/photo.jpg",
        )
        duplicate = public_search.result(
            "Other route", "https://example.org/article#top"
        )
        reply = httpx.Response(429, request=httpx.Request("GET", "https://example.org"))
        busy = AsyncMock(
            side_effect=httpx.HTTPStatusError(
                "limit", request=reply.request, response=reply
            )
        )
        catalog = {
            "GDELT": ("news", AsyncMock(return_value=[entry]), None),
            "BBC / ТАСС RSS": ("news", AsyncMock(return_value=[duplicate]), None),
            "Bluesky": ("social", busy, None),
            "X": ("social", AsyncMock(), "X_BEARER"),
        }
        with (
            patch.object(public_search, "SOURCES", catalog),
            patch.dict(os.environ, {"X_BEARER": ""}),
        ):
            result = await public_search.search("sample")
            photos = await find_detailed("sample", "Новости и публичные публикации")
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["sources"]["Bluesky"]["state"], "quota")
        self.assertEqual(result["sources"]["X"]["state"], "needs_key")
        self.assertEqual(
            photos["items"][0]["thumbnail"], "https://example.org/photo.jpg"
        )
        catalog["X"][1].assert_not_called()

    async def test_scope_and_offline(self):
        from core.desk import request

        with self.assertRaisesRegex(ValueError, "локальном"):
            await request({"op": "search", "text": "example", "offline": True})
        with self.assertRaises(ValueError):
            await public_search.search("example", "invalid")

    async def test_configured_atom_feed_image(self):
        import xml.etree.ElementTree as ET

        xml = ET.fromstring("""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>City atlas</title><summary>Public transportation map</summary>
          <link href="https://example.org/story"/>
          <link rel="enclosure" type="image/jpeg" href="https://example.org/map.jpg"/>
          <updated>2026-12-20T12:00:00Z</updated></entry>
        </feed>""")
        spec = {
            "public_search_feeds": [
                {"name": "City", "url": "https://example.org/feed", "kind": "news"}
            ]
        }
        with (
            patch.dict("core.agent_loader.config", spec),
            patch.object(public_search, "SOURCES", {}),
            patch.object(public_search, "get", AsyncMock(return_value=xml)),
            patch("core.evidence.public_url", AsyncMock()),
        ):
            response = await public_search.search(
                "city atlas", "news", image_sources_only=True
            )
        self.assertEqual(response["items"][0]["image"], "https://example.org/map.jpg")
        self.assertEqual(response["sources"]["RSS · City"]["count"], 1)
