import unittest
from unittest.mock import patch
from interfaces.voice import phrases
from tools.quote import run


class Features(unittest.IsolatedAsyncioTestCase):
    def test_voice(self):
        text = " ".join(
            phrases("Новость https://example.org/news. Ещё http://site.com/a")
        )
        self.assertNotIn("example.org", text)
        self.assertNotIn("site.com", text)

    async def test_quote_missing(self):
        import httpx
        from unittest.mock import AsyncMock
        with patch("tools.quote.os.getenv", return_value=None), patch(
            "httpx.AsyncClient.get", new=AsyncMock(side_effect=httpx.ConnectError("offline"))
        ):
            self.assertIn("FINNHUB_KEY", await run("AAPL"))

    async def test_photos(self):
        from tools.photos import find

        data = await find("London")
        self.assertTrue(data)
        self.assertTrue(data[0]["url"].startswith("https://commons.wikimedia.org/"))
